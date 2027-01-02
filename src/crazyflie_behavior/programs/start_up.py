"""Start-up code every program shares (ADR-0026, ADR-0028, ADR-0035, ADR-0088, ADR-0115).

Choosing the drone, logging to the console and a log file, QuickEdit off in an
old Windows console window, logging the versions and tuning values, the run's
recording, and running the tick loop between connecting and disconnecting the
drone, with the interrupt signal as a stop request.
"""

import argparse
import ctypes
import importlib.metadata
import logging
import platform
import signal
import sys
import threading
from collections.abc import Callable, Generator, Mapping
from contextlib import contextmanager
from datetime import datetime
from enum import Enum
from pathlib import Path
from types import FrameType, TracebackType
from typing import Any, Protocol, Self, TextIO

from crazyflie_behavior.drone.crazyflie.adapter import CrazyflieAdapter, CrazyflieSettings
from crazyflie_behavior.drone.crazyflie.adapter_tuning import LogPeriods
from crazyflie_behavior.drone.interface import DroneInterface
from crazyflie_behavior.drone.mock_adapter import MockAdapter
from crazyflie_behavior.loop.tick_loop import HangWatchdog, TickLoop
from crazyflie_behavior.programs.console_output import console_output
from crazyflie_behavior.programs.tuning_values import FlightTuning, SharedFlightTuning, build_flight_tuning
from crazyflie_behavior.recording.encoding import CodeVersion, TuningGroupRecord
from crazyflie_behavior.recording.recorder import Recorder, read_code_version
from crazyflie_behavior.timing.clock import Clock
from crazyflie_behavior.tuning import TuningGroup, get_tuning_values_for

logger = logging.getLogger(__name__)

LOG_DIRECTORY = Path("logs")
"""Where each run's log file goes, relative to the working directory (git-ignored)."""
RECORDING_DIRECTORY = Path("recordings")
"""Where each run's recording goes, relative to the working directory (ADR-0034). The folder is committed
(ADR-0034, amended 2026-12-17)."""

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_INTERRUPT_SIGNAL = 130
"""The interrupt signal before the tick loop started: the usual exit code for a program it stopped.
A stop request from the interrupt signal during the run is the normal end, with exit code 0."""

_PROJECT_LOGGER = "crazyflie_behavior"
"""The parent of every logger in this project, including the programs' own."""

_FILE_FORMAT = "%(asctime)s %(levelname)s [%(threadName)s] %(name)s: %(message)s"

# Windows console input mode flags (wincon.h).
_ENABLE_QUICK_EDIT_MODE = 0x0040
_ENABLE_EXTENDED_FLAGS = 0x0080
_STANDARD_INPUT_HANDLE = 0xFFFFFFF6  # STD_INPUT_HANDLE, (DWORD)-10

# What signal.signal accepts and returns (typeshed spells it the same way).
_SignalHandler = Callable[[int, FrameType | None], Any] | int | signal.Handlers | None


class TickStep(Protocol):
    """What one tick does, in a fixed order, and what the program calls around the ticks.

    The tick loop gets only `run`. The program calls the other three: `connect` before the first tick,
    `stop_after_error` if a loop ended with an error, and `disconnect` last. After an error, a second loop runs the same
    tick step.
    """

    def connect(self) -> None:
        """Connect to the drone. May block."""
        ...

    def run(self, time: float, dt: float, is_stop_requested: bool) -> bool:
        """Do one tick's work. Return True when the job is done and the loop should stop.

        `time` is when this tick started, in seconds. `dt` is the seconds since the previous tick started, or 0.0 on the
        first tick. `time` is the loop's own: compare ages with `snapshot.time` (ADR-0046). `is_stop_requested` is
        True on every tick after a stop request. The loop then keeps ticking until this reports done, so a flying
        drone can land first (ADR-0083).
        """
        ...

    def stop_after_error(self) -> None:
        """An error ended the tick loop: end the run, so the ticks of a second loop only bring it to its end."""
        ...

    def disconnect(self) -> None:
        """Close the link, however the run ended, also when `connect()` failed. May block."""
        ...


