"""The programs' shared start-up code (ADR-0026, ADR-0028): logging, QuickEdit and the interrupt signal.

The interrupt signal tests send it with `signal.raise_signal`, which runs the
handler on the main thread just as Ctrl+C in the console would.
"""

import ctypes
import logging
import re
import signal
import sys
import threading
import warnings
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import TextIO

import pytest
from tests.default_tuning import SAFETY_TUNING, TICK_TUNING, MockAdapterWithDefaults

from crazyflie_behavior.drone.crazyflie.adapter import CrazyflieAdapter
from crazyflie_behavior.drone.mock_adapter import MockAdapter
from crazyflie_behavior.loop.tick_loop import TickStep
from crazyflie_behavior.programs import start_up as start_up_module
from crazyflie_behavior.programs.start_up import (
    compute_mode_without_quick_edit,
    compute_restored_mode,
    get_command_line_arguments,
    get_take_off_log_description,
    logging_for_run,
    make_drone,
    make_recorder,
    quick_edit_off,
    run_program,
    run_tick_loop,
)
from crazyflie_behavior.programs.tuning_values import FlightTuning, SharedFlightTuning
from crazyflie_behavior.recording.encoding import (
    CodeVersion,
    LastLine,
    RecordedError,
    Recording,
    read_recording,
)
from crazyflie_behavior.recording.recorder import Recorder
from crazyflie_behavior.timing.clock import SimClock

START_UP_LOGGER = "crazyflie_behavior.programs.start_up"
GIVE_UP_AFTER_TICKS = 100
"""Fakes that would otherwise tick forever report done after this many ticks, so
a broken stop path fails its test instead of hanging it."""


def run_without_keyboard_interrupt(drone: MockAdapter, tick_step: TickStep, clock: SimClock, log_file: TextIO) -> None:
    """Run the tick loop; a KeyboardInterrupt fails the test instead of stopping pytest."""
    try:
        run_tick_loop(drone, tick_step, clock, log_file, TICK_TUNING.hang_timeout)
    except KeyboardInterrupt:
        pytest.fail("The interrupt signal raised KeyboardInterrupt instead of making a stop request")


def the_log_file_text(log_directory: Path) -> str:
    log_files = list(log_directory.glob("*.log"))
    assert len(log_files) == 1
    return log_files[0].read_text(encoding="utf-8")


class InterruptSignalOnMessage(logging.Handler):
    """Sends the interrupt signal while a log message containing `text` is written."""

    def __init__(self, text: str) -> None:
        super().__init__()
        self._text = text

    def emit(self, record: logging.LogRecord) -> None:
        if self._text in record.getMessage():
            signal.raise_signal(signal.SIGINT)


@contextmanager
def interrupt_signal_when_logged(text: str) -> Generator[None]:
    """While active, the start-up code's log message containing `text` brings the interrupt signal."""
    handler = InterruptSignalOnMessage(text)
    start_up_logger = logging.getLogger(START_UP_LOGGER)
    start_up_logger.addHandler(handler)
    try:
        yield
    finally:
        start_up_logger.removeHandler(handler)


# --- Logging (ADR-0028) ---------------------------------------------------------


def test_the_log_file_gets_everything(tmp_path: Path) -> None:
    with logging_for_run("test", tmp_path):
        logging.getLogger("crazyflie_behavior.test_program").debug("a detail")
        logging.getLogger("crazyflie_behavior.test_program").info("an event")

    log_text = the_log_file_text(tmp_path)
    assert "a detail" in log_text
    assert "an event" in log_text


def test_the_console_shows_info_and_above(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    with logging_for_run("test", tmp_path):
        logging.getLogger("crazyflie_behavior.test_program").debug("a detail")
        logging.getLogger("crazyflie_behavior.test_program").info("an event")

    console = capsys.readouterr().err
    assert "an event" in console
    assert "a detail" not in console


def test_libraries_debug_lines_stay_out_of_the_log(tmp_path: Path) -> None:
    with logging_for_run("test", tmp_path):
        logging.getLogger("cflib.crazyflie").debug("every radio packet")
        logging.getLogger("cflib.crazyflie").warning("a link warning")

    log_text = the_log_file_text(tmp_path)
    assert "every radio packet" not in log_text
    assert "a link warning" in log_text


def test_the_log_file_is_named_after_the_start_time_and_the_program(tmp_path: Path) -> None:
    with logging_for_run("bench", tmp_path):
        pass

    names = [path.name for path in tmp_path.glob("*.log")]
    assert len(names) == 1
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}_bench\.log", names[0])


