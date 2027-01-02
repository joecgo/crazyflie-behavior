"""The tick loop (ADR-0024, ADR-0026, ADR-0083), driven by a sim clock and fake tick steps.

Most tests tick at 4 Hz: quarter-second periods keep every time exact in
binary, so start times can be compared with `==`. Only the hang watchdog's own
tests wait in real time, because `faulthandler` counts real time.
"""

import gc
import io
import logging
import sys
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import NamedTuple

import pytest
from tests.default_tuning import TICK_TUNING

from crazyflie_behavior.drone.fake_drone import SETPOINT_CUT_MOTORS_AFTER
from crazyflie_behavior.loop.tick_loop import HangWatchdog, RunTick, TickLoop
from crazyflie_behavior.timing.clock import Clock, SimClock
from crazyflie_behavior.timing.tick_rate import TICK_RATE

TEST_TICK_RATE = 4.0
LOGGER_NAME = "crazyflie_behavior.loop.tick_loop"
GIVE_UP_AFTER_TICKS = 100
"""Fakes that would otherwise tick forever report done after this many ticks, so
a broken stop or error path fails its test instead of hanging it."""


class TickCall(NamedTuple):
    time: float
    dt: float


class ScriptedTickStep:
    """A fake tick step: each tick takes the next scripted work time; done after the last, stop request or not."""

    def __init__(self, clock: SimClock, work_times: list[float]) -> None:
        self._clock = clock
        self._work_times = work_times
        self.calls: list[TickCall] = []

    def run(self, time: float, dt: float, is_stop_requested: bool) -> bool:
        self.calls.append(TickCall(time, dt))
        self._clock.advance(self._work_times[len(self.calls) - 1])
        return len(self.calls) == len(self._work_times)

    @property
    def start_times(self) -> list[float]:
        return [call.time for call in self.calls]


class FakeHangWatchdog(HangWatchdog):
    """Records arming and disarming instead of starting a real countdown."""

    def __init__(self, events: list[str] | None = None) -> None:
        # No super().__init__(): this fake never touches a file.
        self.events = events if events is not None else []

    def arm(self) -> None:
        self.events.append("arm")

    def disarm(self) -> None:
        self.events.append("disarm")


class LateWakingClock:
    """A sim clock whose every wait wakes a little late, as a real operating system does.

    It wraps the `sim_clock` fixture, so it keeps that clock's sim time limit (ADR-0082).
    """

    def __init__(self, sim_clock: SimClock, wake_lateness: float) -> None:
        self._sim_clock = sim_clock
        self._wake_lateness = wake_lateness

    def now(self) -> float:
        return self._sim_clock.now()

    def sleep_until(self, deadline: float) -> None:
        if deadline > self.now():
            self._sim_clock.sleep_until(deadline + self._wake_lateness)


def make_loop(clock: Clock, run_tick: RunTick, hang_watchdog: HangWatchdog | None = None) -> TickLoop:
    return TickLoop(clock, run_tick, hang_watchdog or FakeHangWatchdog(), TEST_TICK_RATE)


def messages(caplog: pytest.LogCaptureFixture, level: int) -> list[str]:
    return [record.getMessage() for record in caplog.records if record.levelno == level]


# --- Due times (ADR-0024) -----------------------------------------------------


def test_ticks_start_one_tick_period_apart(sim_clock: SimClock) -> None:
    clock = sim_clock
    tick_step = ScriptedTickStep(clock, [0.125, 0.125, 0.125])

    make_loop(clock, tick_step.run).run()

    assert tick_step.start_times == [0.0, 0.25, 0.5]


def test_a_late_start_shortens_the_next_wait_so_lateness_never_adds_up(sim_clock: SimClock) -> None:
    clock = LateWakingClock(sim_clock, wake_lateness=1 / 64)
    tick_step = ScriptedTickStep(sim_clock, [0.125, 0.125, 0.125, 0.125])

    make_loop(clock, tick_step.run).run()

    # Every wait wakes 1/64 s late, yet each tick stays on the beat.
    assert tick_step.start_times == [0.0, 0.25 + 1 / 64, 0.5 + 1 / 64, 0.75 + 1 / 64]