def make_drone(
    use_crazyflie: bool,
    clock: Clock,
    shared_tuning: SharedFlightTuning,
    *,
    take_over_flight: bool = False,
    is_take_off_log_enabled: bool = False,
) -> DroneInterface:
    """The real Crazyflie only when asked for, with the run's shared tuning groups (ADR-0115), otherwise the mock
    adapter (ADR-0028).

    `take_over_flight` is for the rescue landing program only (ADR-0038). With `is_take_off_log_enabled`, the
    Crazyflie adapter runs its take-off block (ADR-0063), which the mock adapter doesn't have.
    """
    if use_crazyflie:
        settings = CrazyflieSettings(
            reading_limits=shared_tuning.reading_limits,
            take_off_and_landing_tuning=shared_tuning.take_off_and_landing,
            link_tuning=shared_tuning.link,
            log_periods=shared_tuning.log_periods,
            drone_profile=shared_tuning.drone_profile,
            take_over_flight=take_over_flight,
            is_take_off_log_enabled=is_take_off_log_enabled,
        )
        return CrazyflieAdapter(clock).make_interface(settings)
    return MockAdapter(clock, take_over_flight=take_over_flight).make_interface()


def add_take_off_log_option(parser: argparse.ArgumentParser) -> None:
    """`--take-off-log`, for the hover, failsafe and bench programs (ADR-0063, ADR-0065)."""
    log_periods = LogPeriods()  # the defaults: help comes before any tuning override
    parser.add_argument(
        "--take-off-log",
        action="store_true",
        dest="is_take_off_log_enabled",
        help=(
            "run the take-off block: attitude and motor power to the log file every "
            f"{log_periods.take_off_block_period_ms} ms, for {log_periods.take_off_block_duration:g} s from "
            "connecting and from each take-off (the Crazyflie only)"
        ),
    )


def add_set_option(parser: argparse.ArgumentParser) -> None:
    """`--set GROUP.NAME=VALUE`, for every program: a tuning override, repeatable (ADR-0116)."""
    parser.add_argument(
        "--set",
        action="append",
        default=[],
        dest="tuning_overrides",
        metavar="GROUP.NAME=VALUE",
        help="set a tuning value for this run, within its override range; repeat for more than one",
    )


def build_tuning_for_run(
    parser: argparse.ArgumentParser, set_arguments: list[str], own: Mapping[str, TuningGroup]
) -> FlightTuning:
    """The run's tuning groups with its `--set` overrides. A refused override is a usage error, exit code 2, before
    connecting (ADR-0116)."""
    try:
        return build_flight_tuning(SharedFlightTuning(), own, set_arguments)
    except ValueError as error:
        parser.error(f"--set: {error}")


def get_take_off_log_description(use_crazyflie: bool) -> str:
    """What a program's description adds when it runs with `--take-off-log`."""
    return ", with the take-off block" if use_crazyflie else ", with the take-off block (the mock adapter has none)"


def get_command_line_arguments(arguments: list[str] | None) -> tuple[str, ...]:
    """The arguments a program parses: `arguments`, or the command line's when None, as argparse takes them."""
    return tuple(sys.argv[1:] if arguments is None else arguments)


def make_recorder(use_crazyflie: bool, arguments: list[str] | None) -> Recorder:
    """The run's recorder. Its header names the adapter, "crazyflie" or "mock", and the program's arguments."""
    return Recorder("crazyflie" if use_crazyflie else "mock", get_command_line_arguments(arguments))


