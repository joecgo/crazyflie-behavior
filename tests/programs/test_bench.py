"""The bench program (ADR-0028)."""

import logging
import signal
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path

import pytest
from tests.loop.flight_test_helpers import WatchedDrone
from tests.programs.program_test_helpers import use_drone

from crazyflie_behavior.drone.connection_helpers import LinkClosure
from crazyflie_behavior.drone.mock_adapter import MockAdapter
from crazyflie_behavior.programs import bench as bench_module
from crazyflie_behavior.programs.bench import BenchTickStep, format_snapshot_summary, main
from crazyflie_behavior.snapshot import RangeDirection, RangeReading, RangeReadings, Snapshot
from crazyflie_behavior.timing.clock import SimClock

BENCH_LOGGER = "crazyflie_behavior.programs.bench"
TICK_PERIOD = 0.25
"""Quarter-second ticks keep every time exact in binary."""
GIVE_UP_AFTER_TICKS = 100
"""A fake that would otherwise tick forever reports done after this many ticks."""


def connected_mock(clock: SimClock) -> MockAdapter:
    drone = MockAdapter(clock)
    drone.connect()
    return drone


def connected_bench(drone: MockAdapter) -> BenchTickStep:
    tick_step = BenchTickStep(drone.make_interface())
    tick_step.connect()
    return tick_step


def run_ticks(tick_step: BenchTickStep, clock: SimClock, tick_count: int) -> None:
    for _ in range(tick_count):
        tick_step.run(clock.now(), TICK_PERIOD)
        clock.advance(TICK_PERIOD)


def the_log_file_text(log_directory: Path) -> str:
    log_files = list(log_directory.glob("*.log"))
    assert len(log_files) == 1
    return log_files[0].read_text(encoding="utf-8")


def wait_for_log_line(log_directory: Path, text: str, timeout: float) -> None:
    """Wait, in real time, until a log file in the directory contains `text`."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        for log_file in log_directory.glob("*.log"):
            if text in log_file.read_text(encoding="utf-8"):
                return
        time.sleep(0.05)
    pytest.fail(f"No log line with {text!r} within {timeout} s")


# --- The bench tick step ----------------------------------------------------------


def test_the_bench_tick_step_never_commands_the_drone(sim_clock: SimClock) -> None:
    drone = MockAdapter(sim_clock)
    tick_step = connected_bench(drone)

    run_ticks(tick_step, sim_clock, tick_count=40)
    tick_step.disconnect()

    assert drone.sent_commands == []
    assert drone.link_closure is LinkClosure.AT_ONCE


@pytest.mark.parametrize("stop", [BenchTickStep.request_stop, BenchTickStep.stop_after_error])
def test_a_stop_request_or_an_error_makes_the_next_bench_tick_report_done(
    stop: Callable[[BenchTickStep], None], sim_clock: SimClock
) -> None:
    """There's nothing to land."""
    tick_step = connected_bench(MockAdapter(sim_clock))
    is_done_before = tick_step.run(sim_clock.now(), TICK_PERIOD)
    sim_clock.advance(TICK_PERIOD)

    stop(tick_step)

    assert not is_done_before
    assert tick_step.run(sim_clock.now(), TICK_PERIOD)


def test_the_console_gets_a_summary_once_a_second(caplog: pytest.LogCaptureFixture, sim_clock: SimClock) -> None:
    caplog.set_level(logging.INFO, logger=BENCH_LOGGER)

    # Ticks at 0, 0.25, ..., 2.0 s: summaries at 0, 1 and 2 s.
    run_ticks(connected_bench(MockAdapter(sim_clock)), sim_clock, tick_count=9)

    assert len([r for r in caplog.records if r.levelno == logging.INFO]) == 3


# --- The summary ----------------------------------------------------------------


def test_the_summary_shows_each_value_and_how_old_it_is(sim_clock: SimClock) -> None:
    sim_clock.advance(10.0)
    drone = connected_mock(sim_clock)
    sim_clock.advance(0.125)
    drone.set_range_reading(RangeDirection.DOWN, RangeReading.at_distance(0.03))
    drone.stop_telemetry()  # nothing more arrives
    sim_clock.advance(0.125)

    summary = format_snapshot_summary(drone.take_snapshot(0.25))

    assert "position 0.00, 0.00, 0.01 m (250 ms old)" in summary
    assert "velocity 0.00, 0.00, 0.00 m/s (250 ms old)" in summary
    assert "battery 4.00 V (250 ms old)" in summary
    assert "status armed no, flying no, crashed no, tumbled no" in summary
    assert "front out of range (250 ms old)" in summary
    assert "down 0.03 m (125 ms old)" in summary


