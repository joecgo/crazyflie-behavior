"""The Crazyflie adapter's commands, against the shared fake cflib (`tests/fake_cflib.py`).

Each test checks what the adapter would send to a real drone.
"""

# pyright: reportPrivateUsage=false

import logging
import math
from collections.abc import Callable
from dataclasses import replace
from unittest.mock import call

import pytest
from tests.default_tuning import TAKE_OFF_AND_LANDING_TUNING, crazyflie_adapter_with_defaults
from tests.drone.crazyflie.adapter_test_helpers import send_down_range, send_state, update_from_a_new_snapshot
from tests.fake_cflib import FakeCflib, StreamingSimClock

from crazyflie_behavior.drone.crazyflie import adapter as adapter_module
from crazyflie_behavior.drone.crazyflie.adapter import CrazyflieAdapter
from crazyflie_behavior.drone.crazyflie.commands import MOVE_YAW_RAD
from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.snapshot import DroneStatus


@pytest.fixture
def clock(fake_cflib: FakeCflib) -> StreamingSimClock:
    return StreamingSimClock(fake_cflib, start=10.0)


@pytest.fixture
def adapter(clock: StreamingSimClock, fake_cflib: FakeCflib) -> CrazyflieAdapter:
    """A connected adapter after its first tick's update, on the floor. The calls a test checks start here."""
    adapter = crazyflie_adapter_with_defaults(clock)
    adapter.connect()
    update_from_a_new_snapshot(adapter)
    fake_cflib.mark_calls()
    return adapter


ON_THE_FLOOR = DroneStatus(
    is_armed=True, is_flying=False, is_crashed=False, is_tumbled=False, can_arm=False, is_locked=False
)
FLYING = DroneStatus(is_armed=True, is_flying=True, is_crashed=False, is_tumbled=False, can_arm=False, is_locked=False)
TICK = 0.05
WORK_TIME = 0.02
"""Seconds of a tick's work time before its commands: an age taken from the clock then would be this much older."""


def fly_above_the_bad_flow_zone(adapter: CrazyflieAdapter, clock: StreamingSimClock, fake_cflib: FakeCflib) -> None:
    """Take off to 1.0 m and tick the initial climb with good flow until it hands over (ADR-0048).

    Then mark the calls it made.
    """
    adapter.take_off(1.0)
    height = 0.0
    while adapter._take_off_and_landing.is_in_initial_climb:
        if height > 1.0:
            pytest.fail("the initial climb never handed over")
        clock.advance(TICK)
        height += TAKE_OFF_AND_LANDING_TUNING.initial_climb_speed * TICK
        send_state(
            fake_cflib,
            status=FLYING,
            position=Vector3(0.5, -0.25, height),
            velocity=Vector3(0.0, 0.0, TAKE_OFF_AND_LANDING_TUNING.initial_climb_speed),
        )
        send_down_range(fake_cflib, height)  # with the fake's velocity uncertainty, 0.01
        adapter.update_take_off_and_landing(adapter.take_snapshot(TICK))
    fake_cflib.mark_calls()


@pytest.mark.parametrize("height", [0.0, 0.1, TAKE_OFF_AND_LANDING_TUNING.final_descent_height])
def test_take_off_to_the_final_descent_height_or_below_is_a_bug_and_sends_nothing(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib, height: float
) -> None:
    with pytest.raises(ValueError, match="final descent height"):
        adapter.take_off(height)

    assert fake_cflib.call_names_since_mark() == []


def test_take_off_to_just_above_the_final_descent_height_starts_the_initial_climb(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib
) -> None:
    adapter.take_off(TAKE_OFF_AND_LANDING_TUNING.final_descent_height + 0.01)

    assert fake_cflib.call_names_since_mark() == ["cf.send_packet"]


def test_move_to_never_asks_for_a_move_shorter_than_the_minimum(
    adapter: CrazyflieAdapter, clock: StreamingSimClock, fake_cflib: FakeCflib
) -> None:
    fly_above_the_bad_flow_zone(adapter, clock, fake_cflib)

    adapter.move_to(Vector3(1.0, 0.0, 0.5), duration=0.1)

    assert fake_cflib.calls_since_mark("cf.high_level_commander.go_to") == [
        call(1.0, 0.0, 0.5, MOVE_YAW_RAD, TAKE_OFF_AND_LANDING_TUNING.min_move_duration)
    ]


def test_move_to_rejects_a_non_positive_duration(adapter: CrazyflieAdapter) -> None:
    with pytest.raises(ValueError, match="duration"):
        adapter.move_to(Vector3(1.0, 0.0, 0.5), duration=0.0)


