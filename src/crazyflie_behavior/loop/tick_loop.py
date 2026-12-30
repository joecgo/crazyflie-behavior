"""The tick loop: calls the tick step at the tick rate and keeps time (ADR-0024, ADR-0026).

The loop is only a timer. It doesn't know what a tick does; the tick step does.
A fitness function keeps this module from importing anything that does a tick's work.
"""

import faulthandler
import gc
import logging
import math
import threading
from abc import ABC, abstractmethod
from collections.abc import Callable
from typing import TextIO

from crazyflie_behavior.timing.clock import Clock
from crazyflie_behavior.timing.tick_rate import TICK_RATE

logger = logging.getLogger(__name__)


class TickStep(ABC):
    """What one tick does, in a fixed order. The tick loop calls `run` once per tick, and `request_stop`.

    The program calls the other three, and the loop never does: `connect` before the first tick, `stop_after_error` if
    a loop ended with an error, and `disconnect` last. After an error, a second loop runs the same tick step.
    """

    @abstractmethod
    def connect(self) -> None:
        """Connect to the drone. May block."""

    @abstractmethod
    def disconnect(self) -> None:
        """Close the link, however the run ended, also when `connect()` failed. May block."""

    @abstractmethod
    def stop_after_error(self) -> None:
        """An error ended the tick loop: end the run, so the ticks of a second loop only bring it to its end."""

    @abstractmethod
    def run(self, time: float, dt: float) -> bool:
        """Do one tick's work. Return True when the job is done and the loop should stop.

        `time` is when this tick started, in seconds. `dt` is the seconds since
        the previous tick started, or 0.0 on the first tick. `time` is the
        loop's own: compare ages with `snapshot.time` (ADR-0046).
        """

    @abstractmethod
    def request_stop(self) -> None:
        """A stop request arrived: end the run, so a later `run()` reports done (ADR-0083).

        The loop calls this once, on the same thread as `run()` and right
        before it, so the tick step needs no lock. The loop then keeps ticking
        until `run()` reports done, so a flying drone can land first.
        """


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


class _GarbageCollectorPauses:
    """Measures every garbage-collector pause while the loop runs (ADR-0024).

    Python calls `on_collection` from whichever thread set off the collection,
    cflib's included, so it only records numbers. Logging from inside a
    collection could re-enter the logging module halfway through a message.
    """

    def __init__(self, clock: Clock) -> None:
        self._clock = clock
        self._started_at: float | None = None
        self._count_before_tick = 0
        self._total_before_tick = 0.0
        self.count = 0
        self.total = 0.0
        self.worst = 0.0

    def on_collection(self, phase: str, _info: dict[str, int]) -> None:
        if phase == "start":
            self._started_at = self._clock.now()
        elif self._started_at is not None:
            pause = self._clock.now() - self._started_at
            self._started_at = None
            self.count += 1
            self.total += pause
            self.worst = max(self.worst, pause)

    def start_tick(self) -> None:
        """Start counting this tick's pauses."""
        self._count_before_tick = self.count
        self._total_before_tick = self.total

    @property
    def count_this_tick(self) -> int:
        return self.count - self._count_before_tick

    @property
    def total_this_tick(self) -> float:
        return self.total - self._total_before_tick