def test_after_an_overrun_the_next_tick_starts_at_once_and_the_beat_restarts(sim_clock: SimClock) -> None:
    clock = sim_clock
    tick_step = ScriptedTickStep(clock, [0.375, 0.125, 0.125])

    make_loop(clock, tick_step.run).run()

    assert tick_step.start_times == [0.0, 0.375, 0.625]


def test_missed_ticks_are_skipped_never_caught_up(sim_clock: SimClock) -> None:
    clock = sim_clock
    tick_step = ScriptedTickStep(clock, [0.875, 0.125, 0.125])

    make_loop(clock, tick_step.run).run()

    # The ticks due at 0.25, 0.5 and 0.75 never run.
    assert tick_step.start_times == [0.0, 0.875, 1.125]


def test_a_tick_that_ends_exactly_at_the_next_due_time_is_not_an_overrun(
    caplog: pytest.LogCaptureFixture,
    sim_clock: SimClock,
) -> None:
    caplog.set_level(logging.WARNING, logger=LOGGER_NAME)
    clock = sim_clock
    tick_step = ScriptedTickStep(clock, [0.25, 0.125])

    make_loop(clock, tick_step.run).run()

    assert tick_step.start_times == [0.0, 0.25]
    assert messages(caplog, logging.WARNING) == []


def test_dt_is_zero_on_the_first_tick_then_the_time_since_the_previous_start(sim_clock: SimClock) -> None:
    clock = sim_clock
    tick_step = ScriptedTickStep(clock, [0.375, 0.125, 0.125])

    make_loop(clock, tick_step.run).run()

    assert [call.dt for call in tick_step.calls] == [0.0, 0.375, 0.25]


def test_the_default_tick_rate_is_20_hz(sim_clock: SimClock) -> None:
    clock = sim_clock
    tick_step = ScriptedTickStep(clock, [0.01, 0.01, 0.01])

    TickLoop(clock, tick_step.run, FakeHangWatchdog()).run()

    assert TICK_RATE == 20.0
    assert tick_step.start_times == pytest.approx([0.0, 0.05, 0.1])


def test_the_tick_rate_must_be_positive(sim_clock: SimClock) -> None:
    clock = sim_clock

    with pytest.raises(ValueError, match="positive"):
        TickLoop(clock, ScriptedTickStep(clock, [0.1]).run, FakeHangWatchdog(), tick_rate=0.0)


# --- Stopping and errors (ADR-0026) ----------------------------------------------


class StopRequestingTickStep:
    """A fake tick step that makes a stop request on some ticks. It's done on the `ticks_to_finish`th tick with a stop
    request, as a landing would take a few."""

    def __init__(
        self,
        stop_on_ticks: tuple[int, ...],
        *,
        ticks_to_finish: int = 1,
        from_another_thread: bool = False,
        clock: SimClock | None = None,
        work_time: float = 0.0,
    ) -> None:
        self._stop_on_ticks = stop_on_ticks
        self._ticks_to_finish = ticks_to_finish
        self._from_another_thread = from_another_thread
        self._clock = clock
        self._work_time = work_time
        self.loop: TickLoop | None = None
        self.start_times: list[float] = []
        self.stop_requests: list[bool] = []
        """What the loop passed on each tick."""

    def run(self, time: float, dt: float, is_stop_requested: bool) -> bool:
        if len(self.start_times) in self._stop_on_ticks:
            assert self.loop is not None
            if self._from_another_thread:
                other_thread = threading.Thread(target=self.loop.request_stop)
                other_thread.start()
                other_thread.join()
            else:
                self.loop.request_stop()
        if self._clock is not None:
            self._clock.advance(self._work_time)
        self.start_times.append(time)
        self.stop_requests.append(is_stop_requested)
        return self.stop_requests.count(True) == self._ticks_to_finish or len(self.start_times) == GIVE_UP_AFTER_TICKS


def test_the_loop_stops_when_the_tick_step_is_done(sim_clock: SimClock) -> None:
    clock = sim_clock
    tick_step = ScriptedTickStep(clock, [0.125, 0.125, 0.125])

    make_loop(clock, tick_step.run).run()

    assert len(tick_step.calls) == 3