def test_hover_is_a_relative_zero_go_to(
    adapter: CrazyflieAdapter, clock: StreamingSimClock, fake_cflib: FakeCflib
) -> None:
    """Our position estimate arrives late: the firmware holds at its own setpoint, or its own estimate (ADR-0103)."""
    fly_above_the_bad_flow_zone(adapter, clock, fake_cflib)

    adapter.hover()

    assert fake_cflib.calls_since_mark("cf.high_level_commander.go_to") == [
        call(
            0.0,
            0.0,
            0.0,
            MOVE_YAW_RAD,
            TAKE_OFF_AND_LANDING_TUNING.hover_settle_duration,
            relative=True,
            linear=False,
        )
    ]


def hover(adapter: CrazyflieAdapter) -> None:
    adapter.hover()


def move(adapter: CrazyflieAdapter) -> None:
    adapter.move_to(Vector3(1.0, 0.0, 0.5), duration=2.0)


@pytest.mark.parametrize("command", [hover, move])
def test_a_hover_or_a_move_on_the_floor_does_nothing(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib, command: Callable[[CrazyflieAdapter], None]
) -> None:
    # A go_to on the floor would spin up an armed drone's motors (ADR-0039).
    command(adapter)

    assert fake_cflib.call_names_since_mark() == []


@pytest.mark.parametrize("command", [hover, move])
def test_a_hover_or_a_move_after_an_emergency_stop_does_nothing_though_the_status_still_says_flying(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib, command: Callable[[CrazyflieAdapter], None]
) -> None:
    adapter.take_off(1.0)
    adapter.emergency_stop()
    fake_cflib.mark_calls()
    send_state(fake_cflib, status=FLYING)  # the supervisor says flying for 2 s after the stop
    update_from_a_new_snapshot(adapter)

    command(adapter)

    assert fake_cflib.call_names_since_mark() == []


def test_hover_after_a_take_off_that_never_flew_does_nothing(
    adapter: CrazyflieAdapter, clock: StreamingSimClock, fake_cflib: FakeCflib
) -> None:
    adapter.take_off(1.0)
    clock.advance(
        TAKE_OFF_AND_LANDING_TUNING.take_off_status_grace + 0.2
    )  # inside the initial climb's time limit, so the update doesn't land
    send_state(fake_cflib, status=ON_THE_FLOOR)  # fresh, and says on the floor
    update_from_a_new_snapshot(adapter)
    fake_cflib.mark_calls()

    adapter.hover()

    assert fake_cflib.call_names_since_mark() == []


def test_hover_right_after_the_initial_climb_still_flies_before_the_status_shows_flying(
    adapter: CrazyflieAdapter, clock: StreamingSimClock, fake_cflib: FakeCflib
) -> None:
    fly_above_the_bad_flow_zone(adapter, clock, fake_cflib)
    # A climb quicker than the status: still in the take-off grace.
    take_off_and_landing = adapter._take_off_and_landing
    just_took_off = replace(take_off_and_landing.flight_state, flight_started_at=clock.now())
    take_off_and_landing._state = replace(take_off_and_landing._state, flight_state=just_took_off)
    send_state(fake_cflib, status=ON_THE_FLOOR)
    update_from_a_new_snapshot(adapter)

    adapter.hover()

    assert len(fake_cflib.calls_since_mark("cf.high_level_commander.go_to")) == 1


@pytest.mark.parametrize(("command", "message"), [(hover, "Hover ignored"), (move, "Move-to ignored")])
def test_a_hover_or_a_move_on_the_floor_is_logged_once_per_streak_at_info_level(
    adapter: CrazyflieAdapter,
    caplog: pytest.LogCaptureFixture,
    command: Callable[[CrazyflieAdapter], None],
    message: str,
) -> None:
    with caplog.at_level(logging.INFO, logger=adapter_module.__package__):
        command(adapter)
        command(adapter)
        command(adapter)
        adapter.take_off(1.0)  # flying: the streak is over
        adapter.emergency_stop()
        command(adapter)  # a new streak

    ignored = [record for record in caplog.records if message in record.getMessage()]
    assert len(ignored) == 2
    assert {record.levelno for record in ignored} == {logging.INFO}