def run_program(
    program_name: str,
    description: str,
    tick_step: TickStep,
    clock: Clock,
    tuning: FlightTuning,
    recorder: Recorder | None = None,
    report_run_result: Callable[[], bool] | None = None,
) -> int:
    """Run a program: its log and its recording, then the tick loop between connecting and disconnecting.

    Returns the exit code: 0 when the tick loop ran until done, after a stop
    request too, 1 after an error, a lost link included (ADR-0084), 130 when the
    interrupt signal stopped the program before the tick loop started.
    Every error goes to the log with its stack trace (ADR-0020).
    The recording, if `recorder` is given, has its log file's name (ADR-0088). Before connecting, the log gets
    the code version, the Python and cflib versions and the `tuning` values, which the recording keeps too
    (ADR-0115). The hang watchdog takes its time limit from `tuning`'s tick group.
    `report_run_result`, if given, is called after a run that ended without an error, while the log is still
    open. It logs whether the run passed, and returns True if it did. If it didn't, the exit code is 1.
    """
    with logging_for_run(program_name) as log_file, quick_edit_off():
        try:
            logger.info("%s", description)
            code_version = read_code_version()
            log_versions_and_tuning(code_version, tuning)
            with _recording(recorder, program_name, log_file, code_version, tuning.get_group_records()):
                run_tick_loop(
                    tick_step,
                    clock,
                    log_file,
                    tuning.shared.tick.hang_timeout,
                    None if recorder is None else recorder.write_tick,
                )
            if report_run_result is not None and not report_run_result():
                return EXIT_ERROR
        except KeyboardInterrupt as interrupt:
            if interrupt.__context__ is not None:
                # The interrupt signal came while an error was being handled: log that error too (ADR-0020).
                logger.error(
                    "Interrupt signal before the tick loop started; the exception being handled then is below",
                    exc_info=True,
                )
            else:
                logger.info("Interrupt signal: stopped before the tick loop started")
            return EXIT_INTERRUPT_SIGNAL
        except Exception:
            logger.critical("The %s program stopped with an error", program_name, exc_info=True)
            return EXIT_ERROR
    return EXIT_OK


def log_versions_and_tuning(code_version: CodeVersion, tuning: FlightTuning) -> None:
    """Log which code and libraries run, and every tuning value, one per line under its group's name (ADR-0115).
    A tuning override shows its default too (ADR-0116).

    The tuning values go to the log file only: they'd fill the console.
    """
    tree_state = {True: "clean", False: "not clean", None: "unknown"}[code_version.is_tree_clean]
    logger.info(
        "Code version %s (%s), Python %s, cflib %s",
        code_version.commit or "unknown",
        tree_state,
        platform.python_version(),
        _get_cflib_version(),
    )
    for group_name, group in tuning.get_groups().items():
        lines = "\n".join(
            _format_tuning_value_line(tuning, group_name, name, value) for name, value in get_tuning_values_for(group)
        )
        logger.debug("Tuning values, %s:\n%s", group_name, lines)


def _format_tuning_value_line(tuning: FlightTuning, group_name: str, name: str, value: float | int) -> str:
    override = tuning.get_override_for(group_name, name)
    marker = "" if override is None else f" (default {override.default!r})"
    return f"    {name} = {value!r}{marker}"


def _get_cflib_version() -> str:
    try:
        return importlib.metadata.version("cflib")
    except importlib.metadata.PackageNotFoundError:
        return "unknown"


@contextmanager
def _recording(
    recorder: Recorder | None,
    program_name: str,
    log_file: TextIO,
    code_version: CodeVersion,
    tuning: tuple[TuningGroupRecord, ...],
) -> Generator[None]:
    """Start the recorder, and have it write the last line however the run ends (ADR-0087, ADR-0088)."""
    if recorder is None:
        yield
        return
    recorder.start(RECORDING_DIRECTORY / f"{Path(log_file.name).stem}.jsonl", program_name, code_version, tuning)
    try:
        yield
    except BaseException as error:
        recorder.finish(error)
        raise
    recorder.finish(None)


@contextmanager
def logging_for_run(
    program_name: str, log_directory: Path = LOG_DIRECTORY, console: TextIO | None = None
) -> Generator[TextIO]:
    """Log to the console (info and above) and to a new log file (everything of ours).

    The console, standard error by default, is written from a background
    thread; the log file on the thread that logs (ADR-0035).

    Libraries such as cflib log at info and above only: cflib logs every radio
    packet at debug level. Python warnings and errors in other threads are
    logged too. Yields the open log file, for the hang watchdog. On exit, the
    handlers, levels and thread hook are put back and warning capture is off.
    Exit waits up to `console_output.EXIT_TIME_LIMIT` for the console (ADR-0075).
    """
    log_directory.mkdir(parents=True, exist_ok=True)
    log_path = log_directory / f"{datetime.now():%Y-%m-%d_%H-%M-%S}_{program_name}.log"
    log_file = log_path.open("a", encoding="utf-8")
    file_handler = logging.StreamHandler(log_file)
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(logging.Formatter(_FILE_FORMAT))

    root_logger = logging.getLogger()
    project_logger = logging.getLogger(_PROJECT_LOGGER)
    previous_root_level = root_logger.level
    previous_project_level = project_logger.level
    previous_thread_hook = threading.excepthook
    try:
        root_logger.setLevel(logging.INFO)
        project_logger.setLevel(logging.DEBUG)
        root_logger.addHandler(file_handler)
        # Inside the file handler, so the console's exit warning still reaches the log file (ADR-0075).
        with console_output(console if console is not None else sys.stderr):
            logging.captureWarnings(True)
            threading.excepthook = _log_thread_error
            logger.info("Logging to %s", log_path)
            yield log_file
    finally:
        threading.excepthook = previous_thread_hook
        logging.captureWarnings(False)
        root_logger.removeHandler(file_handler)
        log_file.close()
        project_logger.setLevel(previous_project_level)
        root_logger.setLevel(previous_root_level)