@pytest.mark.parametrize("from_another_thread", [False, True], ids=["from the tick", "from another thread"])
def test_the_loop_passes_a_stop_request_on_every_tick_after_it_until_the_tick_step_is_done(
    from_another_thread: bool, sim_clock: SimClock
) -> None:
    """So a flying drone lands inside the loop (ADR-0083). A second one, on tick 2, changes nothing."""
    tick_step = StopRequestingTickStep((1, 2), ticks_to_finish=3, from_another_thread=from_another_thread)
    loop = make_loop(sim_clock, tick_step.run)
    tick_step.loop = loop

    loop.run()

    assert tick_step.stop_requests == [False, False, True, True, True]


def test_after_a_stop_request_the_ticks_keep_their_due_times(sim_clock: SimClock) -> None:
    clock = sim_clock
    tick_step = StopRequestingTickStep(stop_on_ticks=(0,), ticks_to_finish=2, clock=clock, work_time=0.125)
    loop = make_loop(clock, tick_step.run)
    tick_step.loop = loop

    loop.run()

    # The stop request came during the first tick, which ended at 0.125.
    assert tick_step.start_times == [0.0, 0.25, 0.5]


def test_a_stop_request_before_the_loop_runs_reaches_its_first_tick(sim_clock: SimClock) -> None:
    tick_step = StopRequestingTickStep(stop_on_ticks=())
    loop = make_loop(sim_clock, tick_step.run)

    loop.request_stop()
    loop.run()

    assert tick_step.stop_requests == [True]


class FailingTickStep:
    """A fake tick step that raises on one tick."""

    def __init__(self, fail_on_tick: int, events: list[str] | None = None) -> None:
        self._fail_on_tick = fail_on_tick
        self._events = events if events is not None else []
        self.tick_count = 0

    def run(self, time: float, dt: float, is_stop_requested: bool) -> bool:
        self._events.append("tick")
        tick_number = self.tick_count
        self.tick_count += 1
        if tick_number == self._fail_on_tick:
            raise RuntimeError("the tick step broke")
        return self.tick_count == GIVE_UP_AFTER_TICKS


def test_errors_from_the_tick_step_rise_to_the_caller(sim_clock: SimClock) -> None:
    loop = make_loop(sim_clock, FailingTickStep(fail_on_tick=1).run)

    # In a program, this reaches the `with drone:` block, which lands.
    with pytest.raises(RuntimeError, match="the tick step broke"):
        loop.run()


# --- The hang watchdog (ADR-0026) ----------------------------------------------


class RecordingTickStep:
    """A fake tick step that writes each tick into a shared event list."""

    def __init__(self, events: list[str], tick_count: int) -> None:
        self._events = events
        self._tick_count = tick_count
        self._ticks_run = 0

    def run(self, time: float, dt: float, is_stop_requested: bool) -> bool:
        self._events.append("tick")
        self._ticks_run += 1
        return self._ticks_run == self._tick_count


def test_the_hang_watchdog_is_armed_for_each_tick_and_disarmed_after_it(sim_clock: SimClock) -> None:
    events: list[str] = []

    make_loop(sim_clock, RecordingTickStep(events, tick_count=2).run, FakeHangWatchdog(events)).run()

    assert events == ["arm", "tick", "disarm", "arm", "tick", "disarm"]


def test_the_hang_watchdog_is_disarmed_even_when_the_tick_step_raises(sim_clock: SimClock) -> None:
    events: list[str] = []
    loop = make_loop(sim_clock, FailingTickStep(fail_on_tick=0, events=events).run, FakeHangWatchdog(events))

    with pytest.raises(RuntimeError):
        loop.run()

    assert events == ["arm", "tick", "disarm"]


def test_the_hang_watchdog_writes_every_threads_stack_trace_when_a_tick_hangs(
    tmp_path: Path,
) -> None:
    log_path = tmp_path / "hang.log"
    with log_path.open("w") as log_file:
        hang_watchdog = HangWatchdog(log_file, timeout=0.05)

        hang_watchdog.arm()
        time.sleep(0.5)  # a "hung" tick, in real time
        hang_watchdog.disarm()

    trace = log_path.read_text()
    assert "Timeout" in trace
    assert "most recent call first" in trace
    # The trace points at the code that hung.
    assert "test_the_hang_watchdog_writes_every_threads_stack_trace_when_a_tick_hangs" in trace


