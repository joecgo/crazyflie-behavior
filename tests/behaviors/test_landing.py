"""Which step a landing asks for in each flight phase, and the command in each. The failsafe landing uses
`get_next_landing_request` too."""

import math
from collections.abc import Callable
from dataclasses import replace
from typing import NamedTuple

import pytest
from tests.default_tuning import (
    ALL_DIFFERENT_TAKE_OFF_AND_LANDING_TUNING,
    DECISION_TUNING,
)
from tests.safety.safety_test_helpers import (
    ARMED,
    FLYING,
    IN_A_BLIND_DESCENT,
    IN_FLIGHT,
    IN_THE_FINAL_DESCENT,
    IN_THE_HIGH_LEVEL_CLIMB,
    IN_THE_INITIAL_CLIMB,
    IN_THE_LANDING_APPROACH,
    IN_THE_LANDING_HOVER,
    JUST_TOOK_OFF,
    NO_FLIGHT,
    NOW,
    get_refusing_rules,
    snapshot,
    stamped,
    tick_context,
    with_down_range,
    with_estimate,
)
from tests.type_alias_helpers import classes_in, one_case_per_class_in

from crazyflie_behavior.behaviors.landing import get_next_landing_request
from crazyflie_behavior.drone_commands import (
    HighLevelDescent,
    HighLevelMove,
    LevelSetpoint,
    MovementCommand,
    RelativeHighLevelMove,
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
    SentMovement,
)
from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.safety.limits import DecisionTuning
from crazyflie_behavior.safety.requests import (
    ApproachFloorRequest,
    CommandRequest,
    DescendBlindRequest,
    DescendLevelRequest,
    FlightEndReason,
    HoverBeforeLandingRequest,
    LandingRequest,
    StopMotorsRequest,
)
from crazyflie_behavior.safety.rules import judge
from crazyflie_behavior.snapshot import RangeReading, Snapshot

HIGH = snapshot(FLYING)
"""At 0.5 m by the down range, with flow."""
LOW = with_down_range(snapshot(FLYING), RangeReading.at_distance(0.1))
"""Under the final descent height, so in the bad-flow zone."""
NO_DISTANCE = with_down_range(snapshot(FLYING), RangeReading.invalid())
CAME_DOWN_BY_ITSELF = snapshot(ARMED)
"""The drone status says not flying."""


def after_sending(
    flight_state: FlightState, command: MovementCommand, sent_for: FlightPhase, seconds_ago: float = 0.5
) -> FlightState:
    sent_at = NOW - seconds_ago
    movement = SentMovement(command, sent_for, sent_at, sent_at, highest_down_distance=None)
    return replace(flight_state, latest_movement=movement)


class LandingCase(NamedTuple):
    flight_state: FlightState
    snapshot: Snapshot
    step: type[LandingRequest] | None


MOVE = HighLevelMove(Vector3(1.0, 1.0, 0.5), duration=2.0)
LEVEL_DESCENT = LevelSetpoint(-0.3)
LEVEL = FinalDescent(is_level=True)
HOVER_IS_DONE = replace(IN_THE_LANDING_HOVER, phase=LandingHover(ends_at=NOW))
BACKUP_TIME_IS_UP = replace(IN_THE_LANDING_APPROACH, phase=LandingApproach(ends_at=NOW))