def test_python_warnings_go_to_the_log(tmp_path: Path) -> None:
    with logging_for_run("test", tmp_path), warnings.catch_warnings():
        warnings.simplefilter("always")
        warnings.warn("careful with that", UserWarning, stacklevel=1)

    assert "careful with that" in the_log_file_text(tmp_path)


def test_errors_in_other_threads_go_to_the_log(tmp_path: Path) -> None:
    def fail() -> None:
        raise RuntimeError("the helper thread broke")

    with logging_for_run("test", tmp_path):
        thread = threading.Thread(target=fail, name="helper")
        thread.start()
        thread.join()

    log_text = the_log_file_text(tmp_path)
    assert "Error in thread helper" in log_text
    assert "the helper thread broke" in log_text


def test_logging_for_run_puts_everything_back_afterwards(tmp_path: Path) -> None:
    root_logger = logging.getLogger()
    project_logger = logging.getLogger("crazyflie_behavior")
    handlers_before = list(root_logger.handlers)
    level_before = root_logger.level
    project_level_before = project_logger.level
    thread_hook_before = threading.excepthook
    show_warning_before = warnings.showwarning

    with logging_for_run("test", tmp_path) as log_file:
        pass

    assert root_logger.handlers == handlers_before
    assert root_logger.level == level_before
    assert project_logger.level == project_level_before
    assert threading.excepthook is thread_hook_before
    assert warnings.showwarning is show_warning_before
    assert log_file.closed


# --- QuickEdit (ADR-0028) -------------------------------------------------------

QUICK_EDIT = 0x0040
EXTENDED_FLAGS = 0x0080


def test_turning_quick_edit_off_keeps_every_other_console_setting() -> None:
    other_settings = 0x0007  # processed input, line input, echo
    console_mode = other_settings | QUICK_EDIT  # no extended flags yet

    new_mode = compute_mode_without_quick_edit(console_mode)

    # Windows applies the change only with extended flags set.
    assert new_mode == other_settings | EXTENDED_FLAGS


def test_restoring_the_console_mode_brings_quick_edit_back() -> None:
    original_mode = 0x0007 | QUICK_EDIT  # no extended flags

    # Without extended flags, Windows would ignore the QuickEdit bit.
    assert compute_restored_mode(original_mode) == original_mode | EXTENDED_FLAGS


def test_quick_edit_off_is_safe_anywhere() -> None:
    # Under pytest, standard input is usually not a console window: nothing to change.
    with quick_edit_off():
        pass


def a_console_window(monkeypatch: pytest.MonkeyPatch, set_console_mode_results: list[bool]) -> None:
    """Stand in a fake kernel32: a console window whose mode changes succeed or fail in turn."""
    results = iter(set_console_mode_results)

    def get_std_handle(_which: int) -> int:
        return 1

    def get_console_mode(_handle: int, _mode: object) -> bool:
        return True

    def set_console_mode(_handle: int, _mode: int) -> bool:
        return next(results)

    def load_library(*_arguments: object, **_keywords: object) -> SimpleNamespace:
        return SimpleNamespace(
            GetStdHandle=get_std_handle, GetConsoleMode=get_console_mode, SetConsoleMode=set_console_mode
        )

    monkeypatch.setattr(ctypes, "WinDLL", load_library)


@pytest.mark.skipif(sys.platform != "win32", reason="the console mode exists only on Windows")
def test_quick_edit_that_cant_be_turned_off_is_a_warning(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG, logger=START_UP_LOGGER)
    a_console_window(monkeypatch, set_console_mode_results=[False])

    with quick_edit_off():
        pass

    assert [record.levelno for record in caplog.records] == [logging.WARNING]
    assert caplog.messages[0].startswith("Couldn't turn QuickEdit off")