def test_a_hover_that_goes_through_ends_the_streak_of_ignored_ones(
    adapter: CrazyflieAdapter, clock: StreamingSimClock, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture
) -> None:
    # After the rescue landing takes over a flight, no take-off is ever sent, so a hover that goes
    # through is the only thing that can end a streak of ignored ones (ADR-0038, ADR-0039).
    fly_above_the_bad_flow_zone(adapter, clock, fake_cflib)
    clock.advance(TAKE_OFF_AND_LANDING_TUNING.take_off_status_grace + 0.5)
    with caplog.at_level(logging.INFO, logger=adapter_module.__package__):
        send_state(fake_cflib, status=ON_THE_FLOOR)
        update_from_a_new_snapshot(adapter)
        adapter.hover()  # ignored: the first streak
        send_state(fake_cflib, status=FLYING)
        update_from_a_new_snapshot(adapter)
        adapter.hover()  # goes through
        send_state(fake_cflib, status=ON_THE_FLOOR)
        update_from_a_new_snapshot(adapter)
        adapter.hover()  # ignored: a new streak

    assert len(fake_cflib.calls_since_mark("cf.high_level_commander.go_to")) == 1
    ignored = [record for record in caplog.records if "Hover ignored" in record.getMessage()]
    assert len(ignored) == 2


def test_set_velocity_sends_the_yaw_rate_in_degrees(adapter: CrazyflieAdapter, fake_cflib: FakeCflib) -> None:
    adapter.set_velocity(Vector3(0.2, 0.0, -0.1), yaw_rate_rad_per_s=math.pi)

    assert fake_cflib.calls_since_mark("cf.commander.send_velocity_world_setpoint") == [
        call(0.2, 0.0, -0.1, pytest.approx(180.0))
    ]


def test_after_steering_mode_a_hover_goes_out_before_the_stream_is_released(
    adapter: CrazyflieAdapter, clock: StreamingSimClock, fake_cflib: FakeCflib
) -> None:
    # Released first, the high-level planner, stopped by the stream, would command the motors off (ADR-0048).
    fly_above_the_bad_flow_zone(adapter, clock, fake_cflib)
    adapter.set_velocity(Vector3(0.2, 0.0, 0.0))

    adapter.hover()

    assert fake_cflib.call_names_since_mark()[-2:] == [
        "cf.high_level_commander.go_to",
        "cf.commander.send_notify_setpoint_stop",
    ]


def test_after_steering_mode_a_move_to_goes_out_before_the_stream_is_released(
    adapter: CrazyflieAdapter, clock: StreamingSimClock, fake_cflib: FakeCflib
) -> None:
    fly_above_the_bad_flow_zone(adapter, clock, fake_cflib)
    adapter.set_velocity(Vector3(0.2, 0.0, 0.0))

    adapter.move_to(Vector3(1.0, 0.0, 1.0), duration=2.0)

    assert fake_cflib.call_names_since_mark()[-2:] == [
        "cf.high_level_commander.go_to",
        "cf.commander.send_notify_setpoint_stop",
    ]


def test_without_a_stream_a_high_level_command_releases_nothing(
    adapter: CrazyflieAdapter, clock: StreamingSimClock, fake_cflib: FakeCflib
) -> None:
    fly_above_the_bad_flow_zone(adapter, clock, fake_cflib)

    adapter.hover()

    assert fake_cflib.call_names_since_mark() == ["cf.high_level_commander.go_to"]


def test_disarm_stops_the_motors_before_disarming(adapter: CrazyflieAdapter, fake_cflib: FakeCflib) -> None:
    adapter.disarm()

    calls = fake_cflib.call_names_since_mark()
    assert calls.index("cf.high_level_commander.stop") < calls.index("cf.supervisor.send_arming_request")
    assert fake_cflib.calls_since_mark("cf.supervisor.send_arming_request") == [call(False)]


def test_a_motor_stop_releases_the_setpoint_priority_after_both_stops(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib
) -> None:
    # Without the release, the firmware refuses the stopped planner's setpoints and locks (ADR-0058).
    adapter.take_off(1.0)  # the initial climb streams setpoints

    adapter.disarm()

    calls = fake_cflib.call_names_since_mark()
    release = calls.index("cf.commander.send_notify_setpoint_stop")
    assert calls.index("cf.commander.send_stop_setpoint") < release
    assert calls.index("cf.high_level_commander.stop") < release


def test_a_motor_stop_without_a_stream_still_releases_the_setpoint_priority(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib
) -> None:
    adapter.land()  # on the floor: just a motor stop

    calls = fake_cflib.call_names_since_mark()
    assert "cf.commander.send_stop_setpoint" not in calls
    assert calls.index("cf.high_level_commander.stop") < calls.index("cf.commander.send_notify_setpoint_stop")


def test_an_arm_request_logs_what_the_drone_reports(
    adapter: CrazyflieAdapter, clock: StreamingSimClock, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture
) -> None:
    send_state(fake_cflib, status=ON_THE_FLOOR)
    update_from_a_new_snapshot(adapter)
    clock.advance(WORK_TIME)  # the tick's work time: the status's age is still taken at the snapshot's time (ADR-0104)

    with caplog.at_level(logging.INFO, logger=adapter_module.__package__):
        adapter.arm()

    assert [(record.levelno, record.getMessage()) for record in caplog.records] == [
        (logging.INFO, "Arm requested. The drone status, 0.00 s old: armed yes, can arm no, locked no.")
    ]
    assert fake_cflib.calls_since_mark("cf.supervisor.send_arming_request") == [call(True)]


