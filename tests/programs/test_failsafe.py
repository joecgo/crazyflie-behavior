"""The failsafe program (ADR-0041, ADR-0049), on the mock adapter and the sim clock (ADR-0076)."""

import math
import xml.etree.ElementTree as ElementTree
from dataclasses import replace
from pathlib import Path

import pytest
from tests.default_tuning import FAILSAFE_TEST_TUNING
from tests.loop.flight_test_helpers import WatchedDrone, get_steps
from tests.programs.program_test_helpers import once_at, send_the_interrupt_signal, use_drone

from crazyflie_behavior.drone.connection_helpers import LinkClosure
from crazyflie_behavior.drone.fake_drone import FLOOR_HEIGHT
from crazyflie_behavior.drone_commands import Arm, LevelSetpoint, StartTakeOff, StopMotors
from crazyflie_behavior.flight_state import FlightState
from crazyflie_behavior.programs import failsafe as failsafe_module
from crazyflie_behavior.programs.failsafe import main
from crazyflie_behavior.snapshot import RangeDirection, RangeReading, Snapshot
from crazyflie_behavior.timing.clock import SimClock

RUN_CONFIGS = Path(__file__).resolve().parents[2] / ".run"
"""PyCharm's shared run configurations."""


@pytest.fixture
def drone(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sim_clock: SimClock) -> WatchedDrone:
    """The mock drone the program flies, in an empty folder for its log and recording."""
    monkeypatch.chdir(tmp_path)
    drone = WatchedDrone(sim_clock)
    use_drone(monkeypatch, failsafe_module, drone)
    return drone


def the_log_file_text(log_directory: Path) -> str:
    log_files = list(log_directory.glob("*.log"))
    assert len(log_files) == 1
    return log_files[0].read_text(encoding="utf-8")


def assert_landed(drone: WatchedDrone) -> None:
    """The drone is on the floor with its motors off, landed inside the tick loop (ADR-0083)."""
    assert not drone.mock.fake_drone.is_flying
    assert drone.mock.fake_drone.position.z == FLOOR_HEIGHT
    assert drone.stops_in_the_air == []
    assert drone.mock.link_closure is LinkClosure.WAIT_FOR_NOT_FLYING


@pytest.mark.parametrize(("fault_at", "test_name"), [("climb", "Failsafe low"), ("hover", "Failsafe high")])
def test_the_failsafe_lands_the_drone_after_the_forged_low_battery(
    fault_at: str, test_name: str, drone: WatchedDrone, tmp_path: Path, sim_clock: SimClock
) -> None:
    exit_code = main(["--fault-at", fault_at], clock=sim_clock)

    assert exit_code == 0
    log_text = the_log_file_text(tmp_path / "logs")
    assert f"Failsafe program, the mock adapter, {test_name} (0.5 m)" in log_text
    assert "Sending TakeOffRequest(height=0.5, " in log_text
    assert log_text.count("FAULT INJECTED: battery voltage forged") == 1
    assert log_text.count("Safety pre-check failed") == 1
    assert "Safety pre-check failed: battery at 3.00 V (land below 3.20 V). Landing." in log_text
    assert "Failsafe test failed" not in log_text
    assert f"{test_name} passed" in log_text
    assert "didn't pass" not in log_text
    assert_landed(drone)


def test_failsafe_lows_fault_ends_the_flight_inside_the_initial_climb(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sim_clock: SimClock
) -> None:
    """Any later and Failsafe low would test a landing from the steady climb, much as Failsafe high does from a hover.
    The mock reports its battery on every tick. Here it's once a second, as the real drone does."""

    def with_a_battery_report_each_second(_tick_number: int, snapshot: Snapshot) -> Snapshot:
        assert snapshot.battery_voltage is not None
        report = replace(snapshot.battery_voltage, arrival_time=math.floor(snapshot.time))
        return replace(snapshot, battery_voltage=report)

    monkeypatch.chdir(tmp_path)
    drone = WatchedDrone(sim_clock, change_snapshot=with_a_battery_report_each_second)
    use_drone(monkeypatch, failsafe_module, drone)

    main(["--fault-at", "climb"], clock=sim_clock)

    assert "Initial climb done" not in the_log_file_text(tmp_path / "logs")
    steps = get_steps(drone.commands)
    assert steps == [Arm, StartTakeOff, LevelSetpoint, LevelSetpoint, StopMotors]  # up, then down


@pytest.mark.parametrize("after_the_time_limit", [0.1, 0.3, 0.6])
def test_a_fault_that_fires_after_the_hover_time_limit_still_fails_the_test(
    after_the_time_limit: float, drone: WatchedDrone, tmp_path: Path, sim_clock: SimClock
) -> None:
    """The test already failed at its time limit, so the failsafe firing during the landing after it is no pass."""
    fault_after = FAILSAFE_TEST_TUNING.hover_time_limit + after_the_time_limit

    exit_code = main(
        ["--fault-at", "hover", "--set", f"forged_low_battery.hover_duration_before_fault={fault_after}"],
        clock=sim_clock,
    )

    assert exit_code == 1
    log_text = the_log_file_text(tmp_path / "logs")
    assert "Failsafe test failed: the failsafe didn't land the drone" in log_text
    assert_landed(drone)


