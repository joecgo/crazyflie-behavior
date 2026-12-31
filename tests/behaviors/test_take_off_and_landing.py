"""Which step a climb and a landing ask for, in each flight phase, and what a field test's behavior does with a take-off
that goes wrong. The failsafe landing is `land` too."""

from dataclasses import replace
from typing import Any, NamedTuple

import pytest
from tests.behaviors.behavior_test_helpers import BehaviorRunner
from tests.behaviors.behavior_test_helpers import snapshot as snapshot_at
from tests.default_tuning import FAILSAFE_TEST_TUNING, HOVER_TEST_TUNING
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
    ON_THE_FLOOR,
    snapshot,
    tick_context,
    with_down_range,
)
from tests.type_alias_helpers import one_case_per_class_in

from crazyflie_behavior.behaviors.behavior import Behavior, BehaviorStatus
from crazyflie_behavior.behaviors.failsafe_test import FailsafeTest
from crazyflie_behavior.behaviors.hover_test import HoverTest
from crazyflie_behavior.behaviors.take_off_and_landing import land, take_off
from crazyflie_behavior.drone_commands import HighLevelMove, LevelSetpoint, MovementCommand, StopMotors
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
    SentMovement,
)
from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.safety.requests import (
    ApproachFloor,
    ClimbLevel,
    ClimbRequest,
    ClimbTo,
    DescendBlind,
    DescendLevel,
    HoverBeforeLanding,
    LandingRequest,
    TakeOff,
)
from crazyflie_behavior.snapshot import RangeReading, Snapshot

HEIGHT = 0.75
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


class TakeOffCase(NamedTuple):
    flight_state: FlightState
    snapshot: Snapshot
    step: ClimbRequest | PhaseEndReason | None


TAKE_OFF_CASES: dict[type, list[TakeOffCase]] = {
    type(None): [
        TakeOffCase(NO_FLIGHT, snapshot(ARMED), TakeOff(HEIGHT)),
        # Its take-off's send raised: it may be on its way up.
        TakeOffCase(JUST_TOOK_OFF, snapshot(ARMED), None),
    ],
    InitialClimb: [
        TakeOffCase(IN_THE_INITIAL_CLIMB, LOW, ClimbLevel()),
        TakeOffCase(IN_THE_INITIAL_CLIMB, HIGH, ClimbTo(HEIGHT)),
        TakeOffCase(IN_THE_INITIAL_CLIMB, replace(HIGH, velocity_uncertainty=None), PhaseEndReason.CLIMB_WITHOUT_FLOW),
        TakeOffCase(
            replace(IN_THE_INITIAL_CLIMB, flight_started_at=NOW - 60.0), LOW, PhaseEndReason.CLIMB_TIME_LIMIT_UP
        ),
    ],
    HighLevelClimb: [TakeOffCase(IN_THE_HIGH_LEVEL_CLIMB, HIGH, None)],
    Cruise: [
        TakeOffCase(IN_FLIGHT, HIGH, None),
        TakeOffCase(IN_FLIGHT, CAME_DOWN_BY_ITSELF, TakeOff(HEIGHT)),
    ],
    LandingHover: [TakeOffCase(IN_THE_LANDING_HOVER, HIGH, None)],
    LandingApproach: [TakeOffCase(IN_THE_LANDING_APPROACH, HIGH, None)],
    FinalDescent: [TakeOffCase(IN_THE_FINAL_DESCENT, LOW, None)],
}


@pytest.mark.parametrize("phase_type", one_case_per_class_in(FlightPhase))
def test_a_take_off_asks_for_the_step_its_phase_needs(phase_type: type) -> None:
    for case in TAKE_OFF_CASES[phase_type]:
        assert take_off(tick_context(case.snapshot, case.flight_state), HEIGHT) == case.step


class LandingCase(NamedTuple):
    flight_state: FlightState
    snapshot: Snapshot
    step: LandingRequest | None


MOVE = HighLevelMove(Vector3(1.0, 1.0, 0.5), duration=2.0)
LEVEL_DESCENT = LevelSetpoint(-0.3)
LEVEL = FinalDescent(is_level=True)
HOVER_IS_DONE = replace(IN_THE_LANDING_HOVER, phase=LandingHover(ends_at=NOW))
BACKUP_TIME_IS_UP = replace(IN_THE_LANDING_APPROACH, phase=LandingApproach(ends_at=NOW))