class _TimingRecord:
    """Every tick's lateness and work time, for the summary at the end of a run."""

    def __init__(self) -> None:
        self.lateness: list[float] = []
        self.work_time: list[float] = []
        self.overrun_count = 0

    @property
    def tick_count(self) -> int:
        return len(self.work_time)

    def add(self, lateness: float, work_time: float) -> None:
        self.lateness.append(lateness)
        self.work_time.append(work_time)

    def format_summary(self, pauses: _GarbageCollectorPauses) -> str:
        if self.tick_count == 0:
            return "no ticks ran"
        return (
            f"ticks: {self.tick_count}, overruns: {self.overrun_count}. "
            f"Lateness: worst {_format_ms(max(self.lateness))}, "
            f"99th percentile {_format_ms(_compute_percentile_99(self.lateness))}. "
            f"Work time: worst {_format_ms(max(self.work_time))}, "
            f"99th percentile {_format_ms(_compute_percentile_99(self.work_time))}. "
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

    A stop request doesn't end the loop. The loop calls the tick step's
    `request_stop()` once, then keeps ticking until the tick step reports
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
        tick_step: TickStep,
        hang_watchdog: HangWatchdog,
        tick_rate: float = TICK_RATE,
        *,
        on_tick_measured: Callable[[float, float], None] | None = None,
    ) -> None:
        if tick_rate <= 0.0:
            raise ValueError(f"The tick rate must be positive: {tick_rate}")
        self._clock = clock
        self._tick_step = tick_step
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
        record = _TimingRecord()
        pauses = _GarbageCollectorPauses(self._clock)
        logger.info("Tick loop starting at %g Hz", self._tick_rate)
        try:
            # Added inside the try that removes it, so no interruption can leave it behind.
            gc.callbacks.append(pauses.on_collection)
            self._run_ticks(record, pauses)
        finally:
            # Also on an error, so the log shows how the loop was keeping time.
            if pauses.on_collection in gc.callbacks:
                gc.callbacks.remove(pauses.on_collection)
            logger.info("Tick loop summary: %s", record.format_summary(pauses))

    def _run_ticks(self, record: _TimingRecord, pauses: _GarbageCollectorPauses) -> None:
        due_time = self._clock.now()
        previous_start: float | None = None
        is_stop_request_passed_on = False
        while True:
            self._clock.sleep_until(due_time)
            start = self._clock.now()
            dt = 0.0 if previous_start is None else start - previous_start
            previous_start = start
            pauses.start_tick()
            try:
                # Watched until the tick's logging is done too, so a hang there
                # (a blocked console, say) is also reported.
                self._hang_watchdog.arm()
                try:
                    # On this thread and only once, so the tick step needs no lock (ADR-0083).
                    if not is_stop_request_passed_on and self._stop_requested.is_set():
                        is_stop_request_passed_on = True
                        logger.info("Stop request: passed to the tick step (ticks run: %d)", record.tick_count)
                        self._tick_step.request_stop()
                    done = self._tick_step.run(start, dt)
                finally:
                    # Also when the tick step raises, so that tick's timing is logged too.
                    due_time = self._finish_tick(record, pauses, due_time, start)
            finally:
                self._hang_watchdog.disarm()

            if done:
                logger.info("Tick step done: tick loop stopping (ticks run: %d)", record.tick_count)
                return

    def _finish_tick(
        self,
        record: _TimingRecord,
        pauses: _GarbageCollectorPauses,
        due_time: float,
        start: float,
    ) -> float:
        """Record and log the tick that just ran. Returns the next tick's due time."""
        end = self._clock.now()
        tick_number = record.tick_count
        lateness = start - due_time
        work_time = end - start  # includes arming the hang watchdog
        record.add(lateness, work_time)
        if logger.isEnabledFor(logging.DEBUG):
            message = f"Tick {tick_number}: lateness {_format_ms(lateness)}, work time {_format_ms(work_time)}"
            if pauses.count_this_tick > 0:
                message += (
                    f", garbage collector {_format_ms(pauses.total_this_tick)} (pauses: {pauses.count_this_tick})"
                )
            logger.debug(message)
        if self._on_tick_measured is not None:
            self._on_tick_measured(lateness, work_time)

        next_due_time = due_time + self._tick_period
        if end <= next_due_time:
            return next_due_time
        # Overrun: start the next tick at once and restart the due times from here,
        # never catching up (ADR-0024). Every overrun gets its own warning, even
        # several in a row, and even on the last tick (ADR-0026).
        record.overrun_count += 1
        logger.warning(
            "Overrun on tick %d: work time %s, %s past the next due time",
            tick_number,
            _format_ms(work_time),
            _format_ms(end - next_due_time),
        )
        return end