@pytest.mark.skipif(sys.platform != "win32", reason="the console mode exists only on Windows")
def test_quick_edit_that_cant_be_turned_back_on_is_a_warning(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG, logger=START_UP_LOGGER)
    a_console_window(monkeypatch, set_console_mode_results=[True, False])

    with quick_edit_off():
        pass

    assert caplog.messages[-1].startswith("Couldn't turn QuickEdit back on")


# --- Running the tick loop, and the interrupt signal (ADR-0026, ADR-0028) -------


@pytest.fixture
def log_file(tmp_path: Path) -> Generator[TextIO]:
    with (tmp_path / "run.log").open("w", encoding="utf-8") as file:
        yield file


class CountingTickStep(TickStep):
    """A fake tick step that runs a set number of ticks, sending the interrupt signal on some.

    A stop request makes its next tick report done.
    """

    def __init__(self, tick_count: int, interrupt_signal_on_ticks: tuple[int, ...] = ()) -> None:
        self._tick_count = tick_count
        self._interrupt_signal_on_ticks = interrupt_signal_on_ticks
        self.ticks_run = 0
        self.stop_requests: list[int] = []
        """The ticks run when each stop request arrived."""

    def request_stop(self) -> None:
        self.stop_requests.append(self.ticks_run)

    def run(self, time: float, dt: float) -> bool:
        tick_number = self.ticks_run
        self.ticks_run += 1
        if tick_number in self._interrupt_signal_on_ticks:
            signal.raise_signal(signal.SIGINT)
        return self.ticks_run >= self._tick_count or bool(self.stop_requests)


class FailingTickStep(TickStep):
    def request_stop(self) -> None:
        pytest.fail("No stop request in these tests")

    def run(self, time: float, dt: float) -> bool:
        raise RuntimeError("the tick step broke")


class InterruptSignalWhileConnectingDrone(MockAdapterWithDefaults):
    """A mock drone that gets the interrupt signal while it connects."""

    def connect(self) -> None:
        super().connect()
        signal.raise_signal(signal.SIGINT)


class InterruptSignalTwiceWhileConnectingDrone(MockAdapterWithDefaults):
    """A mock drone that gets the interrupt signal while it connects, and again during the cleanup."""

    def connect(self) -> None:
        super().connect()
        signal.raise_signal(signal.SIGINT)

    def disconnect(self) -> None:
        signal.raise_signal(signal.SIGINT)
        super().disconnect()
        self.command_log.append("cleanup finished")


class InterruptSignalDuringLandingDrone(MockAdapterWithDefaults):
    """A mock drone that gets the interrupt signal while it lands."""

    def disconnect(self) -> None:
        signal.raise_signal(signal.SIGINT)
        super().disconnect()
        self.command_log.append("landing finished")


def test_the_drone_is_connected_for_the_ticks_and_disconnected_after(log_file: TextIO, sim_clock: SimClock) -> None:
    clock = sim_clock
    drone = MockAdapterWithDefaults(clock)
    tick_step = CountingTickStep(3)

    run_tick_loop(drone, tick_step, clock, log_file, TICK_TUNING.hang_timeout)

    assert tick_step.ticks_run == 3
    assert drone.command_log == ["connect", "disconnect"]


def test_the_drone_is_disconnected_even_when_a_tick_raises(log_file: TextIO, sim_clock: SimClock) -> None:
    clock = sim_clock
    drone = MockAdapterWithDefaults(clock)

    with pytest.raises(RuntimeError, match="the tick step broke"):
        run_tick_loop(drone, FailingTickStep(), clock, log_file, TICK_TUNING.hang_timeout)

    assert drone.command_log == ["connect", "disconnect"]


def test_the_interrupt_signal_once_connected_is_a_stop_request_for_the_tick_step(
    log_file: TextIO,
    sim_clock: SimClock,
) -> None:
    clock = sim_clock
    tick_step = CountingTickStep(GIVE_UP_AFTER_TICKS, interrupt_signal_on_ticks=(1,))

    run_without_keyboard_interrupt(MockAdapterWithDefaults(clock), tick_step, clock, log_file)

    assert tick_step.stop_requests == [2]
    assert tick_step.ticks_run == 3  # the tick step ended the run on its next tick