def test_failsafe_low_whose_down_range_fails_in_the_climb_lands_normally_and_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sim_clock: SimClock
) -> None:
    """A climb trigger that never fires must fail the test (ADR-0049): the initial climb's time limit lands the
    drone."""
    monkeypatch.chdir(tmp_path)

    def lose_the_down_range(_number: int, snapshot: Snapshot) -> Snapshot:
        if drone.mock.fake_drone.is_flying:
            drone.mock.set_range_reading(RangeDirection.DOWN, RangeReading.out_of_range())
        return snapshot

    drone = WatchedDrone(sim_clock, change_snapshot=lose_the_down_range)
    use_drone(monkeypatch, failsafe_module, drone)

    exit_code = main(["--fault-at", "climb"], clock=sim_clock)

    assert exit_code == 1
    log_text = the_log_file_text(tmp_path / "logs")
    assert "FAULT INJECTED" not in log_text
    assert "Failsafe test failed: climb time limit up" in log_text
    assert "Failsafe low didn't pass: the failsafe didn't end the test" in log_text
    assert_landed(drone)


def test_a_stop_request_before_the_fault_never_passes_the_test_though_the_fault_fires_while_landing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sim_clock: SimClock
) -> None:
    """A stop request sets the flight end, never a failed pre-check, so it can't count as the pass (ADR-0083)."""
    monkeypatch.chdir(tmp_path)
    at_the_height = once_at(FAILSAFE_TEST_TUNING.take_off_height, send_the_interrupt_signal)
    drone = WatchedDrone(sim_clock, change_snapshot=at_the_height)
    use_drone(monkeypatch, failsafe_module, drone)

    # The fault fires during the landing.
    exit_code = main(
        ["--fault-at", "hover", "--set", "forged_low_battery.hover_duration_before_fault=0.5"], clock=sim_clock
    )

    assert exit_code == 1
    log_text = the_log_file_text(tmp_path / "logs")
    assert "The flight is over: a stop request. Landing." in log_text
    assert log_text.index("a stop request. Landing.") < log_text.index("FAULT INJECTED: battery voltage forged")
    assert "Safety pre-check failed" not in log_text
    assert "Failsafe high didn't pass: the failsafe didn't end the test" in log_text
    assert_landed(drone)


def test_a_real_fault_before_the_forged_one_does_not_pass_the_test(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sim_clock: SimClock
) -> None:
    """The failsafe interrupts the test, but not for the injected fault, so it proves nothing about that one."""
    monkeypatch.chdir(tmp_path)

    def drain_the_battery() -> None:
        drone.mock.set_battery_voltage(3.1)  # really low, and not the forged value

    drone = WatchedDrone(sim_clock, change_snapshot=once_at(0.3, drain_the_battery))
    use_drone(monkeypatch, failsafe_module, drone)

    exit_code = main(["--fault-at", "hover"], clock=sim_clock)

    assert exit_code == 1
    log_text = the_log_file_text(tmp_path / "logs")
    assert "Safety pre-check failed: battery at 3.10 V" in log_text
    assert "Failsafe high didn't pass: the safety pre-check failed before the battery voltage was forged" in log_text
    assert "FAULT INJECTED" not in log_text


@pytest.mark.parametrize(
    ("crash_after_ticks", "failures"),
    [
        (0, "the drone reports a crash"),
        (1, "battery at 3.00 V (land below 3.20 V); the drone reports a crash"),
    ],
    ids=["a crash instead", "a crash too"],
)
def test_a_pre_check_that_fails_on_more_or_other_than_the_forged_battery_fails_the_test(
    crash_after_ticks: int, failures: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sim_clock: SimClock
) -> None:
    """The fault went in, but the failsafe would have fired without it (ADR-0131). The pre-check fails on the forged
    battery's second report, a tick after the first."""
    monkeypatch.chdir(tmp_path)
    lowest_hover = FAILSAFE_TEST_TUNING.take_off_height - FAILSAFE_TEST_TUNING.height_tolerance
    hovering_ticks = 0

    def crash(_number: int, snapshot: Snapshot) -> Snapshot:
        nonlocal hovering_ticks
        status, position = snapshot.drone_status, snapshot.position_estimate
        assert status is not None
        assert position is not None
        if position.value.z < lowest_hover:
            return snapshot
        hovering_ticks += 1
        is_crashed = hovering_ticks > crash_after_ticks
        return replace(snapshot, drone_status=replace(status, value=replace(status.value, is_crashed=is_crashed)))

    use_drone(monkeypatch, failsafe_module, WatchedDrone(sim_clock, change_snapshot=crash))

    exit_code = main(
        ["--fault-at", "hover", "--set", "forged_low_battery.hover_duration_before_fault=0"], clock=sim_clock
    )

    assert exit_code == 1
    log_text = the_log_file_text(tmp_path / "logs")
    assert "FAULT INJECTED: battery voltage forged" in log_text
    assert f"Safety pre-check failed: {failures}. Landing." in log_text
    assert (
        "Failsafe high didn't pass: the safety pre-check failed on something besides the forged low battery" in log_text
    )


