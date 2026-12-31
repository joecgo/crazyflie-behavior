"""What each approved command request is sent as, and the flight phase it starts. Every case goes through `judge`, so
each request is also one its own rules approve."""

import math
from dataclasses import replace
from typing import NamedTuple

import pytest
from tests.command_examples import REQUEST_EXAMPLES
from tests.default_tuning import DECISION_TUNING, TAKE_OFF_AND_LANDING_TUNING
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
    with_estimate,
)
from tests.type_alias_helpers import one_case_per_class_in

from crazyflie_behavior.drone_commands import (
    Arm,
    Chirp,
    HighLevelDescent,
    HighLevelMove,
    LevelSetpoint,
    RelativeHighLevelMove,
    ResetEstimate,
    Silence,
    StartTakeOff,
    StopMotors,
    Tone,
)
from crazyflie_behavior.flight_state import (
    Cruise,
    FinalDescent,
    FlightState,
    HighLevelClimb,
    InitialClimb,
    LandingApproach,
    LandingHover,
)
from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.safety.approved_commands import Approved, ApprovedCommand, ApprovedMovement
from crazyflie_behavior.safety.requests import (
    ApproachFloor,
    ClimbLevel,
    ClimbTo,
    CommandRequest,
    DescendBlind,
    DescendLevel,
    Hover,
    HoverBeforeLanding,
    MoveTo,
    SetVelocity,
    TakeOff,
)
from crazyflie_behavior.safety.rules import judge
from crazyflie_behavior.snapshot import RangeReading, Snapshot
from crazyflie_behavior.take_off_and_landing_tuning import TakeOffAndLandingTuning

ALL_DIFFERENT = TakeOffAndLandingTuning(
    initial_climb_speed=0.5,
    final_descent_speed=0.25,
    final_descent_height=0.25,
    landing_approach_aim_below=0.125,
    landing_approach_backup_time=3.0,
    landing_approach_speed=0.0625,
    take_off_height_speed=2.0,
    hover_settle_duration=1.5,
    min_move_duration=0.125,
    final_descent_time_margin=2.0,
    height_if_unknown=4.0,
)
"""No two speeds or times alike, so reading the wrong one fails. Every value is exact in binary, and so is every number
worked out from them."""


class Case(NamedTuple):
    """An approved request, and what it's sent as."""

    flight_state: FlightState
    snapshot: Snapshot
    approved: Approved
    request: CommandRequest | None = None
    """None: the type's example."""


def flying_at(height: float) -> Snapshot:
    """Off the launch point, so a wrong x or y shows."""
    at_the_height = with_down_range(snapshot(FLYING), RangeReading.at_distance(height))
    return with_estimate(at_the_height, position=Vector3(0.5, 0.75, height))


NO_POSITION = replace(flying_at(0.25), position_estimate=None)
NAN_POSITION = with_estimate(flying_at(0.25), position=Vector3(math.nan, 0.75, 0.25))
"""One axis is enough. The height is fine, so the duration alone wouldn't show it."""
LAST_SEEN_AT_1_M = replace(
    IN_THE_LANDING_APPROACH,
    was_taken_over=False,
    down_window_started_at=NOW,
    current_highest_down_distance=1.0,
    last_down_distance_at=NOW,
)
STILL = RelativeHighLevelMove(Vector3.ZERO, 1.5)
DOWN_FROM_THE_UNKNOWN_HEIGHT = ApprovedMovement(
    RelativeHighLevelMove(Vector3(0.0, 0.0, -4.0), 64.0), LandingApproach(ends_at=NOW + 67.0)
)