LANDING_CASES: dict[type, list[LandingCase]] = {
    type(None): [
        LandingCase(NO_FLIGHT, snapshot(ARMED), StopMotorsRequest),
        LandingCase(FlightState(motor_stop_sent_at=NOW - 1.0), snapshot(ARMED), None),
        # Its take-off's send raised.
        LandingCase(JUST_TOOK_OFF, LOW, DescendLevelRequest),
        LandingCase(JUST_TOOK_OFF, HIGH, ApproachFloorRequest),
    ],
    # Never by a move: that could tilt in the bad-flow zone.
    InitialClimb: [
        LandingCase(IN_THE_INITIAL_CLIMB, LOW, DescendLevelRequest),
        LandingCase(IN_THE_INITIAL_CLIMB, HIGH, DescendLevelRequest),
        LandingCase(IN_THE_INITIAL_CLIMB, NO_DISTANCE, DescendBlindRequest),
    ],
    HighLevelClimb: [
        LandingCase(IN_THE_HIGH_LEVEL_CLIMB, HIGH, ApproachFloorRequest),
        LandingCase(IN_THE_HIGH_LEVEL_CLIMB, LOW, DescendLevelRequest),
    ],
    Cruise: [
        LandingCase(IN_FLIGHT, HIGH, ApproachFloorRequest),
        LandingCase(IN_FLIGHT, LOW, DescendLevelRequest),
        LandingCase(IN_FLIGHT, NO_DISTANCE, ApproachFloorRequest),
        LandingCase(IN_FLIGHT, CAME_DOWN_BY_ITSELF, StopMotorsRequest),
        LandingCase(after_sending(IN_FLIGHT, MOVE, Cruise()), HIGH, HoverBeforeLandingRequest),
        LandingCase(after_sending(IN_FLIGHT, MOVE, Cruise()), LOW, DescendLevelRequest),
        LandingCase(after_sending(IN_FLIGHT, MOVE, Cruise(), seconds_ago=MOVE.duration), HIGH, ApproachFloorRequest),
    ],
    LandingHover: [
        LandingCase(IN_THE_LANDING_HOVER, HIGH, None),
        LandingCase(HOVER_IS_DONE, HIGH, ApproachFloorRequest),
        LandingCase(HOVER_IS_DONE, LOW, DescendLevelRequest),
        # A descent's send raised after it went out: its setpoint stream must be fed, or the motors cut out.
        LandingCase(after_sending(IN_THE_LANDING_HOVER, LEVEL_DESCENT, LEVEL), HIGH, DescendLevelRequest),
    ],
    LandingApproach: [
        LandingCase(IN_THE_LANDING_APPROACH, HIGH, None),
        LandingCase(IN_THE_LANDING_APPROACH, NO_DISTANCE, None),
        LandingCase(IN_THE_LANDING_APPROACH, LOW, DescendLevelRequest),
        LandingCase(BACKUP_TIME_IS_UP, HIGH, DescendLevelRequest),
        LandingCase(BACKUP_TIME_IS_UP, NO_DISTANCE, DescendBlindRequest),
        LandingCase(after_sending(IN_THE_LANDING_APPROACH, LEVEL_DESCENT, LEVEL), HIGH, DescendLevelRequest),
    ],
    FinalDescent: [
        LandingCase(IN_THE_FINAL_DESCENT, LOW, DescendLevelRequest),
        LandingCase(IN_THE_FINAL_DESCENT, NO_DISTANCE, DescendLevelRequest),
        LandingCase(IN_A_BLIND_DESCENT, NO_DISTANCE, None),
        LandingCase(after_sending(IN_A_BLIND_DESCENT, LEVEL_DESCENT, LEVEL), NO_DISTANCE, DescendLevelRequest),
        # Out of time, and by touchdown.
        LandingCase(
            after_sending(IN_THE_FINAL_DESCENT, LEVEL_DESCENT, LEVEL, seconds_ago=60.0), LOW, StopMotorsRequest
        ),
        LandingCase(
            replace(after_sending(IN_THE_FINAL_DESCENT, LEVEL_DESCENT, LEVEL), down_range_low_since=NOW - 0.5),
            LOW,
            StopMotorsRequest,
        ),
    ],
}


@pytest.mark.parametrize("phase_type", one_case_per_class_in(FlightPhase))
def test_a_landing_asks_for_the_step_its_phase_needs(phase_type: type) -> None:
    for case in LANDING_CASES[phase_type]:
        step = get_next_landing_request(tick_context(case.snapshot, case.flight_state))
        assert (None if step is None else type(step)) == case.step


# --- The command in each step ---------------------------------------------------------------

ALL_DIFFERENT = replace(DECISION_TUNING, take_off_and_landing=ALL_DIFFERENT_TAKE_OFF_AND_LANDING_TUNING)


def flying_at(height: float) -> Snapshot:
    """Off the launch point, so a wrong x or y shows."""
    at_the_height = with_down_range(snapshot(FLYING), RangeReading.at_distance(height))
    return with_estimate(at_the_height, position=Vector3(0.5, 0.75, height))