def test_a_disarmed_hang_watchdog_writes_nothing(tmp_path: Path) -> None:
    log_path = tmp_path / "hang.log"
    with log_path.open("w") as log_file:
        hang_watchdog = HangWatchdog(log_file, timeout=0.05)

        hang_watchdog.arm()
        hang_watchdog.disarm()
        time.sleep(0.2)

    assert log_path.read_text() == ""


class EventLogHandler(logging.Handler):
    """Writes each log record into a shared event list, to check what the watchdog watches."""

    def __init__(self, events: list[str]) -> None:
        super().__init__(logging.DEBUG)
        self._events = events

    def emit(self, record: logging.LogRecord) -> None:
        self._events.append("log")


def test_the_hang_watchdog_also_watches_the_ticks_logging(
    caplog: pytest.LogCaptureFixture,
    sim_clock: SimClock,
) -> None:
    caplog.set_level(logging.DEBUG, logger=LOGGER_NAME)
    events: list[str] = []
    handler = EventLogHandler(events)
    tick_loop_logger = logging.getLogger(LOGGER_NAME)
    tick_loop_logger.addHandler(handler)
    loop = make_loop(sim_clock, RecordingTickStep(events, tick_count=1).run, FakeHangWatchdog(events))
    try:
        loop.run()
    finally:
        tick_loop_logger.removeHandler(handler)

    # A blocked console or log file during the tick's logging is still reported.
    tick_events = events[events.index("arm") : events.index("disarm") + 1]
    assert tick_events == ["arm", "tick", "log", "disarm"]


def test_a_real_hang_watchdog_writes_nothing_when_ticks_finish_in_time(tmp_path: Path, sim_clock: SimClock) -> None:
    log_path = tmp_path / "run.log"
    clock = sim_clock
    with log_path.open("w") as log_file:
        loop = make_loop(
            clock, ScriptedTickStep(clock, [0.125, 0.125]).run, HangWatchdog(log_file, TICK_TUNING.hang_timeout)
        )

        loop.run()

    assert log_path.read_text() == ""


def test_the_hang_watchdog_refuses_a_file_without_a_file_descriptor() -> None:
    # faulthandler writes to the operating system's file descriptor directly.
    with pytest.raises(ValueError, match="real file"):
        HangWatchdog(io.StringIO(), TICK_TUNING.hang_timeout)


def test_the_hang_timeout_reports_before_the_firmware_cuts_the_motors() -> None:
    assert TICK_TUNING.hang_timeout < SETPOINT_CUT_MOTORS_AFTER


def test_the_hang_timeout_must_be_positive() -> None:
    with pytest.raises(ValueError, match="positive"):
        HangWatchdog(sys.stderr, timeout=0.0)


# --- Logging (ADR-0026) ----------------------------------------------------------


@pytest.fixture
def no_automatic_garbage_collection() -> Iterator[None]:
    """The collector runs only when a test calls it, so a tick's log line can't gain a pause by chance."""
    was_enabled = gc.isenabled()
    gc.disable()
    try:
        yield
    finally:
        if was_enabled:
            gc.enable()


@pytest.mark.usefixtures("no_automatic_garbage_collection")
def test_every_tick_is_logged_at_debug_level_with_its_lateness_and_work_time(
    caplog: pytest.LogCaptureFixture,
    sim_clock: SimClock,
) -> None:
    caplog.set_level(logging.DEBUG, logger=LOGGER_NAME)
    clock = sim_clock

    make_loop(clock, ScriptedTickStep(clock, [0.125, 0.375]).run).run()

    assert messages(caplog, logging.DEBUG) == [
        "Tick 0: lateness 0.00 ms, work time 125.00 ms",
        "Tick 1: lateness 0.00 ms, work time 375.00 ms",
    ]


def test_every_overrun_is_logged_as_a_warning_even_several_in_a_row(
    caplog: pytest.LogCaptureFixture,
    sim_clock: SimClock,
) -> None:
    caplog.set_level(logging.WARNING, logger=LOGGER_NAME)
    clock = sim_clock

    make_loop(clock, ScriptedTickStep(clock, [0.375, 0.375, 0.375, 0.125]).run).run()

    assert messages(caplog, logging.WARNING) == [
        "Overrun on tick 0: work time 375.00 ms, 125.00 ms past the next due time",
        "Overrun on tick 1: work time 375.00 ms, 125.00 ms past the next due time",
        "Overrun on tick 2: work time 375.00 ms, 125.00 ms past the next due time",
    ]


