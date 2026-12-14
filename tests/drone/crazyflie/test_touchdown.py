import math
from dataclasses import replace

import pytest
from tests.default_tuning import READING_LIMITS, TAKE_OFF_AND_LANDING_TUNING

from crazyflie_behavior.drone.crazyflie.touchdown import (
    TouchdownDetector,
    compute_final_descent_deadline,
    get_fresh_down_distance,
)
from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.snapshot import RangeReading, RangeReadings, Snapshot, Stamped

NOW = 100.0
FRESH = NOW - 0.05
STALE = NOW - READING_LIMITS.stale_after - 0.01


def snapshot_with(
    down: RangeReading | None = None,
    down_arrived: float = FRESH,
    height: float | None = None,
    height_arrived: float = FRESH,
    time: float = NOW,
) -> Snapshot:
    return Snapshot(
        time=time,
        dt=0.05,
        position_estimate=(None if height is None else Stamped(Vector3(0.0, 0.0, height), height_arrived, None)),
        velocity_estimate=None,
        velocity_uncertainty=None,
        range_readings=RangeReadings(
            front=None,
            back=None,
            left=None,
            right=None,
            up=None,
            down=None if down is None else Stamped(down, down_arrived, None),
        ),
        battery_voltage=None,
        previous_battery_voltage=None,
        drone_status=None,
        is_in_initial_climb=False,
        may_be_flying=False,
    )


def snapshot_at(time: float) -> Snapshot:
    """A snapshot taken at `time`, with no readings."""
    return snapshot_with(time=time)


def low_reading_at(time: float) -> Snapshot:
    """A snapshot taken at `time`, with a low down range that arrived then."""
    return snapshot_with(down=RangeReading.at_distance(0.02), down_arrived=time, time=time)


def down_reading_at(distance: float, time: float) -> Snapshot:
    """A snapshot taken at `time`, with a down range that arrived then."""
    return snapshot_with(down=RangeReading.at_distance(distance), down_arrived=time, time=time)


def test_a_fresh_distance_is_read() -> None:
    reading = get_fresh_down_distance(snapshot_with(down=RangeReading.at_distance(0.6)), READING_LIMITS)

    assert reading is not None
    assert reading.value == 0.6


def test_a_distance_at_its_age_limit_is_still_fresh() -> None:
    # Touchdown's age limit is READING_LIMITS.stale_after, like every other reading's (ADR-0081).
    snapshot = snapshot_with(down=RangeReading.at_distance(0.6), down_arrived=NOW - READING_LIMITS.stale_after)

    assert get_fresh_down_distance(snapshot, READING_LIMITS) is not None


@pytest.mark.parametrize(
    "snapshot",
    [
        snapshot_with(),
        snapshot_with(down=RangeReading.invalid()),
        snapshot_with(down=RangeReading.out_of_range()),
        snapshot_with(down=RangeReading.at_distance(0.02), down_arrived=STALE),
        snapshot_with(down=RangeReading.at_distance(math.nan)),
        snapshot_with(down=RangeReading.at_distance(math.inf)),
    ],
    ids=["missing", "invalid", "out of range", "stale", "NaN", "infinite"],
)
def test_anything_but_a_fresh_distance_is_no_reading(snapshot: Snapshot) -> None:
    assert get_fresh_down_distance(snapshot, READING_LIMITS) is None


def test_one_low_reading_does_not_confirm_touchdown() -> None:
    detector = TouchdownDetector(READING_LIMITS, TAKE_OFF_AND_LANDING_TUNING)

    detector.observe(snapshot_with(down=RangeReading.at_distance(0.02)))

    assert not detector.is_touchdown_confirmed(snapshot_at(NOW))


def test_a_down_range_that_stays_low_confirms_touchdown() -> None:
    detector = TouchdownDetector(READING_LIMITS, TAKE_OFF_AND_LANDING_TUNING)
    detector.observe(low_reading_at(NOW))
    later = NOW + TAKE_OFF_AND_LANDING_TUNING.touchdown_hold + 0.01

    detector.observe(low_reading_at(later))

    assert detector.is_touchdown_confirmed(snapshot_at(later))


# The limit tests below are timed from 0.0, so each subtraction comes out exact.


def test_touchdown_is_confirmed_at_exactly_the_hold() -> None:
    detector = TouchdownDetector(READING_LIMITS, TAKE_OFF_AND_LANDING_TUNING)
    detector.observe(low_reading_at(0.0))

    detector.observe(low_reading_at(TAKE_OFF_AND_LANDING_TUNING.touchdown_hold))

    assert detector.is_touchdown_confirmed(snapshot_at(TAKE_OFF_AND_LANDING_TUNING.touchdown_hold))


def test_touchdown_is_not_confirmed_just_before_the_hold() -> None:
    detector = TouchdownDetector(READING_LIMITS, TAKE_OFF_AND_LANDING_TUNING)
    detector.observe(low_reading_at(0.0))
    just_before = TAKE_OFF_AND_LANDING_TUNING.touchdown_hold - 0.01

    detector.observe(low_reading_at(just_before))

    assert not detector.is_touchdown_confirmed(snapshot_at(just_before))


