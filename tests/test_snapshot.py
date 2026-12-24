import dataclasses
import math

import pytest
from tests.limit_test_helpers import limit_cases_in_seconds

from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.snapshot import (
    DroneStatus,
    RangeReading,
    RangeReadings,
    RangeStatus,
    Snapshot,
    Stamped,
    TelemetryValue,
    is_value_usable,
)

AGE_LIMIT = 0.25
"""Seconds: the age limit `is_value_usable` is tested with."""


def test_a_stamped_value_knows_its_age() -> None:
    stamped = Stamped(value=1.25, arrival_time=10.0, drone_time=3.0)

    assert stamped.compute_age(now=10.5) == pytest.approx(0.5)


@pytest.mark.parametrize(
    ("time", "is_stale"),
    [(10.1, False), (10.25, False), (math.nextafter(10.25, math.inf), True), (math.nan, True)],
    ids=["under its limit", "at its limit", "just past its limit", "a NaN age"],
)
def test_a_stamped_value_is_stale_past_its_age_limit_or_with_a_nan_age(time: float, is_stale: bool) -> None:
    # Still fresh at exactly its age limit (ADR-0081). 10.25 - 10.0 is exact in binary, so the limit is too.
    stamped = Stamped(value=1.25, arrival_time=10.0, drone_time=3.0)

    assert stamped.is_stale(time, stale_after=0.25) is is_stale


@pytest.mark.parametrize(("time", "is_too_old"), limit_cases_in_seconds(AGE_LIMIT))
@pytest.mark.parametrize(
    ("value", "is_finite"),
    [
        pytest.param(None, False, id="missing"),
        pytest.param(1.25, True, id="a number"),
        pytest.param(math.nan, False, id="NaN"),
        pytest.param(math.inf, False, id="infinity"),
        pytest.param(-math.inf, False, id="minus infinity"),
        pytest.param(Vector3(1.0, 2.0, 3.0), True, id="a vector"),
        pytest.param(Vector3(math.nan, 2.0, 3.0), False, id="a vector with a NaN x"),
        pytest.param(Vector3(1.0, math.inf, 3.0), False, id="a vector with an infinite y"),
        pytest.param(Vector3(1.0, 2.0, -math.inf), False, id="a vector with an infinite z"),
        pytest.param(RangeReading.at_distance(0.4), True, id="a range distance"),
        pytest.param(RangeReading.at_distance(math.nan), False, id="a NaN range distance"),
        pytest.param(RangeReading.at_distance(math.inf), False, id="an infinite range distance"),
        pytest.param(RangeReading.out_of_range(), True, id="out of range"),
        pytest.param(RangeReading.invalid(), True, id="an invalid range reading"),
        pytest.param(
            DroneStatus(
                is_armed=False, is_flying=False, is_crashed=False, is_tumbled=False, can_arm=False, is_locked=False
            ),
            True,
            id="a drone status",
        ),
    ],
)
def test_a_value_is_usable_unless_it_is_missing_stale_or_not_finite(
    value: TelemetryValue | None, is_finite: bool, time: float, is_too_old: bool
) -> None:
    # Each value arrived at 0.0, so its age is exactly `time`.
    stamped = None if value is None else Stamped(value, arrival_time=0.0, drone_time=None)

    assert is_value_usable(stamped, time, AGE_LIMIT) is (is_finite and not is_too_old)


def test_a_range_reading_has_one_of_three_statuses() -> None:
    assert RangeReading.at_distance(0.4) == RangeReading(RangeStatus.DISTANCE, 0.4)
    assert RangeReading.out_of_range().status is RangeStatus.OUT_OF_RANGE
    assert RangeReading.invalid().status is RangeStatus.INVALID


def test_only_distance_readings_carry_a_distance() -> None:
    with pytest.raises(ValueError, match="can't have distance"):
        RangeReading(RangeStatus.DISTANCE, None)
    with pytest.raises(ValueError, match="can't have distance"):
        RangeReading(RangeStatus.OUT_OF_RANGE, 2.0)


def test_distances_cannot_be_negative() -> None:
    with pytest.raises(ValueError, match="negative"):
        RangeReading.at_distance(-0.1)


def test_a_snapshot_cannot_be_modified() -> None:
    no_ranges = RangeReadings(None, None, None, None, None, None)
    snapshot = Snapshot(
        time=1.0,
        dt=0.05,
        position_estimate=None,
        velocity_estimate=None,
        velocity_uncertainty=None,
        range_readings=no_ranges,
        battery_voltage=None,
        previous_battery_voltage=None,
        drone_status=None,
        is_in_initial_climb=False,
        may_be_flying=False,
    )
    field_name = "dt"

    with pytest.raises(dataclasses.FrozenInstanceError):
        setattr(snapshot, field_name, 1.0)