def test_an_overrun_on_the_last_tick_is_logged_too(caplog: pytest.LogCaptureFixture, sim_clock: SimClock) -> None:
    caplog.set_level(logging.INFO, logger=LOGGER_NAME)
    clock = sim_clock

    make_loop(clock, ScriptedTickStep(clock, [0.125, 0.375]).run).run()

    assert messages(caplog, logging.WARNING) == [
        "Overrun on tick 1: work time 375.00 ms, 125.00 ms past the next due time",
    ]
    summaries = [m for m in messages(caplog, logging.INFO) if m.startswith("Tick loop summary")]
    assert "overruns: 1" in summaries[0]


def test_the_log_says_why_the_loop_stopped(caplog: pytest.LogCaptureFixture, sim_clock: SimClock) -> None:
    caplog.set_level(logging.INFO, logger=LOGGER_NAME)

    make_loop(sim_clock, ScriptedTickStep(sim_clock, [0.125, 0.125]).run).run()

    assert "Tick step done: tick loop stopping (ticks run: 2)" in messages(caplog, logging.INFO)


def test_the_end_of_a_run_logs_a_summary(caplog: pytest.LogCaptureFixture, sim_clock: SimClock) -> None:
    caplog.set_level(logging.INFO, logger=LOGGER_NAME)
    clock = sim_clock

    make_loop(clock, ScriptedTickStep(clock, [0.375, 0.125]).run).run()

    summaries = [m for m in messages(caplog, logging.INFO) if m.startswith("Tick loop summary")]
    assert len(summaries) == 1
    assert "ticks: 2, overruns: 1" in summaries[0]
    assert "Work time: worst 375.00 ms" in summaries[0]


def test_the_summary_is_logged_even_when_the_tick_step_raises(
    caplog: pytest.LogCaptureFixture,
    sim_clock: SimClock,
) -> None:
    caplog.set_level(logging.INFO, logger=LOGGER_NAME)
    loop = make_loop(sim_clock, FailingTickStep(fail_on_tick=1).run)

    with pytest.raises(RuntimeError):
        loop.run()

    summaries = [m for m in messages(caplog, logging.INFO) if m.startswith("Tick loop summary")]
    assert len(summaries) == 1
    assert "ticks: 2, overruns: 0" in summaries[0]


class SlowFailingTickStep:
    """A fake tick step whose only tick takes `work_time` seconds, then raises."""

    def __init__(self, clock: SimClock, work_time: float) -> None:
        self._clock = clock
        self._work_time = work_time

    def run(self, time: float, dt: float, is_stop_requested: bool) -> bool:
        self._clock.advance(self._work_time)
        raise RuntimeError("the tick step broke")


@pytest.mark.usefixtures("no_automatic_garbage_collection")
def test_a_tick_that_raises_is_still_timed_and_logged(caplog: pytest.LogCaptureFixture, sim_clock: SimClock) -> None:
    caplog.set_level(logging.DEBUG, logger=LOGGER_NAME)
    clock = sim_clock

    with pytest.raises(RuntimeError, match="the tick step broke"):
        make_loop(clock, SlowFailingTickStep(clock, work_time=0.375).run).run()

    assert "Tick 0: lateness 0.00 ms, work time 375.00 ms" in messages(caplog, logging.DEBUG)
    assert messages(caplog, logging.WARNING) == [
        "Overrun on tick 0: work time 375.00 ms, 125.00 ms past the next due time",
    ]
    summaries = [m for m in messages(caplog, logging.INFO) if m.startswith("Tick loop summary")]
    assert "ticks: 1, overruns: 1" in summaries[0]


# --- Garbage-collector pauses (ADR-0024) -----------------------------------------


