"""The rescue landing program (ADR-0038), on the mock adapter.

Every test except the one that runs it as a program uses the sim clock (ADR-0076).
"""

import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest
from tests.default_tuning import RESCUE_LANDING_TUNING
from tests.loop.flight_test_helpers import WatchedDrone, get_steps
from tests.programs.program_test_helpers import send_the_interrupt_signal, use_drone

from crazyflie_behavior.drone.connection_helpers import LinkClosure
from crazyflie_behavior.drone_commands import HighLevelMove, LevelSetpoint, StopMotors
from crazyflie_behavior.flight_state import FlightState
from crazyflie_behavior.programs import rescue_landing as rescue_landing_program
from crazyflie_behavior.programs.rescue_landing import main
from crazyflie_behavior.snapshot import Snapshot
from crazyflie_behavior.timing.clock import SimClock


def the_log_file_text(log_directory: Path) -> str:
    log_files = list(log_directory.glob("*.log"))
    assert len(log_files) == 1
    return log_files[0].read_text(encoding="utf-8")


def test_the_rescue_landing_program_lands_the_hovering_mock_drone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sim_clock: SimClock
) -> None:
    monkeypatch.chdir(tmp_path)

    exit_code = main([], clock=sim_clock)

    assert exit_code == 0
    log_text = the_log_file_text(tmp_path / "logs")
    assert "Rescue landing program, the mock adapter" in log_text
    assert "Sending ApproachFloorRequest(command=HighLevelMove(" in log_text
    assert "Rescue landing: the drone reports it's no longer flying. Done." in log_text
    assert "Sending Arm()" not in log_text  # it never arms or takes off
    assert "Sending TakeOffRequest" not in log_text


def test_the_rescue_landing_program_takes_over_the_flight_and_lands_before_disconnecting(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sim_clock: SimClock
) -> None:
    monkeypatch.chdir(tmp_path)
    drone = WatchedDrone(sim_clock, take_over_flight=True)
    make_drone = use_drone(monkeypatch, rescue_landing_program, drone)

    assert main([], clock=sim_clock) == 0

    assert make_drone.call_args.kwargs == {"take_over_flight": True}
    assert get_steps(drone.commands) == [HighLevelMove, LevelSetpoint, StopMotors]
    assert drone.stops_in_the_air == []
    assert drone.mock.link_closure is LinkClosure.WAIT_FOR_NOT_FLYING  # no last-resort landing (ADR-0083)


def test_the_rescue_landing_program_runs_as_a_program(tmp_path: Path) -> None:
    finished = subprocess.run(
        [sys.executable, "-m", "crazyflie_behavior.programs.rescue_landing"],
        cwd=tmp_path,
        capture_output=True,
        timeout=60.0,
        check=False,
    )

    assert finished.returncode == 0
    assert "Done." in the_log_file_text(tmp_path / "logs")


def test_a_rescue_that_fails_exits_with_1_though_the_run_ends_without_an_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sim_clock: SimClock
) -> None:
    """The drone reports flying past the rescue's time limit, then not, so only the rescue's failed status gives the 1
    (ADR-0122)."""
    monkeypatch.chdir(tmp_path)
    reports_flying_until = sim_clock.now() + RESCUE_LANDING_TUNING.landing_time_limit + 1.0

    def report_flying(_number: int, snapshot: Snapshot) -> Snapshot:
        status = snapshot.drone_status
        assert status is not None
        is_flying = snapshot.time < reports_flying_until
        return replace(snapshot, drone_status=replace(status, value=replace(status.value, is_flying=is_flying)))

    drone = WatchedDrone(sim_clock, take_over_flight=True, change_snapshot=report_flying)
    use_drone(monkeypatch, rescue_landing_program, drone)

    exit_code = main([], clock=sim_clock)

    assert exit_code == 1
    log_text = the_log_file_text(tmp_path / "logs")
    assert "Rescue landing failed: the drone still reports flying" in log_text
    assert "stopped with an error" not in log_text


def test_a_rescue_a_stop_request_cuts_short_exits_with_1(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sim_clock: SimClock
) -> None:
    """The flight end lands the drone, but the rescue didn't finish on its own (ADR-0122)."""
    monkeypatch.chdir(tmp_path)

    def interrupt_the_landing(number: int, snapshot: Snapshot) -> Snapshot:
        if number == 3:
            send_the_interrupt_signal()
        return snapshot

    drone = WatchedDrone(sim_clock, take_over_flight=True, change_snapshot=interrupt_the_landing)
    use_drone(monkeypatch, rescue_landing_program, drone)

    exit_code = main([], clock=sim_clock)

    assert exit_code == 1
    assert "The behavior was interrupted in _Landing(" in the_log_file_text(tmp_path / "logs")
    assert drone.mock.link_closure is LinkClosure.WAIT_FOR_NOT_FLYING


@pytest.mark.parametrize(
    ("error", "exit_code"),
    [(ConnectionError("made-up: no Crazyflie found"), 1), (KeyboardInterrupt(), 130)],
    ids=["no connection", "the interrupt signal"],
)
def test_a_rescue_that_never_connects_ends_with_its_exit_code_not_with_another_error(
    error: BaseException, exit_code: int, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sim_clock: SimClock
) -> None:
    monkeypatch.chdir(tmp_path)

    def fail() -> FlightState:
        raise error

    drone = WatchedDrone(sim_clock).make_interface()
    use_drone(monkeypatch, rescue_landing_program, replace(drone, connect=fail))

    assert main([], clock=sim_clock) == exit_code
