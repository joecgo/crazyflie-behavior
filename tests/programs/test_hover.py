"""The hover program (ADR-0030), on the sim clock except the test that runs it as a program (ADR-0076)."""

import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest
from tests.default_tuning import HOVER_TEST_TUNING, SAFETY_TUNING
from tests.loop.flight_test_helpers import WHOLE_FLIGHT, WatchedDrone, get_steps
from tests.programs.program_test_helpers import once_at, send_the_interrupt_signal, use_drone

from crazyflie_behavior.behaviors.hover_test import compute_note_pitch
from crazyflie_behavior.drone.connection_helpers import LinkClosure
from crazyflie_behavior.drone_commands import Chirp, DroneCommand, Silence, Tone
from crazyflie_behavior.flight_state import FlightState
from crazyflie_behavior.programs import hover as hover_module
from crazyflie_behavior.programs.hover import main
from crazyflie_behavior.timing.clock import SimClock

HOVER_HEIGHT = HOVER_TEST_TUNING.take_off_height


def the_log_file_text(log_directory: Path) -> str:
    log_files = list(log_directory.glob("*.log"))
    assert len(log_files) == 1
    return log_files[0].read_text(encoding="utf-8")


def test_with_chirp_the_buzzer_commands_reach_the_drone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sim_clock: SimClock
) -> None:
    monkeypatch.chdir(tmp_path)
    drone = WatchedDrone(sim_clock)
    use_drone(monkeypatch, hover_module, drone)

    exit_code = main(["--set", "hover_test.hover_duration=0.1", "--chirp"], clock=sim_clock)

    assert exit_code == 0
    buzzer_commands = [command for command in drone.commands if isinstance(command, Chirp | Tone | Silence)]
    charge = [("G", 4), ("C", 5), ("E", 5), ("G", 5), ("E", 5), ("G", 5)]
    # A chirp on the floor and after landing (the hover is too short for more), then "Charge", then silence.
    notes = [Tone(compute_note_pitch(name, octave)) for name, octave in charge]
    assert buzzer_commands == [Chirp(), Chirp(), *notes, Silence()]
    assert drone.mock.playing_tone is None
    log_text = the_log_file_text(tmp_path / "logs")
    assert "Hover program, the mock adapter, hovering 0.1 s at 0.5 m, with chirps" in log_text
    assert "Hover test: done." in log_text


def test_the_hover_program_lands_before_disconnecting(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sim_clock: SimClock
) -> None:
    monkeypatch.chdir(tmp_path)
    drone = WatchedDrone(sim_clock)
    use_drone(monkeypatch, hover_module, drone)

    assert main(["--set", "hover_test.hover_duration=0.1"], clock=sim_clock) == 0

    assert get_steps(drone.commands) == WHOLE_FLIGHT
    assert drone.mock.link_closure is LinkClosure.WAIT_FOR_NOT_FLYING  # no last-resort landing


def test_a_stop_request_mid_hover_lands_inside_the_tick_loop_and_still_exits_with_1(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sim_clock: SimClock
) -> None:
    """ADR-0062's exit code for a hover cut short, with the landing before `disconnect()` (ADR-0083)."""
    monkeypatch.chdir(tmp_path)
    drone = WatchedDrone(sim_clock, change_snapshot=once_at(HOVER_HEIGHT, send_the_interrupt_signal))
    use_drone(monkeypatch, hover_module, drone)

    exit_code = main(["--set", "hover_test.hover_duration=5"], clock=sim_clock)

    assert exit_code == 1
    assert get_steps(drone.commands) == WHOLE_FLIGHT
    assert drone.mock.link_closure is LinkClosure.WAIT_FOR_NOT_FLYING
    log_text = the_log_file_text(tmp_path / "logs")
    assert "The flight is over: a stop request. Landing." in log_text
    assert "Hover test: hovered" not in log_text


