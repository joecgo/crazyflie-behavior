"""The rescue landing behavior (ADR-0038), with hand-built snapshots and a stand-in for the safety layer."""

import logging
from dataclasses import replace

import pytest
from tests.default_tuning import RESCUE_LANDING_TUNING
from tests.limit_test_helpers import limit_cases_in_seconds

from crazyflie_behavior.behaviors.behavior import BehaviorStatus
from crazyflie_behavior.behaviors.rescue_landing import RescueLanding
from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.safety.requests import (
    Approved,
    BrokenRule,
    CommandRequest,
    Land,
    Refused,
    SafetyRule,
    Verdict,
)
from crazyflie_behavior.snapshot import DroneStatus, RangeReading, RangeReadings, Snapshot, Stamped

ON_THE_FLOOR = DroneStatus(
    is_armed=True, is_flying=False, is_crashed=False, is_tumbled=False, can_arm=False, is_locked=False
)
FLYING = replace(ON_THE_FLOOR, is_flying=True)


class SafetyLayerStandIn:
    """Records every command request and approves it, unless told to refuse."""

    def __init__(self, refuse_with: BrokenRule | None = None) -> None:
        self.requests: list[CommandRequest] = []
        self._refuse_with = refuse_with

    def __call__(self, command_request: CommandRequest) -> Verdict:
        self.requests.append(command_request)
        if self._refuse_with is not None:
            return Refused((self._refuse_with,))
        return Approved()


def snapshot(time: float, status: DroneStatus) -> Snapshot:
    def fresh[T](value: T) -> Stamped[T]:
        return Stamped(value, arrival_time=time, drone_time=None)

    return Snapshot(
        time=time,
        dt=0.05,
        position_estimate=fresh(Vector3(0.0, 0.0, 0.4)),
        velocity_estimate=fresh(Vector3.ZERO),
        velocity_uncertainty=fresh(0.01),
        range_readings=RangeReadings(None, None, None, None, None, fresh(RangeReading.at_distance(0.4))),
        battery_voltage=fresh(4.0),
        previous_battery_voltage=None,
        drone_status=fresh(status),
    )


def test_it_requests_the_landing_once_then_waits_while_the_drone_reports_flying() -> None:
    safety_layer = SafetyLayerStandIn()
    rescue_landing = RescueLanding(RESCUE_LANDING_TUNING)

    statuses = [rescue_landing.tick(snapshot(time, FLYING), safety_layer) for time in (0.0, 0.05, 0.10)]

    assert statuses == [BehaviorStatus.RUNNING] * 3

    assert safety_layer.requests == [Land()]


def test_it_succeeds_once_the_drone_no_longer_reports_flying(caplog: pytest.LogCaptureFixture) -> None:
    safety_layer = SafetyLayerStandIn()
    rescue_landing = RescueLanding(RESCUE_LANDING_TUNING)
    rescue_landing.tick(snapshot(0.0, FLYING), safety_layer)

    with caplog.at_level(logging.INFO):
        status = rescue_landing.tick(snapshot(0.05, ON_THE_FLOOR), safety_layer)

    assert status is BehaviorStatus.SUCCEEDED
    assert "Done." in caplog.text


def test_a_refused_landing_ends_it_with_an_error_naming_the_message(caplog: pytest.LogCaptureFixture) -> None:
    safety_layer = SafetyLayerStandIn(refuse_with=BrokenRule(SafetyRule.FLIGHT_OVER, "the flight is over"))
    rescue_landing = RescueLanding(RESCUE_LANDING_TUNING)

    with caplog.at_level(logging.ERROR):
        status = rescue_landing.tick(snapshot(0.0, FLYING), safety_layer)

    assert status is BehaviorStatus.FAILED
    assert "Land() was refused: the flight is over" in caplog.text
    assert safety_layer.requests == [Land()]  # it doesn't ask again


@pytest.mark.parametrize(
    ("time", "is_past_the_limit"), limit_cases_in_seconds(RESCUE_LANDING_TUNING.landing_time_limit)
)
def test_a_drone_that_keeps_reporting_flying_ends_it_after_the_time_limit(
    time: float, is_past_the_limit: bool, caplog: pytest.LogCaptureFixture
) -> None:
    safety_layer = SafetyLayerStandIn()
    rescue_landing = RescueLanding(RESCUE_LANDING_TUNING)
    rescue_landing.tick(snapshot(0.0, FLYING), safety_layer)

    with caplog.at_level(logging.ERROR):
        status = rescue_landing.tick(snapshot(time, FLYING), safety_layer)

    assert status is (BehaviorStatus.FAILED if is_past_the_limit else BehaviorStatus.RUNNING)
    assert ("still reports flying" in caplog.text) == is_past_the_limit


def test_a_tick_without_a_drone_status_is_a_bug_the_safety_pre_check_rules_out() -> None:
    no_status = replace(snapshot(0.0, FLYING), drone_status=None)

    with pytest.raises(RuntimeError, match="without a drone status"):
        RescueLanding(RESCUE_LANDING_TUNING).tick(no_status, SafetyLayerStandIn())