def test_the_interrupt_signal_during_the_landing_is_ignored_so_the_landing_finishes(
    log_file: TextIO, caplog: pytest.LogCaptureFixture, sim_clock: SimClock
) -> None:
    caplog.set_level(logging.INFO, logger=START_UP_LOGGER)
    clock = sim_clock
    drone = InterruptSignalDuringLandingDrone(clock)
    tick_step = CountingTickStep(GIVE_UP_AFTER_TICKS, interrupt_signal_on_ticks=(0,))

    run_without_keyboard_interrupt(drone, tick_step, clock, log_file)

    assert drone.command_log[-1] == "landing finished"
    assert "The interrupt signal made the stop request" in caplog.messages
    assert any("ignored (times: 1)" in message for message in caplog.messages)


def test_the_interrupt_signal_while_the_end_of_a_run_is_logged_is_ignored(
    log_file: TextIO, caplog: pytest.LogCaptureFixture, sim_clock: SimClock
) -> None:
    caplog.set_level(logging.INFO, logger=START_UP_LOGGER)
    clock = sim_clock
    tick_step = CountingTickStep(GIVE_UP_AFTER_TICKS, interrupt_signal_on_ticks=(0,))

    with interrupt_signal_when_logged("made the stop request"):
        run_without_keyboard_interrupt(MockAdapterWithDefaults(clock), tick_step, clock, log_file)

    assert any("ignored (times: 1)" in message for message in caplog.messages)


def test_the_interrupt_signal_while_connecting_stops_at_once_and_still_disconnects(
    log_file: TextIO, sim_clock: SimClock
) -> None:
    clock = sim_clock
    drone = InterruptSignalWhileConnectingDrone(clock)
    tick_step = CountingTickStep(GIVE_UP_AFTER_TICKS)

    # Nothing is flying yet, so the interrupt signal stops the program as Python normally does.
    with pytest.raises(KeyboardInterrupt):
        run_tick_loop(drone, tick_step, clock, log_file, TICK_TUNING.hang_timeout)

    assert tick_step.ticks_run == 0
    assert drone.command_log == ["connect", "disconnect"]


def test_a_second_interrupt_signal_while_connecting_doesnt_cut_the_cleanup_short(
    log_file: TextIO,
    sim_clock: SimClock,
) -> None:
    clock = sim_clock
    drone = InterruptSignalTwiceWhileConnectingDrone(clock)

    with pytest.raises(KeyboardInterrupt):
        run_tick_loop(drone, CountingTickStep(GIVE_UP_AFTER_TICKS), clock, log_file, TICK_TUNING.hang_timeout)

    assert drone.command_log[-1] == "cleanup finished"


def test_the_previous_interrupt_signal_handler_is_back_after_a_run(log_file: TextIO, sim_clock: SimClock) -> None:
    handler_before = signal.getsignal(signal.SIGINT)
    clock = sim_clock

    run_tick_loop(MockAdapterWithDefaults(clock), CountingTickStep(1), clock, log_file, TICK_TUNING.hang_timeout)

    assert signal.getsignal(signal.SIGINT) is handler_before


# --- Running a program (ADR-0028) -----------------------------------------------


def test_the_mock_adapter_is_the_default_and_the_crazyflie_needs_the_flag(sim_clock: SimClock) -> None:
    clock = sim_clock

    assert isinstance(make_drone(use_crazyflie=False, clock=clock, shared_tuning=SharedFlightTuning()), MockAdapter)
    assert isinstance(make_drone(use_crazyflie=True, clock=clock, shared_tuning=SharedFlightTuning()), CrazyflieAdapter)


def test_make_drone_passes_the_take_over_setting_on_to_either_adapter(sim_clock: SimClock) -> None:
    clock = sim_clock

    mock_drone = make_drone(use_crazyflie=False, clock=clock, shared_tuning=SharedFlightTuning(), take_over_flight=True)
    mock_drone.connect()
    mock_status = mock_drone.take_snapshot(0.0).drone_status
    crazyflie = make_drone(use_crazyflie=True, clock=clock, shared_tuning=SharedFlightTuning(), take_over_flight=True)

    assert mock_status is not None
    assert mock_status.value.is_flying
    assert isinstance(crazyflie, CrazyflieAdapter)
    assert crazyflie._take_over_flight  # pyright: ignore[reportPrivateUsage]


