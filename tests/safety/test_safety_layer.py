"""The safety layer (ADR-0030): what it sends, the failsafe, the flight end and the tick's events."""

import logging
import math
from dataclasses import replace
from typing import Any
from unittest.mock import call, create_autospec

import pytest
from tests.default_tuning import MockAdapterWithDefaults
from tests.safety.safety_test_helpers import ARMED, FLYING, ON_THE_FLOOR, snapshot, tick_context
from tests.type_alias_helpers import classes_in

from crazyflie_behavior.drone.interface import DroneInterface
from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.safety.requests import (
    Approved,
    Arm,
    BrokenRule,
    Chirp,
    Clamped,
    CommandRequest,
    Hover,
    JudgedRequest,
    Land,
    MoveTo,
    Refused,
    ResetEstimate,
    SafetyRule,
    SetVelocity,
    Silence,
    TakeOff,
    Tone,
)
from crazyflie_behavior.safety.safety_layer import FlightEndReason, SafetyEvents, SafetyLayer
from crazyflie_behavior.snapshot import Snapshot
from crazyflie_behavior.timing.clock import SimClock

SAFETY_LOGGER = "crazyflie_behavior.safety.safety_layer"
TARGET = Vector3(1.0, 0.5, 0.75)
CLAMPED_MOVE = JudgedRequest(MoveTo(TARGET, duration=0.1), Clamped(MoveTo(TARGET, duration=2.5)))
"""A move asked for with a duration that's far too short."""


def approved(command_request: CommandRequest) -> JudgedRequest:
    return JudgedRequest(command_request, Approved())


def make_call_noting_drone() -> Any:
    """A drone that does nothing but note its calls, with their arguments, in `mock_calls`."""
    return create_autospec(DroneInterface, instance=True)


class CallNotingDrone(MockAdapterWithDefaults):
    """The mock adapter. Updated once, so it takes commands (ADR-0104)."""

    def __init__(self) -> None:
        super().__init__(SimClock())
        self.update_take_off_and_landing(self.take_snapshot(0.0))


def warnings_in(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]


# --- Sending -----------------------------------------------------------------------


def test_each_command_request_is_sent_as_its_own_command() -> None:
    """A new request type fails here until it has a case."""
    cases = [
        (approved(Arm()), call.arm()),
        (approved(TakeOff(0.75)), call.take_off(0.75)),
        (approved(Hover()), call.hover()),
        (approved(Land()), call.land()),
        (CLAMPED_MOVE, call.move_to(TARGET, 2.5)),
        (approved(Chirp()), call.chirp()),
        (approved(Tone(523.25)), call.play_tone(523.25)),
        (approved(Silence()), call.silence()),
        (approved(ResetEstimate()), call.reset_estimate()),
    ]
    never_approved = {SetVelocity}  # TODO: until steering mode has a speed envelope (backlog #211)
    assert {type(judged.request) for judged, _command in cases} == classes_in(CommandRequest) - never_approved

    for judged_request, command in cases:
        drone = make_call_noting_drone()
        SafetyLayer(drone).send((judged_request,))
        assert drone.mock_calls == [command]


def test_sending_a_refused_request_is_a_bug() -> None:
    """The decision loop never hands one over, and the safety layer trusts it. Nothing is sent, not even what was
    approved."""
    drone = make_call_noting_drone()
    refused = JudgedRequest(TakeOff(0.5), Refused((BrokenRule(SafetyRule.NOT_ARMED, "the drone isn't armed"),)))

    with pytest.raises(RuntimeError, match="was refused but reached the send: the drone isn't armed"):
        SafetyLayer(drone).send((approved(Chirp()), refused))

    assert drone.mock_calls == []


@pytest.mark.parametrize(
    ("command_request", "method"), [(Land(), "land"), (Chirp(), "chirp"), (ResetEstimate(), "reset_estimate")], ids=str
)
def test_a_commands_log_line_comes_before_its_call(
    command_request: CommandRequest, method: str, caplog: pytest.LogCaptureFixture
) -> None:
    """So after a call that hangs, the log's last line says which one. Here the call raises instead."""
    caplog.set_level(logging.INFO, logger=SAFETY_LOGGER)
    drone = make_call_noting_drone()
    getattr(drone, method).side_effect = TimeoutError

    with pytest.raises(TimeoutError):
        SafetyLayer(drone).send((approved(command_request),))

    assert caplog.messages == [f"Sending {command_request}"]