def _log_thread_error(arguments: threading.ExceptHookArgs) -> None:
    """Log an error that ended another thread, instead of only printing it (ADR-0020)."""
    if issubclass(arguments.exc_type, SystemExit):
        return  # Python's default ignores these too
    thread_name = arguments.thread.name if arguments.thread is not None else "unknown"
    if arguments.exc_value is None:
        logger.critical("Error in thread %s: %s", thread_name, arguments.exc_type.__name__)
        return
    logger.critical(
        "Error in thread %s",
        thread_name,
        exc_info=(arguments.exc_type, arguments.exc_value, arguments.exc_traceback),
    )


def compute_mode_without_quick_edit(console_mode: int) -> int:
    """A console input mode with QuickEdit off. Windows only applies it with extended flags set."""
    return (console_mode & ~_ENABLE_QUICK_EDIT_MODE) | _ENABLE_EXTENDED_FLAGS


def compute_restored_mode(original_mode: int) -> int:
    """The original console input mode, with extended flags so Windows applies its QuickEdit bit."""
    return original_mode | _ENABLE_EXTENDED_FLAGS


@contextmanager
def quick_edit_off() -> Generator[None]:
    """Turn QuickEdit off while the program runs in an old Windows console window (ADR-0028).

    There, selecting text pauses the program the next time it writes to the
    console, which would stall a tick. Does nothing anywhere else: PyCharm's
    Run window, or another operating system.
    """
    if sys.platform != "win32":
        yield
        return
    from ctypes import wintypes  # Windows only

    # A private copy of kernel32 with declared types: a handle is pointer-sized
    # on 64-bit Windows, and ctypes would otherwise cut it to 32 bits.
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.GetStdHandle.argtypes = [wintypes.DWORD]
    kernel32.GetStdHandle.restype = wintypes.HANDLE
    kernel32.GetConsoleMode.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    kernel32.GetConsoleMode.restype = wintypes.BOOL
    kernel32.SetConsoleMode.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel32.SetConsoleMode.restype = wintypes.BOOL

    handle = kernel32.GetStdHandle(_STANDARD_INPUT_HANDLE)
    original_mode = wintypes.DWORD()
    if not kernel32.GetConsoleMode(handle, ctypes.byref(original_mode)):
        yield  # not a console window
        return
    if not kernel32.SetConsoleMode(handle, compute_mode_without_quick_edit(original_mode.value)):
        logger.warning(
            "Couldn't turn QuickEdit off (Windows error %d): "
            "selecting text in this console window can pause the program",
            ctypes.get_last_error(),
        )
        yield
        return
    logger.debug("QuickEdit is off in this console window until the program exits")
    try:
        yield
    finally:
        if not kernel32.SetConsoleMode(handle, compute_restored_mode(original_mode.value)):
            logger.warning("Couldn't turn QuickEdit back on (Windows error %d)", ctypes.get_last_error())


class _RunStage(Enum):
    """Where a run is, which decides what the interrupt signal does."""

    CONNECTING = "connecting"
    """Stops the program."""
    RUNNING = "running"
    """Makes a stop request."""
    LANDING_AFTER_AN_ERROR = "landing after an error"
    """Ignored: the flight is over already."""
    STOPPING = "stopping"
    """Ignored: a signal stopped the run already, or it's disconnecting."""