TEST_TUNING = FlightTuning(replace(SharedFlightTuning(), safety=replace(SAFETY_TUNING, battery_sag_voltage=0.4)), ())
"""The default tuning groups, but for one value, so a test can tell the run's values from the defaults."""


def run_test_program(clock: SimClock, tick_step: TickStep) -> int:
    return run_program(
        "test", "Test program, the mock adapter", MockAdapterWithDefaults(clock), tick_step, clock, TEST_TUNING
    )


def test_start_up_logs_the_versions_and_tuning_values_before_connecting(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sim_clock: SimClock, capsys: pytest.CaptureFixture[str]
) -> None:
    """ADR-0115. `run_tick_loop()` connects the drone, so the log when it's called is the log before connecting.
    The tuning values stay off the console."""
    monkeypatch.chdir(tmp_path)
    log_before_connecting: list[str] = []

    def read_the_log_instead(*_arguments: object) -> None:
        log_before_connecting.append(the_log_file_text(tmp_path / "logs"))

    monkeypatch.setattr(start_up_module, "run_tick_loop", read_the_log_instead)

    assert run_test_program(sim_clock, CountingTickStep(1)) == 0

    [log_text] = log_before_connecting
    assert re.search(r"Code version \S+ \((clean|not clean|unknown)\), Python 3\.\d+\.\d+, cflib \S+", log_text)
    safety_lines = (
        "Tuning values, safety:\n"
        "    battery_stale_after = 3.0\n    low_battery_voltage = 3.2\n    battery_sag_voltage = 0.4\n"
    )
    assert safety_lines in log_text
    assert "Tuning values, tick:\n    flight_end_time_limit = 60.0\n    hang_timeout = 1.0\n" in log_text
    console = capsys.readouterr().err
    assert "Code version" in console
    assert "Tuning values" not in console


def test_a_program_that_runs_until_done_ends_with_exit_code_0(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sim_clock: SimClock
) -> None:
    monkeypatch.chdir(tmp_path)

    assert run_test_program(sim_clock, CountingTickStep(3)) == 0
    log_text = the_log_file_text(tmp_path / "logs")
    assert "Test program, the mock adapter" in log_text
    assert "Tick loop summary: ticks: 3" in log_text


def test_the_interrupt_signal_while_connecting_ends_a_program_with_exit_code_130(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sim_clock: SimClock
) -> None:
    monkeypatch.chdir(tmp_path)

    def interrupted(*_arguments: object) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr(start_up_module, "run_tick_loop", interrupted)

    assert run_test_program(sim_clock, CountingTickStep(1)) == 130
    assert "stopped before the tick loop started" in the_log_file_text(tmp_path / "logs")


def test_the_interrupt_signal_while_a_program_logs_its_description_ends_it_with_exit_code_130(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sim_clock: SimClock
) -> None:
    monkeypatch.chdir(tmp_path)

    with interrupt_signal_when_logged("Test program, the mock adapter"):
        try:
            exit_code = run_test_program(sim_clock, CountingTickStep(1))
        except KeyboardInterrupt:
            pytest.fail("The interrupt signal escaped the program as KeyboardInterrupt")

    assert exit_code == 130


def test_an_error_cut_short_by_the_interrupt_signal_still_goes_to_the_log(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sim_clock: SimClock
) -> None:
    monkeypatch.chdir(tmp_path)

    def interrupted_while_failing(*_arguments: object) -> None:
        try:
            raise RuntimeError("Flow deck not detected")
        except RuntimeError as error:
            raise KeyboardInterrupt from error

    monkeypatch.setattr(start_up_module, "run_tick_loop", interrupted_while_failing)

    assert run_test_program(sim_clock, CountingTickStep(1)) == 130
    assert "Flow deck not detected" in the_log_file_text(tmp_path / "logs")


def test_an_error_ends_a_program_with_exit_code_1_and_goes_to_the_log(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sim_clock: SimClock
) -> None:
    monkeypatch.chdir(tmp_path)

    assert run_test_program(sim_clock, FailingTickStep()) == 1
    log_text = the_log_file_text(tmp_path / "logs")
    assert "The test program stopped with an error" in log_text
    assert "the tick step broke" in log_text