def test_a_moves_duration_that_isnt_finite_is_warned_about_once_per_streak(caplog: pytest.LogCaptureFixture) -> None:
    """It's a behavior's bug, and the move still goes ahead, so nothing in the flight shows it."""
    safety_layer = SafetyLayer(make_call_noting_drone())

    for duration in (math.nan, math.inf, None, 3.0, math.nan):  # a streak of two, two that are fine, a new streak
        safety_layer.send((JudgedRequest(MoveTo(TARGET, duration), Clamped(MoveTo(TARGET, 2.5))),))

    assert [message.split(":")[0] for message in warnings_in(caplog)] == ["A move's duration isn't finite (nan)"] * 2


# --- The failsafe ------------------------------------------------------------------


def test_a_failed_pre_check_lands_a_flying_drone_and_skips_behaviors(
    caplog: pytest.LogCaptureFixture,
) -> None:
    drone = CallNotingDrone()
    safety_layer = SafetyLayer(drone)

    behaviors_may_run = safety_layer.pre_check(tick_context(snapshot(FLYING, battery_voltage=3.1, status_age=1.0)))
    safety_layer.send(())

    assert not behaviors_may_run
    assert drone.command_log == ["land"]
    assert safety_layer.flight_end_reason is FlightEndReason.PRE_CHECK_FAILED
    assert warnings_in(caplog) == [
        "Safety pre-check failed: drone status is 1.00 s old (stale after 0.25 s); "
        "battery at 3.10 V (land below 3.20 V). Landing."
    ]


@pytest.mark.parametrize(
    ("bad_snapshot", "broken_rule"),
    [
        pytest.param(snapshot(ON_THE_FLOOR, position_age=1.0), SafetyRule.UNUSABLE_POSITION_ESTIMATE, id="floor"),
        pytest.param(snapshot(ARMED, position_age=1.0), SafetyRule.UNUSABLE_POSITION_ESTIMATE, id="armed"),
        pytest.param(snapshot(FLYING, position_age=1.0), SafetyRule.UNUSABLE_POSITION_ESTIMATE, id="flying"),
        pytest.param(replace(snapshot(FLYING), drone_status=None), SafetyRule.UNUSABLE_DRONE_STATUS, id="no status"),
    ],
)
def test_the_failsafe_always_lands_and_leaves_whether_the_drone_is_possibly_flying_to_the_adapter(
    bad_snapshot: Snapshot, broken_rule: SafetyRule, caplog: pytest.LogCaptureFixture
) -> None:
    """The status lags a take-off by about a second, so it can't gate the landing (ADR-0039)."""
    drone = CallNotingDrone()
    safety_layer = SafetyLayer(drone)

    safety_layer.pre_check(tick_context(bad_snapshot))
    safety_layer.send(())

    assert drone.command_log == ["land"]
    [failure] = safety_layer.pre_check_failures
    assert failure.rule is broken_rule
    assert warnings_in(caplog) == [f"Safety pre-check failed: {failure.message}. Landing."]


def test_after_the_failsafe_the_flight_never_resumes() -> None:
    drone = CallNotingDrone()
    safety_layer = SafetyLayer(drone)
    safety_layer.pre_check(tick_context(snapshot(FLYING, position_age=1.0)))
    safety_layer.send(())

    behaviors_may_run = safety_layer.pre_check(tick_context(snapshot(FLYING)))  # fresh again
    safety_layer.send(())

    assert not behaviors_may_run
    assert drone.command_log == ["land"]  # the failsafe's landing, sent once


# --- The flight end (ADR-0083) -------------------------------------------------------

TICK_STEP_FLIGHT_END_REASONS = [FlightEndReason.STOP_REQUEST, FlightEndReason.BEHAVIOR_DONE_IN_FLIGHT]
"""The flight end reasons the tick step sets."""


@pytest.mark.parametrize("flight_end_reason", TICK_STEP_FLIGHT_END_REASONS)
def test_a_flight_end_lands_once_and_skips_behaviors(
    flight_end_reason: FlightEndReason,
) -> None:
    drone = CallNotingDrone()
    safety_layer = SafetyLayer(drone)

    safety_layer.end_flight(flight_end_reason)
    behaviors_may_run = safety_layer.pre_check(tick_context(snapshot(FLYING)))
    safety_layer.send(())
    safety_layer.pre_check(tick_context(snapshot(FLYING)))
    safety_layer.send(())

    assert not behaviors_may_run
    assert drone.command_log == ["land"]
    assert safety_layer.flight_end_reason is flight_end_reason


