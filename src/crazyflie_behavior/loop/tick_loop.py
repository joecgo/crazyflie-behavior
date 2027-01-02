"""The tick loop: calls the tick step at the tick rate and keeps time (ADR-0024, ADR-0026).

The loop is only a timer. It doesn't know what a tick does; the tick step does.
A fitness function keeps this module from importing anything that does a tick's work.
"""

import faulthandler
import gc
import logging
import math
import threading
from collections.abc import Callable
from dataclasses import dataclass
from typing import TextIO

from crazyflie_behavior.timing.clock import Clock
from crazyflie_behavior.timing.tick_rate import TICK_RATE

logger = logging.getLogger(__name__)


type RunTick = Callable[[float, float, bool], bool]
"""Does one tick's work: the tick step's `run`. It gets when the tick started, in seconds, the seconds since the
previous one started (0.0 on the first), and whether a stop request has arrived. It returns True when the job is done
and the loop should stop."""


class HangWatchdog:
    """Reports a tick that runs longer than `timeout` seconds (ADR-0026).

    It writes every thread's stack trace to `file`, the run's log file, and
    only reports: acting on a hang is backlog #26. It uses `faulthandler`,
    which runs in C, so it works even when Python itself is stuck. It counts
    real time, not the injected clock. `timeout` is the tick tuning's `hang_timeout` (ADR-0115).
    """

    def __init__(self, file: TextIO, timeout: float) -> None:
        if timeout <= 0.0:
            raise ValueError(f"The hang timeout must be positive: {timeout}")
        # faulthandler writes to the operating system's file descriptor, so
        # check there is one now, before take-off, not at the first tick.
        try:
            file.fileno()
        except (OSError, ValueError) as error:
            raise ValueError(f"The hang watchdog needs a real file, such as the run's log file: {file!r}") from error
        self._file = file
        self._timeout = timeout

    def arm(self) -> None:
        """Start counting down for one tick."""
        # Cheap enough for every tick: arm plus disarm measured under 1 ms on Windows (ADR-0026).
        faulthandler.dump_traceback_later(self._timeout, file=self._file)

    def disarm(self) -> None:
        """Stop counting down: the tick finished in time."""
        faulthandler.cancel_dump_traceback_later()


@dataclass(frozen=True, slots=True)
class _PauseTotals:
    """The garbage collector's pauses so far, in seconds."""

    count: int
    total: float
    worst: float


class _GarbageCollectorPauses:
    """Measures every garbage-collector pause while the loop runs (ADR-0024).

    Python calls `on_collection` from whichever thread set off the collection,
    cflib's included, so it only records numbers. Logging from inside a
    collection could re-enter the logging module halfway through a message.
    """

    def __init__(self, clock: Clock) -> None:
        self._clock = clock
        self._started_at: float | None = None
        self.totals = _PauseTotals(count=0, total=0.0, worst=0.0)

    def on_collection(self, phase: str, _info: dict[str, int]) -> None:
        if phase == "start":
            self._started_at = self._clock.now()
        elif self._started_at is not None:
            pause = self._clock.now() - self._started_at
            self._started_at = None
            totals = self.totals
            self.totals = _PauseTotals(totals.count + 1, totals.total + pause, max(totals.worst, pause))


@dataclass(frozen=True, slots=True)
class _TickTiming:
    """How one tick kept time, in seconds."""

    lateness: float
    work_time: float
    is_overrun: bool


def _format_summary(timings: list[_TickTiming], pauses: _PauseTotals) -> str:
    """Every tick's timing in one line, for the end of a run."""
    if not timings:
        return "no ticks ran"
    lateness = [timing.lateness for timing in timings]
    work_time = [timing.work_time for timing in timings]
    return (
        f"ticks: {len(timings)}, overruns: {sum(timing.is_overrun for timing in timings)}. "
        f"Lateness: worst {_format_ms(max(lateness))}, "
        f"99th percentile {_format_ms(_compute_percentile_99(lateness))}. "
        f"Work time: worst {_format_ms(max(work_time))}, "
        f"99th percentile {_format_ms(_compute_percentile_99(work_time))}. "
        f"Garbage collector: pauses: {pauses.count}, worst {_format_ms(pauses.worst)}, "
        f"total {_format_ms(pauses.total)}."
    )


def _compute_percentile_99(values: list[float]) -> float:
    """The nearest-rank 99th percentile: the smallest value at or above 99% of them."""
    ordered = sorted(values)
    return ordered[math.ceil(0.99 * len(ordered)) - 1]


def _format_ms(seconds: float) -> str:
    """Seconds shown as milliseconds, for log messages."""
    return f"{seconds * 1000.0:.2f} ms"


