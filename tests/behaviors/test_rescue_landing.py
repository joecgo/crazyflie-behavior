"""The rescue landing behavior (ADR-0038), with hand-built snapshots and a stand-in for the safety rules."""

from dataclasses import replace
from typing import Any

import pytest
from tests.behaviors.behavior_test_helpers import ARMED, FLYING, BehaviorRunner, snapshot
from tests.default_tuning import RESCUE_LANDING_TUNING
from tests.limit_test_helpers import limit_cases_in_seconds

from crazyflie_behavior.behaviors.behavior import BehaviorStatus
from crazyflie_behavior.behaviors.rescue_landing import make_rescue_landing
from crazyflie_behavior.flight_state import make_taken_over_flight
from crazyflie_behavior.safety.requests import (
    ApproachFloorRequest,
    BrokenRule,
    DescendLevelRequest,
    SafetyRule,
    StopMotorsRequest,
)


def make_runner(refuse_with: BrokenRule | None = None) -> BehaviorRunner[Any]:
    """A rescue landing that took over a flight at 0 s."""
    return BehaviorRunner[Any](make_rescue_landing(RESCUE_LANDING_TUNING), refuse_with, make_taken_over_flight(0.0))


def test_it_starts_the_landing_on_its_first_tick_and_goes_on_while_the_drone_comes_down() -> None:
    runner = make_runner()

    # The clock's own zero is long ago: the time limit counts from the request.
    statuses = [runner.tick(snapshot(time, FLYING, height=0.5)) for time in (100.0, 100.05, 100.10)]

    assert statuses == [BehaviorStatus.RUNNING] * 3
    assert [type(request) for request in runner.requests] == [ApproachFloorRequest] * 3


def test_it_succeeds_once_the_motors_are_stopped_and_the_drone_no_longer_reports_flying() -> None:
    runner = make_runner()
    runner.tick(snapshot(0.0, FLYING))

    before_the_motor_stop = runner.tick(snapshot(0.25, ARMED))
    still_reported_flying = runner.tick(snapshot(0.5, FLYING))
    status = runner.tick(snapshot(0.75, ARMED))

    assert [type(request) for request in runner.requests] == [DescendLevelRequest, StopMotorsRequest]
    assert before_the_motor_stop is still_reported_flying is BehaviorStatus.RUNNING
    assert status is BehaviorStatus.SUCCEEDED
    assert runner.log_messages[-1].text.endswith("Done.")


def test_a_refused_landing_ends_it_with_an_error_naming_the_message() -> None:
    runner = make_runner(refuse_with=BrokenRule(SafetyRule.FLIGHT_OVER, "the flight is over"))

    status = runner.tick(snapshot(0.0, FLYING))

    assert status is BehaviorStatus.FAILED
    [descent] = runner.requests  # it doesn't ask again
    assert runner.errors == [f"Rescue landing failed: {descent} was refused: the flight is over"]


@pytest.mark.parametrize(
    ("time", "is_past_the_limit"), limit_cases_in_seconds(RESCUE_LANDING_TUNING.landing_time_limit)
)
def test_a_drone_that_keeps_reporting_flying_ends_it_after_the_time_limit(time: float, is_past_the_limit: bool) -> None:
    runner = make_runner()
    runner.tick(snapshot(0.0, FLYING))

    status = runner.tick(snapshot(time, FLYING))

    assert status is (BehaviorStatus.FAILED if is_past_the_limit else BehaviorStatus.RUNNING)
    assert any("still reports flying" in error for error in runner.errors) == is_past_the_limit


def test_a_tick_without_a_drone_status_is_a_bug_the_safety_pre_check_rules_out() -> None:
    no_status = replace(snapshot(0.0, FLYING), drone_status=None)

    with pytest.raises(RuntimeError, match="without a drone status"):
        make_runner().tick(no_status)