LANDING_CASES: dict[type, list[LandingCase]] = {
    type(None): [
        LandingCase(NO_FLIGHT, snapshot(ARMED), StopMotors()),
        LandingCase(FlightState(motor_stop_sent_at=NOW - 1.0), snapshot(ARMED), None),
        # Its take-off's send raised.
        LandingCase(JUST_TOOK_OFF, LOW, DescendLevel()),
        LandingCase(JUST_TOOK_OFF, HIGH, ApproachFloor()),
    ],
    # Never by a move: that could tilt in the bad-flow zone.
    InitialClimb: [
        LandingCase(IN_THE_INITIAL_CLIMB, LOW, DescendLevel()),
        LandingCase(IN_THE_INITIAL_CLIMB, HIGH, DescendLevel()),
        LandingCase(IN_THE_INITIAL_CLIMB, NO_DISTANCE, DescendBlind()),
    ],
    HighLevelClimb: [
        LandingCase(IN_THE_HIGH_LEVEL_CLIMB, HIGH, ApproachFloor()),
        LandingCase(IN_THE_HIGH_LEVEL_CLIMB, LOW, DescendLevel()),
    ],
    Cruise: [
        LandingCase(IN_FLIGHT, HIGH, ApproachFloor()),
        LandingCase(IN_FLIGHT, LOW, DescendLevel()),
        LandingCase(IN_FLIGHT, NO_DISTANCE, ApproachFloor()),
        LandingCase(IN_FLIGHT, CAME_DOWN_BY_ITSELF, StopMotors()),
        LandingCase(after_sending(IN_FLIGHT, MOVE, Cruise()), HIGH, HoverBeforeLanding()),
        LandingCase(after_sending(IN_FLIGHT, MOVE, Cruise()), LOW, DescendLevel()),
        LandingCase(after_sending(IN_FLIGHT, MOVE, Cruise(), seconds_ago=MOVE.duration), HIGH, ApproachFloor()),
    ],
    LandingHover: [
        LandingCase(IN_THE_LANDING_HOVER, HIGH, None),
        LandingCase(HOVER_IS_DONE, HIGH, ApproachFloor()),
        LandingCase(HOVER_IS_DONE, LOW, DescendLevel()),
        # A descent's send raised after it went out: its setpoint stream must be fed, or the motors cut out.
        LandingCase(after_sending(IN_THE_LANDING_HOVER, LEVEL_DESCENT, LEVEL), HIGH, DescendLevel()),
    ],
    LandingApproach: [
        LandingCase(IN_THE_LANDING_APPROACH, HIGH, None),
        LandingCase(IN_THE_LANDING_APPROACH, NO_DISTANCE, None),
        LandingCase(IN_THE_LANDING_APPROACH, LOW, DescendLevel()),
        LandingCase(BACKUP_TIME_IS_UP, HIGH, DescendLevel()),
        LandingCase(BACKUP_TIME_IS_UP, NO_DISTANCE, DescendBlind()),
        LandingCase(after_sending(IN_THE_LANDING_APPROACH, LEVEL_DESCENT, LEVEL), HIGH, DescendLevel()),
    ],
    FinalDescent: [
        LandingCase(IN_THE_FINAL_DESCENT, LOW, DescendLevel()),
        LandingCase(IN_THE_FINAL_DESCENT, NO_DISTANCE, DescendLevel()),
        LandingCase(IN_A_BLIND_DESCENT, NO_DISTANCE, None),
        LandingCase(after_sending(IN_A_BLIND_DESCENT, LEVEL_DESCENT, LEVEL), NO_DISTANCE, DescendLevel()),
        # Out of time, and by touchdown.
        LandingCase(after_sending(IN_THE_FINAL_DESCENT, LEVEL_DESCENT, LEVEL, seconds_ago=60.0), LOW, StopMotors()),
        LandingCase(
            replace(after_sending(IN_THE_FINAL_DESCENT, LEVEL_DESCENT, LEVEL), down_range_low_since=NOW - 0.5),
            LOW,
            StopMotors(),
        ),
    ],
}


@pytest.mark.parametrize("phase_type", one_case_per_class_in(FlightPhase))
def test_a_landing_asks_for_the_step_its_phase_needs(phase_type: type) -> None:
    for case in LANDING_CASES[phase_type]:
        assert land(tick_context(case.snapshot, case.flight_state)) == case.step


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
    assert [request for request in runner.requests if isinstance(request, TakeOff)] == [TakeOff(0.5)]
    [error] = runner.errors
    assert error.endswith(f" failed: {reason}")