def test_a_battery_below_the_take_off_voltage_is_refused_on_the_floor_and_fails_the_test(
    drone: WatchedDrone, tmp_path: Path, sim_clock: SimClock
) -> None:
    """Above the pre-check's limit, so only the take-off judgment stops it (ADR-0051)."""
    drone.mock.set_battery_voltage(3.5)

    exit_code = main(["--fault-at", "climb"], clock=sim_clock)

    assert exit_code == 1
    log_text = the_log_file_text(tmp_path / "logs")
    assert "TakeOffRequest(height=0.5, " in log_text
    assert " was refused: battery at 3.50 V (take off from 3.62 V)" in log_text
    assert drone.commands == [Arm()]
    assert "FAULT INJECTED" not in log_text


@pytest.mark.parametrize("fault_at", ["0.1", "0.5", "low", "CLIMB", ""])
def test_only_the_two_fault_timings_are_accepted(fault_at: str, capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as stopped:
        main(["--fault-at", fault_at])

    assert stopped.value.code == 2  # argparse's exit code for a usage error
    assert "--fault-at" in capsys.readouterr().err


def test_the_fault_timing_is_required(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as stopped:
        main([])

    assert stopped.value.code == 2
    assert "--fault-at" in capsys.readouterr().err


@pytest.mark.parametrize(("arguments", "expected"), [([], False), (["--take-off-log"], True)])
def test_the_take_off_log_option_reaches_make_drone_and_the_description(
    arguments: list[str], expected: bool, monkeypatch: pytest.MonkeyPatch, sim_clock: SimClock
) -> None:
    make_drone = use_drone(monkeypatch, failsafe_module, WatchedDrone(sim_clock))
    descriptions: list[str] = []

    def record_the_description(program_name: str, description: str, *_rest: object) -> int:
        descriptions.append(description)
        return 0

    monkeypatch.setattr(failsafe_module, "run_program", record_the_description)

    main(["--fault-at", "hover", *arguments], clock=sim_clock)

    assert make_drone.call_args.kwargs["is_take_off_log_enabled"] is expected
    assert descriptions[0].endswith(", with the take-off block (the mock adapter has none)") == expected


def test_the_old_height_option_is_refused() -> None:
    """An old command line fails at once instead of flying a test it no longer names (ADR-0049)."""
    with pytest.raises(SystemExit) as stopped:
        main(["--height-meters", "0.1"])

    assert stopped.value.code == 2


def run_config_arguments(run_config: Path) -> list[str]:
    """The arguments a PyCharm run configuration passes."""
    parameters = ElementTree.parse(run_config).find(".//option[@name='PARAMETERS']")
    assert parameters is not None
    return parameters.get("value", "").split()


def test_each_failsafe_run_config_passes_its_tests_fault_timing() -> None:
    """The run configs can't import the timings, so this keeps them right: a mismatch fails here, not at launch."""
    expected_arguments = {
        "failsafe_low.run.xml": ["--fault-at", "climb"],
        "failsafe_low_crazyflie.run.xml": ["--crazyflie", "--fault-at", "climb"],
        "failsafe_high.run.xml": ["--fault-at", "hover"],
        "failsafe_high_crazyflie.run.xml": ["--crazyflie", "--fault-at", "hover"],
    }
    run_configs = sorted(path.name for path in RUN_CONFIGS.glob("failsafe_*.run.xml"))

    assert run_configs == sorted(expected_arguments)
    for name, arguments in expected_arguments.items():
        assert run_config_arguments(RUN_CONFIGS / name) == arguments, name


def test_an_error_in_disconnect_makes_the_exit_code_1_even_though_the_failsafe_fired(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sim_clock: SimClock
) -> None:
    """Exit code 0 includes `disconnect()` returning (ADR-0041): the failsafe firing is not enough."""
    monkeypatch.chdir(tmp_path)
    drone = WatchedDrone(sim_clock).make_interface()

    def disconnect_and_fail(flight_state: FlightState | None) -> None:
        drone.disconnect(flight_state)
        raise RuntimeError("made-up disconnect failure")

    use_drone(monkeypatch, failsafe_module, replace(drone, disconnect=disconnect_and_fail))

    exit_code = main(["--fault-at", "hover"], clock=sim_clock)

    assert exit_code == 1
    log_text = the_log_file_text(tmp_path / "logs")
    assert "FAULT INJECTED: battery voltage forged" in log_text  # the failsafe did fire
    assert "made-up disconnect failure" in log_text