def test_a_stop_request_during_charge_leaves_no_tone_playing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sim_clock: SimClock
) -> None:
    """ADR-0083's case, a tone left on at the end of a run: `disconnect()` silences the buzzer."""
    monkeypatch.chdir(tmp_path)
    tones: list[DroneCommand] = []

    def stop_at_the_first_tone(_number: int, command: DroneCommand) -> None:
        if isinstance(command, Tone):
            tones.append(command)
            send_the_interrupt_signal()

    drone = WatchedDrone(sim_clock, breaks_on=stop_at_the_first_tone)
    use_drone(monkeypatch, hover_module, drone)

    exit_code = main(["--set", "hover_test.hover_duration=0.1", "--chirp"], clock=sim_clock)

    assert exit_code == 1  # interrupted, though the hover test had landed (ADR-0122)
    assert tones == [Tone(compute_note_pitch("G", 4))]
    assert drone.mock.playing_tone is None


def test_a_link_lost_in_flight_ends_the_run_at_once_with_1_and_says_the_drone_is_possibly_still_flying(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sim_clock: SimClock
) -> None:
    monkeypatch.chdir(tmp_path)

    def lose_the_link() -> None:
        drone.mock.lose_link()

    drone = WatchedDrone(sim_clock, change_snapshot=once_at(HOVER_HEIGHT, lose_the_link))
    use_drone(monkeypatch, hover_module, drone)

    exit_code = main(["--set", "hover_test.hover_duration=5"], clock=sim_clock)

    assert exit_code == 1
    log_text = the_log_file_text(tmp_path / "logs")
    assert f"Tick loop summary: ticks: {len(drone.snapshots) + 1}," in log_text  # the next tick's first call raised
    assert "The radio link to the drone was lost" in log_text
    assert "Closing without landing: the link is lost and the drone is possibly still flying." in log_text
    assert "ApproachFloorRequest(" not in log_text
    assert drone.mock.link_closure is None


def test_a_hover_the_safety_layer_cut_short_exits_with_1(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sim_clock: SimClock
) -> None:
    """ADR-0062, with no line of its own in the log (ADR-0066)."""
    monkeypatch.chdir(tmp_path)

    def drain_the_battery() -> None:
        drone.mock.set_battery_voltage(SAFETY_TUNING.low_battery_voltage - 0.1)

    drone = WatchedDrone(sim_clock, change_snapshot=once_at(HOVER_HEIGHT, drain_the_battery))
    use_drone(monkeypatch, hover_module, drone)

    exit_code = main(["--set", "hover_test.hover_duration=5"], clock=sim_clock)

    assert exit_code == 1
    log_text = the_log_file_text(tmp_path / "logs")
    assert "Safety pre-check failed: battery at" in log_text
    assert "Hover test: hovered" not in log_text
    assert "Hover test failed" not in log_text


def test_the_interrupt_signal_while_connecting_still_exits_with_130(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sim_clock: SimClock
) -> None:
    """Though the hover test never ran, so it has failed (ADR-0062)."""
    monkeypatch.chdir(tmp_path)

    def interrupt() -> FlightState:
        raise KeyboardInterrupt

    drone = WatchedDrone(sim_clock).make_interface()
    use_drone(monkeypatch, hover_module, replace(drone, connect=interrupt))

    assert main(["--set", "hover_test.hover_duration=0"], clock=sim_clock) == 130


def test_an_error_after_a_full_hover_still_exits_with_1(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sim_clock: SimClock
) -> None:
    """Though the hover test passed (ADR-0062)."""
    monkeypatch.chdir(tmp_path)
    drone = WatchedDrone(sim_clock).make_interface()

    def disconnect_and_fail(flight_state: FlightState | None) -> None:
        drone.disconnect(flight_state)
        raise RuntimeError("made-up disconnect failure")

    use_drone(monkeypatch, hover_module, replace(drone, disconnect=disconnect_and_fail))

    exit_code = main(["--set", "hover_test.hover_duration=0"], clock=sim_clock)

    assert exit_code == 1
    log_text = the_log_file_text(tmp_path / "logs")
    assert "Hover test: landed. Done." in log_text
    assert "made-up disconnect failure" in log_text