def test_a_flight_ends_landing_takes_the_place_of_the_movement() -> None:
    """A behavior done in the air may ask for a move on the same tick (ADR-0083)."""
    drone = make_call_noting_drone()
    safety_layer = SafetyLayer(drone)

    safety_layer.end_flight(FlightEndReason.BEHAVIOR_DONE_IN_FLIGHT)
    safety_layer.send((CLAMPED_MOVE, approved(Chirp())))

    assert drone.mock_calls == [call.land(), call.chirp()]


def test_after_a_stop_request_the_pre_check_never_fails_so_it_cant_count_as_the_failsafe() -> None:
    # The failsafe program's pass needs a failed pre-check (ADR-0041).
    safety_layer = SafetyLayer(CallNotingDrone())

    safety_layer.end_flight(FlightEndReason.STOP_REQUEST)
    safety_layer.pre_check(tick_context(snapshot(FLYING, battery_voltage=3.1, previous_battery_voltage=3.1)))

    assert safety_layer.pre_check_failures == ()
    assert safety_layer.flight_end_reason is FlightEndReason.STOP_REQUEST


@pytest.mark.parametrize("flight_end_reason", TICK_STEP_FLIGHT_END_REASONS)
def test_the_first_flight_end_stays(flight_end_reason: FlightEndReason) -> None:
    drone = CallNotingDrone()
    safety_layer = SafetyLayer(drone)
    safety_layer.pre_check(tick_context(snapshot(FLYING, position_age=1.0)))

    safety_layer.end_flight(flight_end_reason)
    safety_layer.send(())

    assert safety_layer.flight_end_reason is FlightEndReason.PRE_CHECK_FAILED
    assert drone.command_log == ["land"]


def test_only_the_pre_check_sets_the_flight_end_for_a_failed_pre_check() -> None:
    safety_layer = SafetyLayer(CallNotingDrone())

    with pytest.raises(ValueError, match="Only the safety pre-check"):
        safety_layer.end_flight(FlightEndReason.PRE_CHECK_FAILED)

    assert safety_layer.flight_end_reason is None


@pytest.mark.parametrize(
    ("flight_end_reason", "level"),
    [(FlightEndReason.STOP_REQUEST, logging.INFO), (FlightEndReason.BEHAVIOR_DONE_IN_FLIGHT, logging.WARNING)],
)
def test_a_flight_end_is_logged_with_its_reason(
    flight_end_reason: FlightEndReason, level: int, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger=SAFETY_LOGGER)

    SafetyLayer(CallNotingDrone()).end_flight(flight_end_reason)

    assert [(record.levelno, record.getMessage()) for record in caplog.records] == [
        (level, f"The flight is over: {flight_end_reason.value}. Landing.")
    ]


# --- This tick's events, for its recording (ADR-0088) ----------------------------------


def test_a_failed_pre_checks_broken_rules_are_events_on_its_tick_only_but_kept_for_the_run() -> None:
    """After the flight end the pre-check doesn't run, so no later tick has any. The failsafe program reads the kept
    ones after the landing (ADR-0131)."""
    safety_layer = SafetyLayer(CallNotingDrone())

    safety_layer.pre_check(tick_context(snapshot(FLYING, position_age=1.0, battery_voltage=3.1)))
    failing_tick = safety_layer.events_this_tick
    safety_layer.send(())
    safety_layer.pre_check(tick_context(snapshot(FLYING, battery_voltage=3.1)))

    failures = (
        BrokenRule(SafetyRule.UNUSABLE_POSITION_ESTIMATE, "position estimate is 1.00 s old (stale after 0.25 s)"),
        BrokenRule(SafetyRule.LOW_BATTERY, "battery at 3.10 V (land below 3.20 V)"),
    )
    assert failing_tick == SafetyEvents(pre_check_failures=failures)
    assert safety_layer.events_this_tick == SafetyEvents(pre_check_failures=())
    assert safety_layer.pre_check_failures == failures