@pytest.mark.usefixtures("no_automatic_garbage_collection")
def test_each_ticks_log_line_has_its_own_garbage_collector_pauses_and_the_summary_has_them_all(
    caplog: pytest.LogCaptureFixture, sim_clock: SimClock
) -> None:
    caplog.set_level(logging.DEBUG, logger=LOGGER_NAME)
    collections_per_tick = iter([1, 0, 2])

    def take_an_eighth_of_a_second(phase: str, _info: dict[str, int]) -> None:
        if phase == "stop":
            sim_clock.advance(0.125)

    def run_tick(time: float, dt: float, is_stop_requested: bool) -> bool:
        collection_count = next(collections_per_tick)
        for _ in range(collection_count):
            gc.collect()
        return collection_count == 2

    gc.callbacks.append(take_an_eighth_of_a_second)
    try:
        make_loop(sim_clock, run_tick).run()
    finally:
        gc.callbacks.remove(take_an_eighth_of_a_second)

    assert messages(caplog, logging.DEBUG) == [
        "Tick 0: lateness 0.00 ms, work time 125.00 ms, garbage collector 125.00 ms (pauses: 1)",
        "Tick 1: lateness 0.00 ms, work time 0.00 ms",
        "Tick 2: lateness 0.00 ms, work time 250.00 ms, garbage collector 250.00 ms (pauses: 2)",
    ]
    [summary] = [message for message in messages(caplog, logging.INFO) if message.startswith("Tick loop summary")]
    assert summary.endswith("Garbage collector: pauses: 3, worst 125.00 ms, total 375.00 ms.")


def test_the_loop_stops_measuring_the_garbage_collector_after_a_run(sim_clock: SimClock) -> None:
    callbacks_before = list(gc.callbacks)
    clock = sim_clock

    make_loop(clock, ScriptedTickStep(clock, [0.125]).run).run()

    assert gc.callbacks == callbacks_before


# --- On tick measured, for the recorder (ADR-0088) -------------------------------------


def measuring_loop(
    clock: Clock,
    run_tick: RunTick,
    on_tick_measured: Callable[[float, float], None],
    hang_watchdog: HangWatchdog | None = None,
) -> TickLoop:
    return TickLoop(
        clock, run_tick, hang_watchdog or FakeHangWatchdog(), TEST_TICK_RATE, on_tick_measured=on_tick_measured
    )


def test_on_tick_measured_gets_each_ticks_lateness_and_work_time(sim_clock: SimClock) -> None:
    clock = LateWakingClock(sim_clock, wake_lateness=0.0625)
    measured: list[tuple[float, float]] = []

    def keep(lateness: float, work_time: float) -> None:
        measured.append((lateness, work_time))

    measuring_loop(clock, ScriptedTickStep(sim_clock, [0.125, 0.0625]).run, keep).run()

    assert measured == [(0.0, 0.125), (0.0625, 0.0625)]


def test_the_time_on_tick_measured_takes_shows_in_the_next_ticks_lateness_not_in_its_work_time(
    sim_clock: SimClock,
) -> None:
    """As the recorder's write does: the write isn't in the work time (ADR-0088)."""
    clock = sim_clock
    measured: list[tuple[float, float]] = []

    def slow_write(lateness: float, work_time: float) -> None:
        measured.append((lateness, work_time))
        clock.advance(0.1875)  # past the slack left in the tick period

    measuring_loop(clock, ScriptedTickStep(clock, [0.125, 0.125]).run, slow_write).run()

    assert measured == [(0.0, 0.125), (0.0625, 0.125)]


def test_on_tick_measured_also_gets_a_tick_whose_tick_step_raised(sim_clock: SimClock) -> None:
    measured: list[tuple[float, float]] = []
    loop = measuring_loop(
        sim_clock,
        FailingTickStep(fail_on_tick=1).run,
        lambda lateness, work_time: measured.append((lateness, work_time)),
    )

    with pytest.raises(RuntimeError, match="the tick step broke"):
        loop.run()

    assert len(measured) == 2


def test_on_tick_measured_runs_while_the_hang_watchdog_watches(sim_clock: SimClock) -> None:
    """So a hang while writing the recording is reported too (ADR-0026)."""
    events: list[str] = []

    measuring_loop(
        sim_clock,
        RecordingTickStep(events, tick_count=2).run,
        lambda _lateness, _work_time: events.append("measured"),
        FakeHangWatchdog(events),
    ).run()

    assert events == ["arm", "tick", "measured", "disarm", "arm", "tick", "measured", "disarm"]