CASES: dict[type, list[Case]] = {
    Arm: [Case(NO_FLIGHT, snapshot(), ApprovedCommand(Arm()))],
    TakeOff: [Case(NO_FLIGHT, snapshot(ARMED), ApprovedMovement(StartTakeOff(0.5), InitialClimb()))],
    ClimbLevel: [
        Case(IN_THE_INITIAL_CLIMB, flying_at(0.125), ApprovedMovement(LevelSetpoint(0.5), InitialClimb())),
    ],
    ClimbTo: [
        # 0.5 m at 2 m/s.
        Case(
            IN_THE_INITIAL_CLIMB,
            flying_at(0.25),
            ApprovedMovement(HighLevelMove(Vector3(0.5, 0.75, 0.75), 0.25), HighLevelClimb(ends_at=NOW + 0.25)),
            ClimbTo(0.75),
        ),
        # The estimate may read above the target: 0.5 m down at 2 m/s.
        Case(
            IN_THE_INITIAL_CLIMB,
            with_estimate(flying_at(0.25), position=Vector3(0.5, 0.75, 1.25)),
            ApprovedMovement(HighLevelMove(Vector3(0.5, 0.75, 0.75), 0.25), HighLevelClimb(ends_at=NOW + 0.25)),
            ClimbTo(0.75),
        ),
        *(
            Case(IN_THE_INITIAL_CLIMB, no_usable_position, ApprovedMovement(STILL, HighLevelClimb(ends_at=NOW + 1.5)))
            for no_usable_position in (NO_POSITION, NAN_POSITION)
        ),
    ],
    HoverBeforeLanding: [
        Case(IN_FLIGHT, flying_at(1.0), ApprovedMovement(STILL, LandingHover(ends_at=NOW + 1.5))),
    ],
    ApproachFloor: [
        # 1 m down to 0.125 m, at 1/16 m/s, then 3 s more.
        Case(
            IN_FLIGHT,
            flying_at(1.125),
            ApprovedMovement(HighLevelMove(Vector3(0.5, 0.75, 0.125), 16.0), LandingApproach(ends_at=NOW + 19.0)),
        ),
        # Already lower than that: it never climbs.
        Case(
            IN_FLIGHT,
            flying_at(0.0625),
            ApprovedMovement(HighLevelMove(Vector3(0.5, 0.75, 0.0625), 0.125), LandingApproach(ends_at=NOW + 3.125)),
        ),
        Case(IN_FLIGHT, NO_POSITION, DOWN_FROM_THE_UNKNOWN_HEIGHT),
        Case(IN_FLIGHT, NAN_POSITION, DOWN_FROM_THE_UNKNOWN_HEIGHT),
    ],
    DescendLevel: [
        Case(
            IN_THE_LANDING_APPROACH,
            flying_at(0.25),
            ApprovedMovement(LevelSetpoint(-0.25), FinalDescent(is_level=True)),
        ),
    ],
    DescendBlind: [
        # The time limit from the height it was last seen at, or from 4 m: at 1/4 m/s, and 2 s more.
        Case(
            LAST_SEEN_AT_1_M,
            flying_at(0.25),
            ApprovedMovement(HighLevelDescent(1.5, 6.0), FinalDescent(is_level=False)),
        ),
        # A level descent may turn into a blind one.
        Case(
            IN_THE_FINAL_DESCENT,
            flying_at(0.25),
            ApprovedMovement(HighLevelDescent(4.5, 18.0), FinalDescent(is_level=False)),
        ),
    ],
    StopMotors: [
        Case(replace(IN_THE_FINAL_DESCENT, flight_started_at=None), flying_at(0.0), ApprovedCommand(StopMotors())),
    ],
    Hover: [Case(IN_FLIGHT, flying_at(1.0), ApprovedMovement(STILL, Cruise()))],
    MoveTo: [
        Case(IN_FLIGHT, flying_at(1.0), ApprovedMovement(HighLevelMove(Vector3(1.0, 0.5, 0.75), 6.0), Cruise())),
    ],
    SetVelocity: [],  # TODO: refused until steering mode has a speed envelope (backlog #211)
    Chirp: [Case(IN_THE_INITIAL_CLIMB, flying_at(0.125), ApprovedCommand(Chirp()))],
    Tone: [Case(IN_THE_INITIAL_CLIMB, flying_at(0.125), ApprovedCommand(Tone(523.25)))],
    Silence: [Case(IN_THE_INITIAL_CLIMB, flying_at(0.125), ApprovedCommand(Silence()))],
    ResetEstimate: [Case(NO_FLIGHT, snapshot(), ApprovedCommand(ResetEstimate()))],
}


@pytest.mark.parametrize("request_type", one_case_per_class_in(CommandRequest))
def test_each_request_is_sent_as_its_command_and_starts_its_phase(request_type: type) -> None:
    tuning = replace(DECISION_TUNING, take_off_and_landing=ALL_DIFFERENT)

    for case in CASES[request_type]:
        request = case.request or REQUEST_EXAMPLES[request_type]
        verdict = judge(request, tick_context(case.snapshot, case.flight_state, tuning), None)
        assert verdict == case.approved


# --- How long a move takes --------------------------------------------------------------

HERE = Vector3(0.0, 0.0, 0.5)
"""Where the drone is in every `snapshot(FLYING)`."""
AIM_HEIGHT = TAKE_OFF_AND_LANDING_TUNING.final_descent_height - TAKE_OFF_AND_LANDING_TUNING.landing_approach_aim_below


@pytest.mark.parametrize(
    ("command_request", "flight_state", "height"),
    [
        (ClimbTo(0.5), IN_THE_INITIAL_CLIMB, 0.5),
        (ApproachFloor(), IN_FLIGHT, AIM_HEIGHT),
        (MoveTo(HERE), IN_FLIGHT, 0.5),
    ],
    ids=["climb", "landing approach", "move"],
)
def test_every_high_level_move_lasts_at_least_the_minimum(
    command_request: CommandRequest, flight_state: FlightState, height: float
) -> None:
    """Each of these goes to where the drone already is. A move of 0 s would make it lurch."""
    already_there = with_estimate(snapshot(FLYING), position=Vector3(0.0, 0.0, height))

    verdict = judge(command_request, tick_context(already_there, flight_state), None)

    assert isinstance(verdict, ApprovedMovement)
    assert isinstance(verdict.command, HighLevelMove)
    assert verdict.command.duration == TAKE_OFF_AND_LANDING_TUNING.min_move_duration


@pytest.mark.parametrize("speed", [0.0, -0.5])
def test_a_climb_speed_that_isnt_positive_is_a_bug(speed: float) -> None:
    """A negative one would give the shortest duration, so a violent climb."""
    tuning = replace(DECISION_TUNING, take_off_and_landing=TakeOffAndLandingTuning(take_off_height_speed=speed))

    with pytest.raises(ValueError, match="Speed must be positive"):
        judge(ClimbTo(0.7), tick_context(snapshot(FLYING), IN_THE_INITIAL_CLIMB, tuning), None)


TARGET = Vector3(0.4, 0.4, 0.7)
"""Inside the flight box, 0.6 m from `HERE` with every axis counted."""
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
    verdict = judge(MoveTo(TARGET, asked), tick_context(snapshot(FLYING)), None)

    assert isinstance(verdict, ApprovedMovement)
    assert isinstance(verdict.command, HighLevelMove)
    assert verdict.command.position == TARGET
    assert verdict.command.duration == pytest.approx(sent)