class TickLoop:
    """Calls the tick step at the tick rate until it's done.

    Due times follow ADR-0024: each one is the previous due time plus one tick
    period, so a late start shortens the next wait instead of adding up. After
    an overrun the next tick starts at once and the due times restart from there;
    missed ticks are skipped, never caught up.

    A stop request doesn't end the loop. The loop passes it to the tick step
    on every tick from then on, and keeps ticking until the tick step reports
    done, so a flying drone lands first (ADR-0083).

    Errors from the tick step aren't caught here. They rise to the program,
    which lands the drone with a second tick loop and disconnects (ADR-0026).

    `on_tick_measured`, if given, gets each tick's lateness and work time, in
    seconds, also for a tick whose tick step raised. It runs after the work
    time is measured, so its own time shows in the next tick's lateness
    (ADR-0088).
    """

    def __init__(
        self,
        clock: Clock,
        run_tick: RunTick,
        hang_watchdog: HangWatchdog,
        tick_rate: float = TICK_RATE,
        *,
        on_tick_measured: Callable[[float, float], None] | None = None,
    ) -> None:
        if tick_rate <= 0.0:
            raise ValueError(f"The tick rate must be positive: {tick_rate}")
        self._clock = clock
        self._run_tick = run_tick
        self._hang_watchdog = hang_watchdog
        self._on_tick_measured = on_tick_measured
        self._tick_rate = tick_rate
        self._tick_period = 1.0 / tick_rate
        self._stop_requested = threading.Event()

    def request_stop(self) -> None:
        """Make a stop request (ADR-0083).

        Safe from any thread: it only sets a flag, which the loop reads at the
        start of the next tick.
        """
        self._stop_requested.set()

    def run(self) -> None:
        """Run ticks until the tick step reports it's done."""
        timings: list[_TickTiming] = []
        pauses = _GarbageCollectorPauses(self._clock)
        logger.info("Tick loop starting at %g Hz", self._tick_rate)
        try:
            # Added inside the try that removes it, so no interruption can leave it behind.
            gc.callbacks.append(pauses.on_collection)
            self._run_ticks(timings, pauses)
        finally:
            # Also on an error, so the log shows how the loop was keeping time.
            if pauses.on_collection in gc.callbacks:
                gc.callbacks.remove(pauses.on_collection)
            logger.info("Tick loop summary: %s", _format_summary(timings, pauses.totals))

    def _run_ticks(self, timings: list[_TickTiming], pauses: _GarbageCollectorPauses) -> None:
        due_time = self._clock.now()
        previous_start: float | None = None
        while True:
            self._clock.sleep_until(due_time)
            start = self._clock.now()
            dt = 0.0 if previous_start is None else start - previous_start
            previous_start = start
            pauses_before = pauses.totals
            try:
                # Watched until the tick's logging is done too, so a hang there
                # (a blocked console, say) is also reported.
                self._hang_watchdog.arm()
                try:
                    # The stop request is read here, on the tick's thread, so the tick step needs no lock (ADR-0083).
                    done = self._run_tick(start, dt, self._stop_requested.is_set())
                finally:
                    # Also when the tick step raises, so that tick's timing is logged too.
                    due_time = self._finish_tick(timings, pauses_before, pauses.totals, due_time, start)
            finally:
                self._hang_watchdog.disarm()

            if done:
                logger.info("Tick step done: tick loop stopping (ticks run: %d)", len(timings))
                return

    def _finish_tick(
        self,
        timings: list[_TickTiming],
        pauses_before: _PauseTotals,
        pauses: _PauseTotals,
        due_time: float,
        start: float,
    ) -> float:
        """Record and log the tick that just ran. Returns the next tick's due time."""
        end = self._clock.now()
        tick_number = len(timings)
        lateness = start - due_time
        work_time = end - start  # includes arming the hang watchdog
        next_due_time = due_time + self._tick_period
        is_overrun = end > next_due_time
        timings.append(_TickTiming(lateness, work_time, is_overrun))
        if logger.isEnabledFor(logging.DEBUG):
            message = f"Tick {tick_number}: lateness {_format_ms(lateness)}, work time {_format_ms(work_time)}"
            pause_count = pauses.count - pauses_before.count
            if pause_count > 0:
                pause_total = _format_ms(pauses.total - pauses_before.total)
                message += f", garbage collector {pause_total} (pauses: {pause_count})"
            logger.debug(message)
        if self._on_tick_measured is not None:
            self._on_tick_measured(lateness, work_time)

        if not is_overrun:
            return next_due_time
        # Overrun: start the next tick at once and restart the due times from here,
        # never catching up (ADR-0024). Every overrun gets its own warning, even
        # several in a row, and even on the last tick (ADR-0026).
        logger.warning(
            "Overrun on tick %d: work time %s, %s past the next due time",
            tick_number,
            _format_ms(work_time),
            _format_ms(end - next_due_time),
        )
        return end