@pytest.mark.parametrize(
    ("hover_duration", "message"),
    [("-1", "must be 0 s or more: -1"), ("nan", "must be finite: nan"), ("inf", "must be finite: inf")],
    ids=["negative", "nan", "endless"],
)
def test_a_hover_duration_that_is_negative_or_endless_is_refused(
    hover_duration: str, message: str, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as stopped:
        main(["--set", f"hover_test.hover_duration={hover_duration}"])

    assert stopped.value.code == 2  # argparse's exit code for a usage error
    assert f"--set: hover_test.hover_duration {message}" in capsys.readouterr().err


def test_the_hover_program_runs_as_a_program(tmp_path: Path) -> None:
    finished = subprocess.run(
        [sys.executable, "-m", "crazyflie_behavior.programs.hover", "--set", "hover_test.hover_duration=0"],
        cwd=tmp_path,
        capture_output=True,
        timeout=60.0,
        check=False,
    )

    assert finished.returncode == 0
    assert "Hover test: landed. Done." in the_log_file_text(tmp_path / "logs")


@pytest.mark.parametrize(("arguments", "expected"), [([], False), (["--take-off-log"], True)])
def test_the_take_off_log_option_reaches_make_drone_and_the_description(
    arguments: list[str], expected: bool, monkeypatch: pytest.MonkeyPatch, sim_clock: SimClock
) -> None:
    make_drone = use_drone(monkeypatch, hover_module, WatchedDrone(sim_clock))
    descriptions: list[str] = []

    def record_the_description(program_name: str, description: str, *_rest: object) -> int:
        descriptions.append(description)
        return 1

    monkeypatch.setattr(hover_module, "run_program", record_the_description)

    main(arguments, clock=sim_clock)

    assert make_drone.call_args.kwargs["is_take_off_log_enabled"] is expected
    assert descriptions[0].endswith(", with the take-off block (the mock adapter has none)") == expected


def test_a_set_take_off_height_reaches_the_hover_test_and_the_log(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sim_clock: SimClock
) -> None:
    monkeypatch.chdir(tmp_path)

    exit_code = main(
        ["--set", "hover_test.hover_duration=0", "--set", "hover_test.take_off_height=0.75"], clock=sim_clock
    )

    assert exit_code == 0
    log_text = the_log_file_text(tmp_path / "logs")
    assert "hovering 0 s at 0.75 m" in log_text
    assert "Sending TakeOffRequest(height=0.75, " in log_text
    assert "Hover test: landed. Done." in log_text  # it reached that height


@pytest.mark.parametrize(
    ("take_off_height", "message"),
    [("0.3", "must be 0.4-1 m: 0.3"), ("1.1", "must be 0.4-1 m: 1.1"), ("nan", "must be finite: nan")],
    ids=["too low", "too high", "nan"],
)
def test_a_take_off_height_outside_the_range_is_refused_before_connecting(
    take_off_height: str,
    message: str,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    sim_clock: SimClock,
) -> None:
    make_drone = use_drone(monkeypatch, hover_module, WatchedDrone(sim_clock))

    with pytest.raises(SystemExit) as stopped:
        main(["--crazyflie", "--set", f"hover_test.take_off_height={take_off_height}"])

    assert stopped.value.code == 2
    assert f"--set: hover_test.take_off_height {message}" in capsys.readouterr().err
    make_drone.assert_not_called()


def test_the_hover_program_has_no_climb_speed_option(capsys: pytest.CaptureFixture[str]) -> None:
    # The initial climb is always 0.4 m/s (ADR-0077).
    with pytest.raises(SystemExit) as stopped:
        main(["--climb-speed", "0.3"])

    assert stopped.value.code == 2
    assert "unrecognized arguments: --climb-speed" in capsys.readouterr().err
