"""An approved command request keeps its command, and starts its flight phase. Every case goes through `judge`, so each
request is also one its own rules approve."""

import math
from dataclasses import replace
from typing import NamedTuple

import pytest
from tests.command_examples import REQUEST_EXAMPLES
from tests.default_tuning import TAKE_OFF_AND_LANDING_TUNING
from tests.safety.safety_test_helpers import (
    ARMED,
    FLYING,
    IN_FLIGHT,
    IN_THE_FINAL_DESCENT,
    IN_THE_INITIAL_CLIMB,
    IN_THE_LANDING_APPROACH,
    NO_FLIGHT,
    NOW,
    snapshot,
    tick_context,
    with_down_range,
)
from tests.type_alias_helpers import one_case_per_class_in

from crazyflie_behavior.drone_commands import (
    DroneCommand,
    HighLevelMove,
)
from crazyflie_behavior.flight_state import (
    Cruise,
    FinalDescent,
    FlightPhase,
    FlightState,
    HighLevelClimb,
    InitialClimb,
    LandingApproach,
    LandingHover,
)
from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.safety.approved_commands import ApprovedFlightCommand
from crazyflie_behavior.safety.requests import (
    ApproachFloorRequest,
    ArmRequest,
    ChirpRequest,
    ClimbLevelRequest,
    ClimbToRequest,
    CommandRequest,
    DescendBlindRequest,
    DescendLevelRequest,
    HoverBeforeLandingRequest,
    HoverRequest,
    MoveToRequest,
    Refused,
    ResetEstimateRequest,
    SetVelocityRequest,
    SilenceRequest,
    StopMotorsRequest,
    TakeOffRequest,
    ToneRequest,
)
from crazyflie_behavior.safety.rules import judge
from crazyflie_behavior.snapshot import RangeReading, Snapshot


class Case(NamedTuple):
    """An approved request, and the phase it starts."""

    flight_state: FlightState
    snapshot: Snapshot
    phase: FlightPhase | None
    """None: it starts none, so what's under way goes on."""
    command: DroneCommand | None = None
    """None: the request's own."""


LOW = with_down_range(snapshot(FLYING), RangeReading.at_distance(0.1))
HIGH = snapshot(FLYING)
BACKUP_TIME = TAKE_OFF_AND_LANDING_TUNING.landing_approach_backup_time

CASES: dict[type, list[Case]] = {
    ArmRequest: [Case(NO_FLIGHT, snapshot(), None)],
    TakeOffRequest: [Case(NO_FLIGHT, snapshot(ARMED), InitialClimb())],
    ClimbLevelRequest: [Case(IN_THE_INITIAL_CLIMB, LOW, InitialClimb())],
    ClimbToRequest: [Case(IN_THE_INITIAL_CLIMB, HIGH, HighLevelClimb(ends_at=NOW + 10.0))],
    HoverBeforeLandingRequest: [Case(IN_FLIGHT, HIGH, LandingHover(ends_at=NOW + 1.0))],
    ApproachFloorRequest: [Case(IN_FLIGHT, HIGH, LandingApproach(ends_at=NOW + 1.25 + BACKUP_TIME))],
    DescendLevelRequest: [Case(IN_THE_LANDING_APPROACH, LOW, FinalDescent(is_level=True))],
    # A level descent may turn into a blind one.
    DescendBlindRequest: [Case(IN_THE_FINAL_DESCENT, LOW, FinalDescent(is_level=False))],
    StopMotorsRequest: [Case(replace(IN_THE_FINAL_DESCENT, flight_started_at=None), LOW, None)],
    HoverRequest: [Case(IN_FLIGHT, HIGH, Cruise())],
    MoveToRequest: [Case(IN_FLIGHT, HIGH, Cruise(), HighLevelMove(Vector3(1.0, 0.5, 0.75), 6.0))],
    SetVelocityRequest: [],  # TODO: refused until steering mode has a speed envelope (backlog #211)
    ChirpRequest: [Case(IN_THE_INITIAL_CLIMB, LOW, None)],
    ToneRequest: [Case(IN_THE_INITIAL_CLIMB, LOW, None)],
    SilenceRequest: [Case(IN_THE_INITIAL_CLIMB, LOW, None)],
    ResetEstimateRequest: [Case(NO_FLIGHT, snapshot(), None)],
}


@pytest.mark.parametrize("request_type", one_case_per_class_in(CommandRequest))
def test_each_request_keeps_its_command_and_starts_its_phase(request_type: type) -> None:
    request = REQUEST_EXAMPLES[request_type]

    for case in CASES[request_type]:
        verdict = judge(request, tick_context(case.snapshot, case.flight_state), None)
        assert not isinstance(verdict, Refused)
        assert verdict.command == (case.command or getattr(request, "command", request))
        assert (verdict.phase if isinstance(verdict, ApprovedFlightCommand) else None) == case.phase


# --- How long a move takes --------------------------------------------------------------


def test_a_move_lasts_at_least_the_minimum() -> None:
    """This one goes to where the drone already is. A move of 0 s would make it lurch."""
    verdict = judge(MoveToRequest(Vector3(0.0, 0.0, 0.5)), tick_context(snapshot(FLYING)), None)

    assert isinstance(verdict, ApprovedFlightCommand)
    assert isinstance(verdict.command, HighLevelMove)
    assert verdict.command.duration == TAKE_OFF_AND_LANDING_TUNING.min_move_duration


TARGET = Vector3(0.4, 0.4, 0.7)
"""Inside the flight box, 0.6 m from the drone with every axis counted."""
OWN_DURATION = 3.0
"""Seconds: the safety layer's own duration for that move, 2.5 x 0.6 m / 0.5 m/s."""


@pytest.mark.parametrize(
    ("asked", "sent"),
    [
        (None, OWN_DURATION),
        (OWN_DURATION + 1.0, OWN_DURATION + 1.0),
        (OWN_DURATION - 1.0, OWN_DURATION),
        (0.0, OWN_DURATION),
        (-OWN_DURATION, OWN_DURATION),
        (math.nan, OWN_DURATION),
        (math.inf, OWN_DURATION),
    ],
    ids=["none", "longer", "shorter", "zero", "negative", "NaN", "infinite"],
)
def test_a_move_gets_the_safety_layers_own_duration_unless_it_asks_for_a_longer_one(
    asked: float | None, sent: float
) -> None:
    """A bad duration never refuses the move and never raises: either would end in a landing."""
    verdict = judge(MoveToRequest(TARGET, asked), tick_context(snapshot(FLYING)), None)

    assert isinstance(verdict, ApprovedFlightCommand)
    assert isinstance(verdict.command, HighLevelMove)
    assert verdict.command.position == TARGET
    assert verdict.command.duration == pytest.approx(sent)
