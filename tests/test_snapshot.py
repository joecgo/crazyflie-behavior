import dataclasses
import math

import pytest

from crazyflie_behavior.snapshot import (
    RangeReading,
    RangeReadings,
    RangeStatus,
    Snapshot,
    Stamped,
)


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