NO_POSITION = replace(flying_at(1.0), position_estimate=None)
LAST_SEEN_AT_1_M = replace(
    BACKUP_TIME_IS_UP,
    was_taken_over=False,
    down_window_started_at=NOW,
    current_highest_down_distance=1.0,
    last_down_distance_at=NOW,
)
STRAIGHT_DOWN_4_M = ApproachFloorRequest(RelativeHighLevelMove(Vector3(0.0, 0.0, -4.0), 64.0))


@pytest.mark.parametrize(
    ("flight_state", "tick_snapshot", "expected"),
    [
        (
            after_sending(IN_FLIGHT, MOVE, Cruise()),
            HIGH,
            HoverBeforeLandingRequest(RelativeHighLevelMove(Vector3.ZERO, 1.5)),
        ),
        # 1 m down to 0.125 m, at 1/16 m/s.
        (IN_FLIGHT, flying_at(1.125), ApproachFloorRequest(HighLevelMove(Vector3(0.5, 0.75, 0.125), 16.0))),
        # The estimate reads lower than that already: it never climbs.
        (
            IN_FLIGHT,
            with_estimate(HIGH, position=Vector3(0.5, 0.75, 0.0625)),
            ApproachFloorRequest(HighLevelMove(Vector3(0.5, 0.75, 0.0625), 0.125)),
        ),
        (IN_FLIGHT, NO_POSITION, STRAIGHT_DOWN_4_M),
        (IN_FLIGHT, with_estimate(HIGH, position=Vector3(0.5, 0.75, math.nan)), STRAIGHT_DOWN_4_M),
        (IN_THE_LANDING_APPROACH, flying_at(0.25), DescendLevelRequest(LevelSetpoint(-0.25))),
        # The time limit from the height it was last seen at, or from 4 m: at 1/4 m/s, and 2 s more.
        (LAST_SEEN_AT_1_M, NO_DISTANCE, DescendBlindRequest(HighLevelDescent(1.5, 6.0))),
        (BACKUP_TIME_IS_UP, NO_DISTANCE, DescendBlindRequest(HighLevelDescent(4.5, 18.0))),
    ],
    ids=[
        "hover",
        "approach",
        "approach from below its aim",
        "approach without an estimate",
        "approach with a NaN estimate",
        "level descent",
        "blind descent from 1 m",
        "blind descent from an unknown height",
    ],
)
def test_each_step_of_a_landing_has_its_command(
    flight_state: FlightState, tick_snapshot: Snapshot, expected: LandingRequest
) -> None:
    assert get_next_landing_request(tick_context(tick_snapshot, flight_state, ALL_DIFFERENT)) == expected


UNUSABLE_POSITIONS: dict[str, Callable[[Snapshot], Snapshot]] = {
    "fine": lambda tick_snapshot: tick_snapshot,
    "missing": lambda tick_snapshot: replace(tick_snapshot, position_estimate=None),
    "stale": lambda tick_snapshot: replace(tick_snapshot, position_estimate=stamped(Vector3(0.7, -0.3, 0.9), 60.0)),
    "not finite": lambda tick_snapshot: with_estimate(tick_snapshot, position=Vector3(0.1, 0.2, math.nan)),
}


@pytest.mark.parametrize("position", UNUSABLE_POSITIONS)
@pytest.mark.parametrize("tuning", [DECISION_TUNING, ALL_DIFFERENT], ids=["default tuning", "all different"])
def test_every_step_of_a_landing_passes_the_safety_rules(position: str, tuning: DecisionTuning) -> None:
    """A refused step of the failsafe landing is an error, and the last-resort landing may be all that's left. So what
    `get_next_landing_request` makes and what the rules allow must not drift apart."""
    judged: list[CommandRequest] = []
    for case in [case for cases in LANDING_CASES.values() for case in cases]:
        for height in (0.05, 0.31, 0.5, 1.7, 2.9):  # not exact in binary, so the rules' rounding is tried too
            at_the_height = with_estimate(case.snapshot, position=Vector3(0.13, -0.37, height))
            tick = tick_context(UNUSABLE_POSITIONS[position](at_the_height), case.flight_state, tuning)
            step = get_next_landing_request(tick)
            if step is not None:
                judged.append(step)
                assert get_refusing_rules(judge(step, tick, FlightEndReason.PRE_CHECK_FAILED)) == [], step

    assert {type(step) for step in judged} == classes_in(LandingRequest)
