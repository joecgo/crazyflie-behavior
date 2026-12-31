"""How a climb is going and which step it asks for in each flight phase, the command in each, and what a field test's
behavior does with a take-off that goes wrong."""

import math
from collections.abc import Callable
from dataclasses import replace
from typing import Any, NamedTuple

import pytest
from tests.behaviors.behavior_test_helpers import BehaviorRunner
from tests.behaviors.behavior_test_helpers import snapshot as snapshot_at
from tests.default_tuning import (
    ALL_DIFFERENT_TAKE_OFF_AND_LANDING_TUNING,
    DECISION_TUNING,
    FAILSAFE_TEST_TUNING,
    HOVER_TEST_TUNING,
)
from tests.safety.safety_test_helpers import (
    ARMED,
    FLYING,
    IN_FLIGHT,
    IN_THE_FINAL_DESCENT,
    IN_THE_HIGH_LEVEL_CLIMB,
    IN_THE_INITIAL_CLIMB,
    IN_THE_LANDING_APPROACH,
    IN_THE_LANDING_HOVER,
    JUST_TOOK_OFF,
    NO_FLIGHT,
    NOW,
    ON_THE_FLOOR,
    get_refusing_rules,
    snapshot,
    stamped,
    tick_context,
    with_down_range,
    with_estimate,
)
from tests.type_alias_helpers import classes_in, one_case_per_class_in

from crazyflie_behavior.behaviors.behavior import Behavior, BehaviorStatus
from crazyflie_behavior.behaviors.failsafe_test import FailsafeTest
from crazyflie_behavior.behaviors.hover_test import HoverTest
from crazyflie_behavior.behaviors.take_off import (
    AtTakeOffHeight,
    Climbing,
    ClimbProgress,
    TakeOffFailed,
    get_climb_progress,
    make_take_off_request,
)
from crazyflie_behavior.drone_commands import (
    HighLevelMove,
    LevelSetpoint,
    RelativeHighLevelMove,
    StartTakeOff,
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
    PhaseEndReason,
)
from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.safety.limits import DecisionTuning
from crazyflie_behavior.safety.requests import (
    ClimbLevelRequest,
    ClimbRequest,
    ClimbToRequest,
    TakeOffRequest,
)
from crazyflie_behavior.safety.rules import judge
from crazyflie_behavior.snapshot import RangeReading, Snapshot

HEIGHT = 0.75
HEIGHT_TOLERANCE = 0.125
HIGH = snapshot(FLYING)
"""At 0.5 m by the down range, with flow."""
LOW = with_down_range(snapshot(FLYING), RangeReading.at_distance(0.1))
"""Under the final descent height, so in the bad-flow zone."""
NO_DISTANCE = with_down_range(snapshot(FLYING), RangeReading.invalid())
CAME_DOWN_BY_ITSELF = snapshot(ARMED)
"""The drone status says not flying."""


CAME_DOWN = "the drone came down by itself during the take-off"


class ClimbCase(NamedTuple):
    flight_state: FlightState
    snapshot: Snapshot
    progress: type[ClimbLevelRequest | ClimbToRequest] | AtTakeOffHeight | TakeOffFailed | None
    """The type of the step a climb still going on asks for, or None if it asks for nothing. Otherwise how it ended."""


def at_the_height(tick_snapshot: Snapshot) -> Snapshot:
    return with_estimate(tick_snapshot, position=Vector3(0.0, 0.0, HEIGHT))


CLIMB_CASES: dict[type, list[ClimbCase]] = {
    type(None): [
        # Its take-off's send raised: it may be on its way up.
        ClimbCase(JUST_TOOK_OFF, snapshot(ARMED), None),
        ClimbCase(NO_FLIGHT, snapshot(ARMED), TakeOffFailed(CAME_DOWN)),
    ],
    InitialClimb: [
        ClimbCase(IN_THE_INITIAL_CLIMB, LOW, ClimbLevelRequest),
        ClimbCase(IN_THE_INITIAL_CLIMB, HIGH, ClimbToRequest),
        # At the height already, but the initial climb must end with the move there.
        ClimbCase(IN_THE_INITIAL_CLIMB, at_the_height(LOW), ClimbLevelRequest),
        ClimbCase(IN_THE_INITIAL_CLIMB, at_the_height(HIGH), ClimbToRequest),
        ClimbCase(
            IN_THE_INITIAL_CLIMB,
            replace(HIGH, velocity_uncertainty=None),
            TakeOffFailed(PhaseEndReason.CLIMB_WITHOUT_FLOW.value),
        ),
        ClimbCase(
            replace(IN_THE_INITIAL_CLIMB, flight_started_at=NOW - 60.0),
            LOW,
            TakeOffFailed(PhaseEndReason.CLIMB_TIME_LIMIT_UP.value),
        ),
    ],
    HighLevelClimb: [
        ClimbCase(IN_THE_HIGH_LEVEL_CLIMB, HIGH, None),
        ClimbCase(IN_THE_HIGH_LEVEL_CLIMB, at_the_height(HIGH), AtTakeOffHeight()),
    ],
    Cruise: [
        ClimbCase(IN_FLIGHT, HIGH, None),
        ClimbCase(IN_FLIGHT, at_the_height(HIGH), AtTakeOffHeight()),
        ClimbCase(IN_FLIGHT, at_the_height(CAME_DOWN_BY_ITSELF), TakeOffFailed(CAME_DOWN)),
    ],
    LandingHover: [ClimbCase(IN_THE_LANDING_HOVER, HIGH, None)],
    LandingApproach: [ClimbCase(IN_THE_LANDING_APPROACH, HIGH, None)],
    FinalDescent: [ClimbCase(IN_THE_FINAL_DESCENT, LOW, None)],
}