def test_make_drone_passes_the_take_off_log_on_to_the_crazyflie_adapter(sim_clock: SimClock) -> None:
    clock = sim_clock

    mock_drone = make_drone(
        use_crazyflie=False, clock=clock, shared_tuning=SharedFlightTuning(), is_take_off_log_enabled=True
    )
    crazyflie = make_drone(
        use_crazyflie=True, clock=clock, shared_tuning=SharedFlightTuning(), is_take_off_log_enabled=True
    )
    default_drone = make_drone(use_crazyflie=True, clock=clock, shared_tuning=SharedFlightTuning())

    assert isinstance(mock_drone, MockAdapter)  # it has no take-off block
    assert isinstance(crazyflie, CrazyflieAdapter)
    assert crazyflie._is_take_off_log_enabled  # pyright: ignore[reportPrivateUsage]
    assert isinstance(default_drone, CrazyflieAdapter)
    assert not default_drone._is_take_off_log_enabled  # pyright: ignore[reportPrivateUsage]


def test_the_description_says_when_the_take_off_block_runs_and_when_the_adapter_has_none() -> None:
    assert get_take_off_log_description(use_crazyflie=True) == ", with the take-off block"
    assert get_take_off_log_description(use_crazyflie=False) == ", with the take-off block (the mock adapter has none)"


# --- The recording (ADR-0088) ---------------------------------------------------------


def run_recorded_test_program(clock: SimClock, tick_step: TickStep) -> int:
    recorder = Recorder("mock", ["--test-argument"])
    return run_program(
        "test",
        "Test program, the mock adapter",
        MockAdapterWithDefaults(clock),
        tick_step,
        clock,
        TEST_TUNING,
        recorder,
    )


def the_recording(tmp_path: Path) -> Recording:
    [path] = (tmp_path / "recordings").glob("*.jsonl")
    return read_recording(path)


def test_a_program_with_a_recorder_records_its_run_under_its_log_files_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sim_clock: SimClock
) -> None:
    monkeypatch.chdir(tmp_path)

    assert run_recorded_test_program(sim_clock, CountingTickStep(3)) == 0

    [log_file] = (tmp_path / "logs").glob("*.log")
    recording = read_recording(tmp_path / "recordings" / f"{log_file.stem}.jsonl")
    assert recording.header.program == "test"
    assert recording.header.adapter == "mock"
    assert recording.header.arguments == ("--test-argument",)
    assert [tick.tick_number for tick in recording.ticks] == [0, 1, 2]
    assert recording.last_line == LastLine(None)


def test_an_error_that_ends_a_run_is_named_in_its_recordings_last_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sim_clock: SimClock
) -> None:
    monkeypatch.chdir(tmp_path)

    assert run_recorded_test_program(sim_clock, FailingTickStep()) == 1

    recording = the_recording(tmp_path)
    assert len(recording.ticks) == 1  # the tick that raised, with its timing
    assert recording.last_line == LastLine(RecordedError("RuntimeError", "the tick step broke"))


def test_the_interrupt_signal_while_connecting_is_named_in_the_recordings_last_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sim_clock: SimClock
) -> None:
    monkeypatch.chdir(tmp_path)

    def interrupted(*_arguments: object) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr(start_up_module, "run_tick_loop", interrupted)

    assert run_recorded_test_program(sim_clock, CountingTickStep(1)) == 130
    recording = the_recording(tmp_path)
    assert recording.ticks == ()
    assert recording.last_line == LastLine(RecordedError("KeyboardInterrupt", ""))


def test_a_recording_has_the_arguments_a_program_was_given_or_else_the_command_lines(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(sys, "argv", ["hover.py", "--chirp"])

    assert get_command_line_arguments(None) == ("--chirp",)
    assert get_command_line_arguments(["--hover-seconds", "1"]) == ("--hover-seconds", "1")


@pytest.mark.parametrize(("use_crazyflie", "adapter"), [(True, "crazyflie"), (False, "mock")])
def test_a_recordings_header_names_the_adapter_by_its_short_name(
    use_crazyflie: bool, adapter: str, tmp_path: Path
) -> None:
    recorder = make_recorder(use_crazyflie, [])

    recorder.start(tmp_path / "run.jsonl", "test", CodeVersion(None, None), ())
    recorder.finish(None)

    assert read_recording(tmp_path / "run.jsonl").header.adapter == adapter