class _InterruptSignalHandler:
    """The interrupt signal during one run: an error while connecting, then a stop request (ADR-0026).

    While connecting, nothing is commanded (a drone found flying is left as it
    is: ADR-0038), so the first signal raises KeyboardInterrupt, as Python does
    by default, and the program stops. (The Crazyflie adapter waits in short
    slices while connecting, so this works on Windows too: ADR-0029.) Once
    connected, the first signal makes a stop request instead. Every other signal
    is ignored, so it can't cut the landing, or disconnecting, short.
    The handler never logs: a log write that a signal interrupts can fail with a
    "reentrant call" error. Python runs signal handlers on the main thread, so
    this must be used there.
    """

    def __init__(self, tick_loop: TickLoop) -> None:
        self._tick_loop = tick_loop
        self._stage = _RunStage.CONNECTING
        # For the two log lines. Only a signal changes them, so setting the stage can't undo what a signal noted.
        self._has_made_stop_request = False
        self._ignored_signal_count = 0
        self._previous_handler: _SignalHandler = None

    def __enter__(self) -> Self:
        self._previous_handler = signal.signal(signal.SIGINT, self._on_interrupt_signal)
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        # Logged before the old handler is back, so a signal during these lines is still ignored.
        if self._has_made_stop_request:
            logger.info("The interrupt signal made the stop request")
        if self._ignored_signal_count > 0:
            logger.warning(
                "The interrupt signal came while stopping and was ignored (times: %d), so stopping wasn't cut short",
                self._ignored_signal_count,
            )
        # None means the old handler wasn't set from Python; the default stands in.
        previous_handler = self._previous_handler
        signal.signal(signal.SIGINT, previous_handler if previous_handler is not None else signal.SIG_DFL)

    def set_stage(self, stage: _RunStage) -> None:
        """What the interrupt signal does from now on."""
        self._stage = stage

    def _on_interrupt_signal(self, _signal_number: int, _frame: FrameType | None) -> None:
        match self._stage:
            case _RunStage.CONNECTING:
                self._stage = _RunStage.STOPPING
                raise KeyboardInterrupt
            case _RunStage.RUNNING:
                self._stage = _RunStage.STOPPING
                self._has_made_stop_request = True
                self._tick_loop.request_stop()
            case _RunStage.LANDING_AFTER_AN_ERROR | _RunStage.STOPPING:
                self._ignored_signal_count += 1


def run_tick_loop(
    tick_step: TickStep,
    clock: Clock,
    log_file: TextIO,
    hang_timeout: float,
    on_tick_measured: Callable[[float, float], None] | None = None,
) -> None:
    """Connect, run the tick loop until it's done, then disconnect (ADR-0026).

    After an error ends the loop, a second one runs the same tick step with its flight over, so a flying drone lands
    with the same landing as always. The first error rises once it's down. A second error rises instead, with the first
    as its context, and disconnecting then sends the last-resort landing. After a lost link nothing can be sent, so
    there's no second loop.

    Disconnecting always happens, also after an error or a failed connect (it does nothing if nothing is connected).
    Once connected, the interrupt signal is a stop request: a flying drone lands inside the tick loop, and a later
    signal can't cut the landing short (ADR-0083). While connecting, nothing is commanded, so the interrupt signal stops
    the program (ADR-0028, ADR-0029, ADR-0038). Its handler is in place before connecting and stays until after the
    landing.

    `on_tick_measured` gets each tick's lateness and work time, for the recorder (ADR-0088).
    """

    def make_tick_loop() -> TickLoop:
        return TickLoop(clock, tick_step.run, HangWatchdog(log_file, hang_timeout), on_tick_measured=on_tick_measured)

    # Before connecting: the hang watchdog raises for a log file it can't write.
    tick_loop = make_tick_loop()
    with _InterruptSignalHandler(tick_loop) as interrupt_signal_handler:
        try:
            tick_step.connect()
            interrupt_signal_handler.set_stage(_RunStage.RUNNING)
            try:
                tick_loop.run()
            except ConnectionError:
                raise
            except BaseException:
                interrupt_signal_handler.set_stage(_RunStage.LANDING_AFTER_AN_ERROR)
                # Logged at once, in case the landing hangs.
                logger.exception("An error ended the tick loop. A second tick loop lands the drone if it's flying.")
                tick_step.stop_after_error()
                make_tick_loop().run()
                raise
        finally:
            interrupt_signal_handler.set_stage(_RunStage.STOPPING)
            tick_step.disconnect()