def test_a_down_range_of_exactly_the_touchdown_down_range_is_low() -> None:
    detector = TouchdownDetector(READING_LIMITS, TAKE_OFF_AND_LANDING_TUNING)
    detector.observe(down_reading_at(READING_LIMITS.touchdown_down_range, 0.0))

    detector.observe(down_reading_at(READING_LIMITS.touchdown_down_range, TAKE_OFF_AND_LANDING_TUNING.touchdown_hold))

    assert detector.is_touchdown_confirmed(snapshot_at(TAKE_OFF_AND_LANDING_TUNING.touchdown_hold))


def test_a_down_range_1_mm_over_the_touchdown_down_range_is_high() -> None:
    detector = TouchdownDetector(READING_LIMITS, TAKE_OFF_AND_LANDING_TUNING)
    detector.observe(down_reading_at(READING_LIMITS.touchdown_down_range + 0.001, 0.0))

    detector.observe(
        down_reading_at(READING_LIMITS.touchdown_down_range + 0.001, TAKE_OFF_AND_LANDING_TUNING.touchdown_hold)
    )

    assert not detector.is_touchdown_confirmed(snapshot_at(TAKE_OFF_AND_LANDING_TUNING.touchdown_hold))


@pytest.mark.parametrize(
    "interruption",
    [RangeReading.at_distance(0.6), RangeReading.invalid(), RangeReading.out_of_range()],
    ids=["high", "invalid", "out of range"],
)
def test_any_other_reading_restarts_the_hold(interruption: RangeReading) -> None:
    detector = TouchdownDetector(READING_LIMITS, TAKE_OFF_AND_LANDING_TUNING)
    detector.observe(low_reading_at(NOW))
    middle = NOW + TAKE_OFF_AND_LANDING_TUNING.touchdown_hold / 2
    detector.observe(snapshot_with(down=interruption, down_arrived=middle, time=middle))
    later = NOW + TAKE_OFF_AND_LANDING_TUNING.touchdown_hold + 0.01

    detector.observe(low_reading_at(later))

    assert not detector.is_touchdown_confirmed(snapshot_at(later))


def test_a_height_estimate_alone_never_confirms() -> None:
    # ADR-0019: the height estimate comes mostly from the down sensor, so it
    # can't stand in when the sensor fails.
    detector = TouchdownDetector(READING_LIMITS, TAKE_OFF_AND_LANDING_TUNING)
    for step in range(20):
        time = NOW + step * 0.05
        detector.observe(snapshot_with(down=RangeReading.invalid(), height=0.0, height_arrived=time, time=time))

    assert not detector.is_touchdown_confirmed(snapshot_at(NOW + 1.0))


def test_the_highest_recent_distance_ignores_short_outliers() -> None:
    detector = TouchdownDetector(READING_LIMITS, TAKE_OFF_AND_LANDING_TUNING)
    for time, distance in [(NOW, 0.9), (NOW + 0.05, 0.1), (NOW + 0.1, 0.85)]:
        detector.observe(down_reading_at(distance, time))

    assert detector.compute_highest_recent_distance() == 0.9


def test_old_readings_leave_the_recent_window() -> None:
    detector = TouchdownDetector(READING_LIMITS, TAKE_OFF_AND_LANDING_TUNING)
    detector.observe(down_reading_at(0.9, NOW))
    later = NOW + TAKE_OFF_AND_LANDING_TUNING.recent_down_range_window + 0.1

    detector.observe(down_reading_at(0.3, later))

    assert detector.compute_highest_recent_distance() == 0.3


def test_a_reading_exactly_the_recent_window_old_is_kept() -> None:
    detector = TouchdownDetector(READING_LIMITS, TAKE_OFF_AND_LANDING_TUNING)
    detector.observe(down_reading_at(0.9, 0.0))

    detector.observe(down_reading_at(0.3, TAKE_OFF_AND_LANDING_TUNING.recent_down_range_window))

    assert detector.compute_highest_recent_distance() == 0.9


def test_a_reading_just_older_than_the_recent_window_is_dropped() -> None:
    detector = TouchdownDetector(READING_LIMITS, TAKE_OFF_AND_LANDING_TUNING)
    detector.observe(down_reading_at(0.9, 0.0))
    just_after = TAKE_OFF_AND_LANDING_TUNING.recent_down_range_window + 0.01

    detector.observe(down_reading_at(0.3, just_after))

    assert detector.compute_highest_recent_distance() == 0.3


def test_no_readings_means_no_recent_distance() -> None:
    assert TouchdownDetector(READING_LIMITS, TAKE_OFF_AND_LANDING_TUNING).compute_highest_recent_distance() is None


def test_the_final_descent_deadline_comes_from_the_recent_distance_at_the_descent_speed() -> None:
    expected = NOW + 0.6 / 0.25 + TAKE_OFF_AND_LANDING_TUNING.final_descent_time_margin

    assert compute_final_descent_deadline(
        NOW, 0.6, replace(TAKE_OFF_AND_LANDING_TUNING, final_descent_speed=0.25)
    ) == pytest.approx(expected)


def test_without_a_recent_distance_the_deadline_assumes_the_highest_height() -> None:
    expected = (
        NOW
        + TAKE_OFF_AND_LANDING_TUNING.height_if_unknown / TAKE_OFF_AND_LANDING_TUNING.final_descent_speed
        + TAKE_OFF_AND_LANDING_TUNING.final_descent_time_margin
    )

    assert compute_final_descent_deadline(NOW, None, TAKE_OFF_AND_LANDING_TUNING) == pytest.approx(expected)
