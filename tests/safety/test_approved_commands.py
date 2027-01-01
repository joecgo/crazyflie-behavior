"""An approved command request keeps its command, and starts its flight phase or goes on with it. Every case goes
through `judge`, so each request is also one its own rules approve."""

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
    IN_THE_STEADY_CLIMB,
    NO_FLIGHT,
    NOW,
    snapshot,
    tick_context,
    with_down_range,
    with_estimate,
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
    InitialClimb,
    LandingApproach,
    SteadyClimb,
)
from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.safety.approved_commands import ApprovedFlightCommand
from crazyflie_behavior.safety.requests import (
    ApproachFloorRequest,
    ArmRequest,
    ChirpRequest,
    ClimbLevelRequest,
    ClimbSteadyRequest,
    ClimbToRequest,
    CommandRequest,
    DescendBlindRequest,
    DescendLevelRequest,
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
    """An approved request, and the phase it starts or goes on with."""

    flight_state: FlightState
    snapshot: Snapshot
    phase: FlightPhase | None
    """None: it belongs to none, so what's under way goes on."""
    command: DroneCommand | None = None
    """None: the request's own."""


LOW = with_down_range(snapshot(FLYING), RangeReading.at_distance(0.1))
HIGH = snapshot(FLYING)
TUNING = TAKE_OFF_AND_LANDING_TUNING
MOVE = HighLevelMove(Vector3(1.0, 1.0, 0.5), duration=2.0)
FLEW_HIGHER = replace(
    IN_FLIGHT, was_taken_over=False, current_highest_down_distance=0.75, last_down_distance_at=NOW - 0.5
)
"""Up to 0.75 m in the last second."""
APPROACH_ENDS_AT = NOW + 2.0 + TUNING.landing_approach_backup_time
"""From 0.75 m to the final descent height takes 2 s."""


CASES: dict[type, list[Case]] = {
    ArmRequest: [Case(NO_FLIGHT, snapshot(), None)],
    TakeOffRequest: [Case(NO_FLIGHT, snapshot(ARMED), InitialClimb())],
    ClimbLevelRequest: [Case(IN_THE_INITIAL_CLIMB, LOW, InitialClimb())],
    ClimbSteadyRequest: [
        # By an estimate of 0 m, 0.8 m below the end of a climb to 1 m, so it takes 2 s.
        Case(
            IN_THE_INITIAL_CLIMB,
            with_estimate(HIGH, position=Vector3.ZERO),
            SteadyClimb(height=1.0, ends_at=NOW + 2.0 + TUNING.steady_climb_backup_time),
        ),
        # Going on keeps its end time, or that would never come.
        Case(IN_THE_STEADY_CLIMB, HIGH, IN_THE_STEADY_CLIMB.phase),
    ],
    ClimbToRequest: [Case(IN_THE_INITIAL_CLIMB, HIGH, Cruise()), Case(IN_THE_STEADY_CLIMB, HIGH, Cruise())],
    ApproachFloorRequest: [
        Case(FLEW_HIGHER, HIGH, LandingApproach(APPROACH_ENDS_AT, brakes_until=NOW + TUNING.landing_brake_time)),
        # Going on keeps its end times too.
        Case(IN_THE_LANDING_APPROACH, HIGH, IN_THE_LANDING_APPROACH.phase),
    ],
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
def test_each_request_keeps_its_command_and_starts_its_phase_or_goes_on_with_it(request_type: type) -> None:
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
"""Seconds: the safety layer's own duration for that move, 0.6 m / 0.2 m/s."""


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