def test_the_summary_says_when_a_value_has_not_arrived_yet() -> None:
    no_readings = RangeReadings(None, None, None, None, None, None)
    snapshot = Snapshot(
        time=0.0,
        dt=0.0,
        position_estimate=None,
        velocity_estimate=None,
        velocity_uncertainty=None,
        range_readings=no_readings,
        battery_voltage=None,
        drone_status=None,
    )

    summary = format_snapshot_summary(snapshot)

    assert "position no reading yet" in summary
    assert "battery no reading yet" in summary
    assert "down no reading yet" in summary


def test_the_summary_covers_every_range_direction(sim_clock: SimClock) -> None:
    summary = format_snapshot_summary(connected_mock(sim_clock).take_snapshot(0.0))

    for direction in RangeDirection:
        assert f"| {direction.value} " in summary
    assert "| down 0.02 m" in summary  # the mock's floor reading (ADR-0052); the others are clear


def test_the_summary_marks_an_invalid_range_reading(sim_clock: SimClock) -> None:
    drone = connected_mock(sim_clock)
    drone.set_range_reading(RangeDirection.UP, RangeReading.invalid())

    summary = format_snapshot_summary(drone.take_snapshot(0.0))

    assert "up invalid" in summary


# --- The program ------------------------------------------------------------------


@pytest.mark.usefixtures("bench_interrupted_on_its_third_tick")
def test_the_bench_program_runs_with_the_mock_adapter_until_the_interrupt_signal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)

    try:
        exit_code = main([])
    except KeyboardInterrupt:
        pytest.fail("The interrupt signal raised KeyboardInterrupt instead of making a stop request")

    assert exit_code == 0
    log_text = the_log_file_text(tmp_path / "logs")
    assert "Bench program, the mock adapter" in log_text
    assert "Tick 0: lateness" in log_text  # the debug lines reach the file
    assert "The interrupt signal made the stop request" in log_text
    assert "Tick loop summary: ticks: 4" in log_text  # the stop request ends the run on the next tick


def test_a_link_lost_on_the_floor_ends_the_run_at_once_with_1_and_says_the_drone_wasnt_flying(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sim_clock: SimClock
) -> None:
    monkeypatch.chdir(tmp_path)

    def lose_the_link_on_the_third_tick(number: int, snapshot: Snapshot) -> Snapshot:
        if number == 3:
            drone.mock.lose_link()
        return snapshot

    drone = WatchedDrone(sim_clock, change_snapshot=lose_the_link_on_the_third_tick)
    use_drone(monkeypatch, bench_module, drone)

    exit_code = main([], clock=sim_clock)

    assert exit_code == 1
    log_text = the_log_file_text(tmp_path / "logs")
    assert "Closing without landing: the link is lost. The drone wasn't flying." in log_text
    assert "Tick loop summary: ticks: 4" in log_text  # the fourth tick's first call raised


@pytest.mark.parametrize(("arguments", "expected"), [([], False), (["--take-off-log"], True)])
def test_the_take_off_log_option_reaches_make_drone_and_the_description(
    arguments: list[str], expected: bool, monkeypatch: pytest.MonkeyPatch, sim_clock: SimClock
) -> None:
    """With it, the Crazyflie adapter runs the take-off block at connect: the Bench measures its load (ADR-0063)."""
    make_drone = use_drone(monkeypatch, bench_module, WatchedDrone(sim_clock))
    descriptions: list[str] = []

    def record_the_description(program_name: str, description: str, *_rest: object) -> int:
        descriptions.append(description)
        return 0

    monkeypatch.setattr(bench_module, "run_program", record_the_description)

    assert main(arguments, clock=sim_clock) == 0
    assert make_drone.call_args.kwargs["is_take_off_log_enabled"] is expected
    assert descriptions[0].endswith(", with the take-off block (the mock adapter has none)") == expected


@pytest.mark.skipif(
    sys.platform == "win32", reason="sending the interrupt signal to another process works differently on Windows"
)
def test_the_bench_program_runs_as_a_program_and_stops_on_the_interrupt_signal(tmp_path: Path) -> None:
    program = subprocess.Popen(
        [sys.executable, "-m", "crazyflie_behavior.programs.bench"],
        cwd=tmp_path,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        wait_for_log_line(tmp_path / "logs", "Tick loop starting", timeout=20.0)
        program.send_signal(signal.SIGINT)
        exit_code = program.wait(timeout=20.0)
    finally:
        if program.poll() is None:
            program.kill()

    assert exit_code == 0
    log_text = the_log_file_text(tmp_path / "logs")
    assert "Tick 0: lateness" in log_text  # debug lines reach the file when run as a program
    assert "The interrupt signal made the stop request" in log_text
    assert "Tick loop summary" in log_text
