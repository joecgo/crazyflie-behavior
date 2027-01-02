"""The failsafe test (ADR-0041), with hand-built snapshots and a stand-in for the safety rules."""

from dataclasses import replace
from typing import Any

import pytest
from tests.behaviors.behavior_test_helpers import ARMED, FLYING, ON_THE_FLOOR, BehaviorRunner, snapshot
from tests.default_tuning import FAILSAFE_TEST_TUNING

from crazyflie_behavior.behaviors.behavior import BehaviorStatus
from crazyflie_behavior.behaviors.failsafe_test import make_failsafe_test
from crazyflie_behavior.drone_commands import HighLevelMove
from crazyflie_behavior.safety.requests import (
    ArmRequest,
    BrokenRule,
    ClimbSteadyRequest,
    ClimbToRequest,
    SafetyRule,
    TakeOffRequest,
)

HEIGHT = 0.75
"""Meters: a take-off height other than the default, so a test that ignores its setting fails."""
FAILSAFE_TEST = make_failsafe_test(replace(FAILSAFE_TEST_TUNING, take_off_height=HEIGHT))
WHOLE_TAKE_OFF = [ArmRequest, TakeOffRequest, ClimbSteadyRequest, ClimbToRequest]


def get_steps(runner: BehaviorRunner[Any]) -> list[type]:
    return [type(request) for request in runner.requests]


def test_it_arms_takes_off_to_the_height_and_hovers() -> None:
    runner = BehaviorRunner(FAILSAFE_TEST)

    statuses = [
        runner.tick(snapshot(0.0, ON_THE_FLOOR)),
        runner.tick(snapshot(0.25, ARMED)),
        runner.tick(snapshot(0.5, FLYING, 0.2)),  # the end of the initial climb
        runner.tick(snapshot(0.75, FLYING, 0.6)),  # the end of the steady climb
        runner.tick(snapshot(1.0, FLYING, HEIGHT)),
    ]

    assert get_steps(runner) == WHOLE_TAKE_OFF
    _, take_off, steady_climb, last_move = runner.requests
    assert isinstance(take_off, TakeOffRequest)
    assert isinstance(steady_climb, ClimbSteadyRequest)
    assert isinstance(last_move, ClimbToRequest)
    assert isinstance(last_move.command, HighLevelMove)
    assert take_off.height == steady_climb.height == last_move.command.position.z == HEIGHT
    assert statuses == [BehaviorStatus.RUNNING] * 5


# --- When the fault never takes effect -------------------------------------------------


def tick_until_hovering() -> BehaviorRunner[Any]:
    """A failsafe test that armed at -0.5 s, took off at -0.25 s and hovers since 0 s.

    The hover is timed from 0.0, so its deadline is exactly the time limit.
    """
    runner = BehaviorRunner[Any](FAILSAFE_TEST)
    runner.tick(snapshot(-0.5, ON_THE_FLOOR))
    runner.tick(snapshot(-0.25, ARMED))
    runner.tick(snapshot(-0.125, FLYING, HEIGHT))  # the end of the initial climb
    runner.tick(snapshot(0.0, FLYING, HEIGHT))
    runner.requests.clear()
    return runner


def test_hovering_never_ends_by_itself_up_to_and_at_the_time_limit() -> None:
    """The failsafe ends the flight: the tick step skips the behavior from then on (ADR-0026)."""
    runner = tick_until_hovering()

    status = runner.tick(snapshot(FAILSAFE_TEST_TUNING.hover_time_limit, FLYING, HEIGHT))

    assert status is BehaviorStatus.RUNNING
    assert runner.requests == []


def test_a_fault_that_never_takes_effect_fails_the_test_at_once() -> None:
    # The flight end then lands the drone normally (ADR-0122).
    runner = tick_until_hovering()

    status = runner.tick(snapshot(FAILSAFE_TEST_TUNING.hover_time_limit + 0.01, FLYING, HEIGHT))

    assert status is BehaviorStatus.FAILED
    assert runner.requests == []
    assert runner.errors == ["Failsafe test failed: the failsafe didn't land the drone within 10 s of hovering"]


# --- Failures (ADR-0033: it stops at its first refused request) -------------------------


def test_a_refused_request_ends_the_test_with_an_error_naming_the_message() -> None:
    runner = BehaviorRunner(
        FAILSAFE_TEST, refuse_with=BrokenRule(SafetyRule.ALREADY_FLYING, "the drone is already flying")
    )

    status = runner.tick(snapshot(0.0, FLYING, HEIGHT))

    assert status is BehaviorStatus.FAILED
    assert runner.errors == ["Failsafe test failed: ArmRequest(command=Arm()) was refused: the drone is already flying"]


def test_arming_may_take_up_to_and_exactly_the_time_limit() -> None:
    runner = BehaviorRunner(FAILSAFE_TEST)
    runner.tick(snapshot(0.0, ON_THE_FLOOR))

    status = runner.tick(snapshot(FAILSAFE_TEST_TUNING.arm_time_limit, ON_THE_FLOOR))

    assert status is BehaviorStatus.RUNNING


def test_the_take_off_may_take_up_to_and_exactly_the_time_limit() -> None:
    runner = BehaviorRunner(FAILSAFE_TEST)
    runner.tick(snapshot(-0.25, ON_THE_FLOOR))
    runner.tick(snapshot(0.0, ARMED))  # the take-off starts at 0 s, so the limit is exact
    runner.tick(snapshot(0.25, FLYING, 0.2))  # the end of the initial climb
    runner.tick(snapshot(0.5, FLYING, 0.6))  # the end of the steady climb

    status = runner.tick(snapshot(FAILSAFE_TEST_TUNING.take_off_time_limit, FLYING, 0.6))

    assert status is BehaviorStatus.RUNNING
    assert get_steps(runner) == WHOLE_TAKE_OFF  # no landing


def test_arming_too_slowly_ends_the_test_at_once() -> None:
    runner = BehaviorRunner(FAILSAFE_TEST)
    runner.tick(snapshot(0.0, ON_THE_FLOOR))

    status = runner.tick(snapshot(FAILSAFE_TEST_TUNING.arm_time_limit + 0.1, ON_THE_FLOOR))

    assert status is BehaviorStatus.FAILED
    assert runner.requests == [ArmRequest()]  # nothing flies, so no landing
    assert runner.errors == ["Failsafe test failed: the drone didn't report armed within 2 s"]


def test_a_take_off_that_doesnt_reach_the_height_fails_the_test_at_once() -> None:
    runner = BehaviorRunner(FAILSAFE_TEST)
    runner.tick(snapshot(0.0, ON_THE_FLOOR))
    runner.tick(snapshot(0.25, ARMED))
    runner.tick(snapshot(0.5, FLYING, 0.2))  # the end of the initial climb
    runner.tick(snapshot(0.75, FLYING, 0.6))  # the end of the steady climb

    status = runner.tick(snapshot(0.25 + FAILSAFE_TEST_TUNING.take_off_time_limit + 0.1, FLYING, 0.6))

    assert status is BehaviorStatus.FAILED
    assert get_steps(runner) == WHOLE_TAKE_OFF
    assert runner.errors == ["Failsafe test failed: not at 0.75 m after 5 s (at 0.60 m)"]


def test_a_tick_without_a_drone_status_or_position_is_a_bug_the_safety_pre_check_rules_out() -> None:
    no_status = replace(snapshot(0.0, ON_THE_FLOOR), drone_status=None)

    with pytest.raises(RuntimeError, match="without a drone status or position"):
        BehaviorRunner(FAILSAFE_TEST).tick(no_status)