def test_an_arm_request_to_a_locked_drone_warns_and_is_still_sent(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture
) -> None:
    locked = DroneStatus(
        is_armed=False, is_flying=False, is_crashed=False, is_tumbled=False, can_arm=False, is_locked=True
    )
    send_state(fake_cflib, status=locked)
    update_from_a_new_snapshot(adapter)

    with caplog.at_level(logging.INFO, logger=adapter_module.__package__):
        adapter.arm()

    assert [record.levelno for record in caplog.records] == [logging.WARNING]
    assert "locked yes" in caplog.text
    assert fake_cflib.calls_since_mark("cf.supervisor.send_arming_request") == [call(True)]


def test_emergency_stop_cuts_the_motors_and_cancels_a_landing(
    adapter: CrazyflieAdapter, clock: StreamingSimClock, fake_cflib: FakeCflib
) -> None:
    adapter.take_off(1.0)
    adapter.land()

    adapter.emergency_stop()
    clock.advance(30.0)
    send_down_range(fake_cflib, 0.02)
    adapter.update_take_off_and_landing(adapter.take_snapshot(0.05))

    assert len(fake_cflib.calls_since_mark("cf.supervisor.send_emergency_stop")) == 1
    assert fake_cflib.calls_since_mark("cf.high_level_commander.stop") == []  # no landing left to finish


def test_commands_before_connect_say_so(clock: StreamingSimClock) -> None:
    adapter = crazyflie_adapter_with_defaults(clock)
    update_from_a_new_snapshot(adapter)  # so the command gets as far as the link

    with pytest.raises(RuntimeError, match="Not connected"):
        adapter.arm()


# --- Buzzer (ADR-0053) --------------------------------------------------------------


def parameter_writes(fake_cflib: FakeCflib) -> list[object]:
    """Each parameter write the adapter queued since the mark, in order, as `call(name, value)`."""
    return fake_cflib.calls_since_mark("cf.param.set_value")


def test_a_chirp_plays_the_firmwares_two_note_tune(adapter: CrazyflieAdapter, fake_cflib: FakeCflib) -> None:
    adapter.chirp()

    assert parameter_writes(fake_cflib) == [call("sound.effect", 4)]


def test_a_tone_sets_its_pitch_in_whole_hertz_before_starting_the_steady_tone(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib
) -> None:
    adapter.play_tone(391.995)

    assert parameter_writes(fake_cflib) == [call("sound.freq", 392), call("sound.effect", 12)]


def test_a_silence_switches_the_sound_off(adapter: CrazyflieAdapter, fake_cflib: FakeCflib) -> None:
    adapter.silence()

    assert parameter_writes(fake_cflib) == [call("sound.effect", 0)]


def test_a_tone_the_firmware_cant_hold_is_a_bug_and_writes_nothing(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib
) -> None:
    with pytest.raises(ValueError, match="can't play"):
        adapter.play_tone(70_000.0)

    assert parameter_writes(fake_cflib) == []


def buzzer_warnings(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING and "Buzzer" in r.getMessage()]


def test_buzzer_commands_on_a_closed_link_are_skipped_with_a_warning_once_per_streak(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture
) -> None:
    """cflib's parameter write raises once the link is lost, unlike a movement command (ADR-0053)."""
    fake_cflib.link.cf.link = None

    with caplog.at_level(logging.WARNING, logger=adapter_module.__package__):
        adapter.chirp()
        adapter.play_tone(523.25)
        adapter.silence()

    assert parameter_writes(fake_cflib) == []
    assert buzzer_warnings(caplog) == ["Buzzer command not sent: the link is closed. Warned once per streak."]


def test_a_buzzer_command_that_goes_through_ends_the_streak(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture
) -> None:
    radio_link = fake_cflib.link.cf.link
    with caplog.at_level(logging.WARNING, logger=adapter_module.__package__):
        fake_cflib.link.cf.link = None
        adapter.chirp()  # a streak starts: one warning
        fake_cflib.link.cf.link = radio_link
        adapter.chirp()  # written: the streak ends
        fake_cflib.link.cf.link = None
        adapter.chirp()  # a new streak: a new warning

    assert parameter_writes(fake_cflib) == [call("sound.effect", 4)]
    assert len(buzzer_warnings(caplog)) == 2
