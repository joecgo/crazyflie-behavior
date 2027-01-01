"""Which step a landing asks for in each flight phase, and the command in each. The failsafe landing uses
`get_next_landing_request` too."""

from dataclasses import replace
from typing import NamedTuple

import pytest
from tests.default_tuning import (
    ALL_DIFFERENT_TAKE_OFF_AND_LANDING_TUNING,
    DECISION_TUNING,
    TAKE_OFF_AND_LANDING_TUNING,
)
from tests.safety.safety_test_helpers import (
    ARMED,
    FLYING,
    IN_A_BLIND_DESCENT,
    IN_FLIGHT,
    IN_THE_FINAL_DESCENT,
    IN_THE_INITIAL_CLIMB,
    IN_THE_LANDING_APPROACH,
    IN_THE_STEADY_CLIMB,
    JUST_TOOK_OFF,
    NO_FLIGHT,
    NOW,
    get_refusing_rules,
    snapshot,
    tick_context,
    with_down_range,
)
from tests.type_alias_helpers import classes_in, one_case_per_class_in

from crazyflie_behavior.behaviors.landing import get_next_landing_request
from crazyflie_behavior.drone_commands import (
    HighLevelDescent,
    LevelSetpoint,
    MovementCommand,
    VelocitySetpoint,
)
from crazyflie_behavior.flight_state import (
    Cruise,
    FinalDescent,
    FlightPhase,
    FlightState,
    InitialClimb,
    LandingApproach,
    SteadyClimb,
    add_movement,
)
from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.safety.limits import DecisionTuning
from crazyflie_behavior.safety.requests import (
    ApproachFloorRequest,
    CommandRequest,
    DescendBlindRequest,
    DescendLevelRequest,
    FlightEndReason,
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
NO_FLOW = replace(HIGH, velocity_uncertainty=None)
CAME_DOWN_BY_ITSELF = snapshot(ARMED)
"""The drone status says not flying."""


def after_sending(
    flight_state: FlightState, command: MovementCommand, sent_for: FlightPhase, seconds_ago: float = 0.5
) -> FlightState:
    return add_movement(flight_state, command, sent_for, NOW - seconds_ago, TAKE_OFF_AND_LANDING_TUNING)


class LandingCase(NamedTuple):
    flight_state: FlightState
    snapshot: Snapshot
    step: type[LandingRequest] | None


LEVEL_DESCENT = LevelSetpoint(-0.3)
LEVEL = FinalDescent(is_level=True)
BACKUP_TIME_IS_UP = replace(IN_THE_LANDING_APPROACH, phase=LandingApproach(ends_at=NOW, brakes_until=NOW - 1.0))
STILL_BRAKING = replace(IN_THE_LANDING_APPROACH, phase=LandingApproach(ends_at=NOW + 1.0, brakes_until=NOW + 0.25))

LANDING_CASES: dict[type, list[LandingCase]] = {
    type(None): [
        LandingCase(NO_FLIGHT, snapshot(ARMED), StopMotorsRequest),
        LandingCase(FlightState(motor_stop_sent_at=NOW - 1.0), snapshot(ARMED), None),
        # Its take-off's send raised.
        LandingCase(JUST_TOOK_OFF, LOW, DescendLevelRequest),
        LandingCase(JUST_TOOK_OFF, HIGH, ApproachFloorRequest),
    ],
    # Never by an approach: that could tilt in the bad-flow zone.
    InitialClimb: [
        LandingCase(IN_THE_INITIAL_CLIMB, LOW, DescendLevelRequest),
        LandingCase(IN_THE_INITIAL_CLIMB, HIGH, DescendLevelRequest),
        LandingCase(IN_THE_INITIAL_CLIMB, NO_DISTANCE, DescendBlindRequest),
    ],
    SteadyClimb: [
        LandingCase(IN_THE_STEADY_CLIMB, HIGH, ApproachFloorRequest),
        LandingCase(IN_THE_STEADY_CLIMB, LOW, DescendLevelRequest),
        LandingCase(IN_THE_STEADY_CLIMB, NO_FLOW, ApproachFloorRequest),
        LandingCase(IN_THE_STEADY_CLIMB, NO_DISTANCE, DescendBlindRequest),
    ],
    Cruise: [
        LandingCase(IN_FLIGHT, HIGH, ApproachFloorRequest),
        LandingCase(IN_FLIGHT, LOW, DescendLevelRequest),
        LandingCase(IN_FLIGHT, NO_FLOW, ApproachFloorRequest),  # it always brakes first
        LandingCase(IN_FLIGHT, NO_DISTANCE, DescendBlindRequest),
        LandingCase(IN_FLIGHT, replace(HIGH, position_estimate=None), ApproachFloorRequest),
        LandingCase(IN_FLIGHT, CAME_DOWN_BY_ITSELF, StopMotorsRequest),
    ],
    LandingApproach: [
        LandingCase(IN_THE_LANDING_APPROACH, HIGH, ApproachFloorRequest),
        LandingCase(IN_THE_LANDING_APPROACH, LOW, DescendLevelRequest),
        LandingCase(IN_THE_LANDING_APPROACH, NO_FLOW, DescendLevelRequest),
        LandingCase(IN_THE_LANDING_APPROACH, NO_DISTANCE, DescendBlindRequest),
        LandingCase(BACKUP_TIME_IS_UP, HIGH, DescendLevelRequest),
        # Braking goes on without flow, but never too low or without a distance.
        LandingCase(STILL_BRAKING, NO_FLOW, ApproachFloorRequest),
        LandingCase(STILL_BRAKING, LOW, DescendLevelRequest),
        LandingCase(STILL_BRAKING, NO_DISTANCE, DescendBlindRequest),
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
LAST_SEEN_AT_1_M = replace(
    BACKUP_TIME_IS_UP,
    was_taken_over=False,
    down_window_started_at=NOW,
    current_highest_down_distance=1.0,
    last_down_distance_at=NOW,
)


@pytest.mark.parametrize(
    ("flight_state", "tick_snapshot", "expected"),
    [
        (IN_FLIGHT, HIGH, ApproachFloorRequest(VelocitySetpoint(Vector3(0.0, 0.0, -0.0625), 0.0))),
        (IN_THE_LANDING_APPROACH, LOW, DescendLevelRequest(LevelSetpoint(-0.25))),
        # The time limit from the height it was last seen at, or from 4 m: at 1/4 m/s, and 2 s more.
        (LAST_SEEN_AT_1_M, NO_DISTANCE, DescendBlindRequest(HighLevelDescent(1.5, 6.0))),
        (BACKUP_TIME_IS_UP, NO_DISTANCE, DescendBlindRequest(HighLevelDescent(4.5, 18.0))),
    ],
    ids=["approach", "level descent", "blind descent from 1 m", "blind descent from an unknown height"],
)
def test_each_step_of_a_landing_has_its_command(
    flight_state: FlightState, tick_snapshot: Snapshot, expected: LandingRequest
) -> None:
    assert get_next_landing_request(tick_context(tick_snapshot, flight_state, ALL_DIFFERENT)) == expected


@pytest.mark.parametrize("tuning", [DECISION_TUNING, ALL_DIFFERENT], ids=["default tuning", "all different"])
def test_every_step_of_a_landing_passes_the_safety_rules(tuning: DecisionTuning) -> None:
    """A refused step of the failsafe landing is an error, and the last-resort landing may be all that's left. So what
    `get_next_landing_request` makes and what the rules allow must not drift apart."""
    judged: list[CommandRequest] = []
    for case in [case for cases in LANDING_CASES.values() for case in cases]:
        tick = tick_context(case.snapshot, case.flight_state, tuning)
        step = get_next_landing_request(tick)
        if step is not None:
            judged.append(step)
            assert get_refusing_rules(judge(step, tick, FlightEndReason.PRE_CHECK_FAILED)) == [], step

    assert {type(step) for step in judged} == classes_in(LandingRequest)
