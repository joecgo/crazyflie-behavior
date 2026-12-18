"""How long a move-to mode move takes: the shortest duration inside the speed envelope (ADR-0123)."""

import math

import pytest
from tests.default_tuning import SAFETY_TUNING, TAKE_OFF_AND_LANDING_TUNING

from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.safety.move_envelope import get_move_peaks, pick_move_duration

MAX_SPEED = SAFETY_TUNING.move_max_speed
MAX_ACCELERATION = SAFETY_TUNING.move_max_acceleration
MIN_DURATION = TAKE_OFF_AND_LANDING_TUNING.min_move_duration
SHORTER = 0.002
"""Seconds: twice the picked duration's precision, so a duration this much shorter is under the shortest that
fits."""
MOVES = [
    pytest.param(Vector3(2.0, 0.0, 0.0), Vector3.ZERO, id="from rest, held by speed"),
    pytest.param(Vector3(0.0, 0.2, 0.0), Vector3.ZERO, id="from rest, held by acceleration"),
    pytest.param(Vector3(2.0, 2.0, 0.6), Vector3.ZERO, id="across the default flight box"),
    pytest.param(Vector3(1.0, 1.0, 0.0), Vector3(0.3, 0.0, 0.0), id="replacing a move, sideways"),
    pytest.param(Vector3(-1.0, 0.0, 0.0), Vector3(0.4, 0.0, 0.0), id="replacing a move, turning back"),
]


def pick(distance: Vector3, start_velocity: Vector3, asked_duration: float | None = None) -> float:
    return pick_move_duration(
        distance,
        start_velocity,
        max_speed=MAX_SPEED,
        max_acceleration=MAX_ACCELERATION,
        min_duration=MIN_DURATION,
        asked_duration=asked_duration,
    )


def is_inside_the_envelope(distance: Vector3, start_velocity: Vector3, duration: float) -> bool:
    peak_speed, peak_acceleration = get_move_peaks(distance, start_velocity, duration)
    start_speed = math.hypot(start_velocity.x, start_velocity.y, start_velocity.z)
    return peak_speed <= max(MAX_SPEED, start_speed) and peak_acceleration <= MAX_ACCELERATION


def test_a_move_from_rest_peaks_at_the_firmwares_factors() -> None:
    # 2.19 times the average speed and 7.51 times distance over duration squared (ADR-0123).
    peak_speed, peak_acceleration = get_move_peaks(Vector3(1.0, 0.0, 0.0), Vector3.ZERO, 1.0)

    assert peak_speed == pytest.approx(2.1875, abs=1e-6)
    assert peak_acceleration == pytest.approx(7.513, abs=1e-3)


@pytest.mark.parametrize(("distance", "start_velocity"), MOVES)
def test_the_picked_duration_is_inside_the_envelope_and_a_shorter_one_is_not(
    distance: Vector3, start_velocity: Vector3
) -> None:
    duration = pick(distance, start_velocity)

    assert is_inside_the_envelope(distance, start_velocity, duration)
    assert not is_inside_the_envelope(distance, start_velocity, duration - SHORTER)


def test_a_long_move_from_rest_takes_the_speed_limits_duration() -> None:
    duration = pick(Vector3(2.0, 0.0, 0.0), Vector3.ZERO)

    assert duration == pytest.approx(2.1875 * 2.0 / MAX_SPEED, abs=SHORTER)


def test_a_short_move_from_rest_takes_the_acceleration_limits_duration() -> None:
    duration = pick(Vector3(0.0, 0.2, 0.0), Vector3.ZERO)

    assert duration == pytest.approx(math.sqrt(7.513 * 0.2 / MAX_ACCELERATION), abs=SHORTER)


def test_a_move_to_where_the_drone_already_is_at_rest_takes_the_minimum_duration() -> None:
    # A duration of 0 would make the adapter's move_to raise (ADR-0123).
    assert pick(Vector3.ZERO, Vector3.ZERO) == MIN_DURATION


def test_a_tiny_move_takes_the_minimum_duration() -> None:
    assert pick(Vector3(0.001, 0.0, 0.0), Vector3.ZERO) == MIN_DURATION


def test_a_drone_already_going_faster_than_the_limit_never_goes_faster_than_it_is() -> None:
    start_velocity = Vector3(0.8, 0.0, 0.0)
    distance = Vector3(0.5, 0.0, 0.0)

    duration = pick(distance, start_velocity)
    peak_speed, peak_acceleration = get_move_peaks(distance, start_velocity, duration)

    assert peak_speed <= 0.8
    assert peak_acceleration <= MAX_ACCELERATION


def test_a_longer_asked_duration_is_kept_and_a_shorter_one_is_not() -> None:
    distance = Vector3(2.0, 0.0, 0.0)
    shortest = pick(distance, Vector3.ZERO)

    assert pick(distance, Vector3.ZERO, asked_duration=shortest + 3.0) == shortest + 3.0
    assert pick(distance, Vector3.ZERO, asked_duration=shortest - 1.0) == shortest


@pytest.mark.parametrize(
    ("distance", "start_velocity"),
    [
        pytest.param(Vector3(math.nan, 0.0, 0.0), Vector3.ZERO, id="distance"),
        pytest.param(Vector3(1.0, 0.0, 0.0), Vector3(0.0, math.inf, 0.0), id="velocity"),
    ],
)
def test_an_input_that_isnt_finite_raises(distance: Vector3, start_velocity: Vector3) -> None:
    with pytest.raises(ValueError, match="finite distance and velocity"):
        pick(distance, start_velocity)


@pytest.mark.parametrize("max_speed", [0.0, -0.5, math.nan])
def test_a_limit_that_isnt_positive_raises(max_speed: float) -> None:
    with pytest.raises(ValueError, match="positive and finite"):
        pick_move_duration(
            Vector3(1.0, 0.0, 0.0),
            Vector3.ZERO,
            max_speed=max_speed,
            max_acceleration=MAX_ACCELERATION,
            min_duration=MIN_DURATION,
        )