@pytest.mark.parametrize("phase_type", one_case_per_class_in(FlightPhase))
def test_a_climb_says_how_it_is_going_in_each_phase(phase_type: type) -> None:
    for case in CLIMB_CASES[phase_type]:
        progress = get_climb_progress(tick_context(case.snapshot, case.flight_state), HEIGHT, HEIGHT_TOLERANCE)
        assert summarize(progress) == case.progress


def summarize(progress: ClimbProgress) -> type | AtTakeOffHeight | TakeOffFailed | None:
    match progress:
        case Climbing():
            return None if progress.request is None else type(progress.request)
        case AtTakeOffHeight() | TakeOffFailed():
            return progress


@pytest.mark.parametrize(
    ("estimated_height", "expected"),
    [
        (HEIGHT - HEIGHT_TOLERANCE, AtTakeOffHeight()),
        (HEIGHT + HEIGHT_TOLERANCE, AtTakeOffHeight()),
        (HEIGHT - HEIGHT_TOLERANCE - 0.0625, Climbing(None)),
        (HEIGHT + HEIGHT_TOLERANCE + 0.0625, Climbing(None)),
        (math.nan, Climbing(None)),
        (None, Climbing(None)),
    ],
    ids=["just low enough", "just high enough", "too low", "too high", "NaN estimate", "no estimate"],
)
def test_a_climb_is_done_within_the_tolerance_of_the_height(
    estimated_height: float | None, expected: ClimbProgress
) -> None:
    if estimated_height is None:
        tick_snapshot = replace(HIGH, position_estimate=None)
    else:
        tick_snapshot = with_estimate(HIGH, position=Vector3(0.0, 0.0, estimated_height))

    assert (
        get_climb_progress(tick_context(tick_snapshot, IN_THE_HIGH_LEVEL_CLIMB), HEIGHT, HEIGHT_TOLERANCE) == expected
    )


# --- The command in each step ---------------------------------------------------------------

ALL_DIFFERENT = replace(DECISION_TUNING, take_off_and_landing=ALL_DIFFERENT_TAKE_OFF_AND_LANDING_TUNING)
HIGH_ENOUGH = with_down_range(snapshot(FLYING), RangeReading.at_distance(0.25))
"""The end of the initial climb."""


def estimated_at(height: float) -> Snapshot:
    """Off the launch point, so a wrong x or y shows."""
    return with_estimate(HIGH_ENOUGH, position=Vector3(0.5, 0.75, height))


@pytest.mark.parametrize(
    ("flight_state", "tick_snapshot", "expected"),
    [
        (IN_THE_INITIAL_CLIMB, LOW, ClimbLevelRequest(LevelSetpoint(0.5))),
        # 0.5 m at 2 m/s. The estimate may read above the target.
        (IN_THE_INITIAL_CLIMB, estimated_at(0.25), ClimbToRequest(HighLevelMove(Vector3(0.5, 0.75, HEIGHT), 0.25))),
        (IN_THE_INITIAL_CLIMB, estimated_at(1.25), ClimbToRequest(HighLevelMove(Vector3(0.5, 0.75, HEIGHT), 0.25))),
        # Already there: a move of 0 s would make it lurch.
        (IN_THE_INITIAL_CLIMB, estimated_at(HEIGHT), ClimbToRequest(HighLevelMove(Vector3(0.5, 0.75, HEIGHT), 0.125))),
        (
            IN_THE_INITIAL_CLIMB,
            replace(HIGH_ENOUGH, position_estimate=None),
            ClimbToRequest(RelativeHighLevelMove(Vector3.ZERO, 1.5)),
        ),
        (IN_THE_INITIAL_CLIMB, estimated_at(math.nan), ClimbToRequest(RelativeHighLevelMove(Vector3.ZERO, 1.5))),
    ],
    ids=[
        "level climb",
        "up to the height",
        "down to the height",
        "at the height",
        "no estimate",
        "NaN estimate",
    ],
)
def test_each_step_of_a_climb_has_its_command(
    flight_state: FlightState, tick_snapshot: Snapshot, expected: ClimbLevelRequest | ClimbToRequest
) -> None:
    tick = tick_context(tick_snapshot, flight_state, ALL_DIFFERENT)

    assert get_climb_progress(tick, HEIGHT, HEIGHT_TOLERANCE) == Climbing(expected)


def test_a_take_off_starts_with_its_command() -> None:
    tick = tick_context(snapshot(ARMED), NO_FLIGHT, ALL_DIFFERENT)

    assert make_take_off_request(tick, HEIGHT) == TakeOffRequest(HEIGHT, StartTakeOff(0.5))


@pytest.mark.parametrize("speed", [0.0, -0.5])
def test_a_climb_speed_that_isnt_positive_is_a_bug(speed: float) -> None:
    """A negative one would give the shortest duration, so a violent climb."""
    no_speed = replace(DECISION_TUNING.take_off_and_landing, take_off_height_speed=speed)
    tuning = replace(DECISION_TUNING, take_off_and_landing=no_speed)

    with pytest.raises(ValueError, match="Speed must be positive"):
        get_climb_progress(tick_context(HIGH, IN_THE_INITIAL_CLIMB, tuning), HEIGHT, HEIGHT_TOLERANCE)


UNUSABLE_POSITIONS: dict[str, Callable[[Snapshot], Snapshot]] = {
    "fine": lambda tick_snapshot: tick_snapshot,
    "missing": lambda tick_snapshot: replace(tick_snapshot, position_estimate=None),
    "stale": lambda tick_snapshot: replace(tick_snapshot, position_estimate=stamped(Vector3(0.7, -0.3, 0.9), 60.0)),
    "not finite": lambda tick_snapshot: with_estimate(tick_snapshot, position=Vector3(0.1, 0.2, math.nan)),
}


@pytest.mark.parametrize("position", UNUSABLE_POSITIONS)
@pytest.mark.parametrize("tuning", [DECISION_TUNING, ALL_DIFFERENT], ids=["default tuning", "all different"])
def test_every_step_of_a_climb_passes_the_safety_rules(position: str, tuning: DecisionTuning) -> None:
    """A refused step ends the flight, so what the climb asks for and what the rules allow must not drift apart."""
    judged: list[ClimbRequest] = []
    if position == "fine":  # a drone on the floor needs a usable estimate, and stays there without one
        tick = tick_context(snapshot(ARMED), NO_FLIGHT, tuning)
        judged.append(make_take_off_request(tick, HEIGHT))
        assert get_refusing_rules(judge(judged[-1], tick, None)) == []
    for case in [case for cases in CLIMB_CASES.values() for case in cases]:
        tick = tick_context(UNUSABLE_POSITIONS[position](case.snapshot), case.flight_state, tuning)
        progress = get_climb_progress(tick, HEIGHT, HEIGHT_TOLERANCE)
        if isinstance(progress, Climbing) and progress.request is not None:
            judged.append(progress.request)
            assert get_refusing_rules(judge(progress.request, tick, None)) == [], progress.request

    assert {type(step) for step in judged} >= classes_in(ClimbRequest) - {TakeOffRequest}


# --- A take-off that goes wrong -----------------------------------------------------------


@pytest.mark.parametrize(
    "behavior",
    [HoverTest(HOVER_TEST_TUNING), FailsafeTest(FAILSAFE_TEST_TUNING)],
    ids=["hover test", "failsafe test"],
)
@pytest.mark.parametrize(
    ("tick_snapshots", "reason"),
    [
        ([snapshot_at(3.0, FLYING, height=0.1)], "climb time limit up"),
        (
            [snapshot_at(0.5, FLYING, height=0.2), snapshot_at(3.0, ARMED)],
            "the drone came down by itself during the take-off",
        ),
    ],
    ids=["the climb fails", "it comes down by itself"],
)
def test_a_field_test_whose_take_off_goes_wrong_fails_at_once_and_never_takes_off_again(
    behavior: Behavior[Any], tick_snapshots: list[Snapshot], reason: str
) -> None:
    runner = BehaviorRunner[Any](behavior)
    runner.tick(snapshot_at(0.0, ON_THE_FLOOR))
    runner.tick(snapshot_at(0.25, ARMED))

    statuses = [runner.tick(tick_snapshot) for tick_snapshot in tick_snapshots]

    assert statuses[-1] is BehaviorStatus.FAILED
    assert [request.height for request in runner.requests if isinstance(request, TakeOffRequest)] == [0.5]
    [error] = runner.errors
    assert error.endswith(f" failed: {reason}")
