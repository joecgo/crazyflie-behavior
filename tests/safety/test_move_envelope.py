"""How long a move-to mode move takes: the shortest duration inside the speed envelope (ADR-0123)."""

import math
import random

import pytest
from tests.default_tuning import SAFETY_TUNING, TAKE_OFF_AND_LANDING_TUNING

from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.safety.move_envelope import pick_move_duration

MAX_SPEED = SAFETY_TUNING.move_max_speed
MAX_ACCELERATION = SAFETY_TUNING.move_max_acceleration
MIN_DURATION = TAKE_OFF_AND_LANDING_TUNING.min_move_duration
CHECK_POINTS = 2000
"""Points along the curve the tests check, independently of how the duration is picked."""
TOLERANCE = 1e-9
"""Relative: float rounding, not a real overshoot."""
SHORTER = 0.99
"""A duration this much shorter than the picked one no longer fits."""
PEAK_S = (5.0 - math.sqrt(5.0)) / 10.0
PEAK_ACCELERATION_FACTOR = 420.0 * PEAK_S**2 * (1.0 - PEAK_S) ** 2 * (1.0 - 2.0 * PEAK_S)
"""The distance part's peak acceleration from rest, at the fraction (5 - sqrt 5) / 10: about 7.51."""
MOVES = [
    pytest.param(Vector3(2.0, 0.0, 0.0), Vector3.ZERO, id="from rest, held by speed"),
    pytest.param(Vector3(0.0, 0.2, 0.0), Vector3.ZERO, id="from rest, held by acceleration"),
    pytest.param(Vector3(2.0, 2.0, 0.6), Vector3.ZERO, id="across the default flight box"),
    pytest.param(Vector3(1.0, 1.0, 0.0), Vector3(0.3, 0.0, 0.0), id="replacing a move, sideways"),
    pytest.param(Vector3(-1.0, 0.0, 0.0), Vector3(0.4, 0.0, 0.0), id="replacing a move, turning back"),
    pytest.param(Vector3(0.5, 0.5, 0.1), Vector3(-0.315, -0.654, 0.006), id="faster than the limit, three axes"),
    pytest.param(Vector3(1.0, 0.5, 0.2), Vector3(0.3, 0.2, 0.1), id="speeding up along its velocity"),
    # Without the halving fallback, Newton's method stops early here and picks a duration about 22% too long.
    pytest.param(Vector3(0.2, 0.0, 0.0), Vector3(0.47, 0.0, 0.0), id="too fast to stop, so it passes and comes back"),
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


def get_length(vector: Vector3) -> float:
    return math.sqrt(vector.x**2 + vector.y**2 + vector.z**2)


def get_move_peaks(distance: Vector3, start_velocity: Vector3, duration: float) -> tuple[float, float]:
    """The move's peak speed and acceleration, checked at `CHECK_POINTS` points along the firmware's curve."""
    peak_speed = peak_acceleration = 0.0
    for index in range(CHECK_POINTS + 1):
        s = index / CHECK_POINTS
        distance_speed = 140.0 * s**3 - 420.0 * s**4 + 420.0 * s**5 - 140.0 * s**6
        distance_acceleration = 420.0 * s**2 - 1680.0 * s**3 + 2100.0 * s**4 - 840.0 * s**5
        velocity_speed = 1.0 - 80.0 * s**3 + 225.0 * s**4 - 216.0 * s**5 + 70.0 * s**6
        velocity_acceleration = -240.0 * s**2 + 900.0 * s**3 - 1080.0 * s**4 + 420.0 * s**5
        speed = distance * (distance_speed / duration) + start_velocity * velocity_speed
        acceleration = distance * (distance_acceleration / duration**2) + start_velocity * (
            velocity_acceleration / duration
        )
        peak_speed = max(peak_speed, get_length(speed))
        peak_acceleration = max(peak_acceleration, get_length(acceleration))
    return peak_speed, peak_acceleration


def is_inside_the_envelope(distance: Vector3, start_velocity: Vector3, duration: float) -> bool:
    peak_speed, peak_acceleration = get_move_peaks(distance, start_velocity, duration)
    speed_limit = max(MAX_SPEED, get_length(start_velocity))
    return peak_speed <= speed_limit * (1.0 + TOLERANCE) and peak_acceleration <= MAX_ACCELERATION * (1.0 + TOLERANCE)


def test_the_tests_curve_peaks_at_the_firmwares_factors_from_rest() -> None:
    # 2.19 times the average speed and 7.51 times distance over duration squared (ADR-0123).
    peak_speed, peak_acceleration = get_move_peaks(Vector3(1.0, 0.0, 0.0), Vector3.ZERO, 1.0)

    assert peak_speed == pytest.approx(2.1875, abs=1e-6)
    assert peak_acceleration == pytest.approx(PEAK_ACCELERATION_FACTOR, abs=1e-5)


@pytest.mark.parametrize(("distance", "start_velocity"), MOVES)
def test_the_picked_duration_is_inside_the_envelope_and_a_shorter_one_is_not(
    distance: Vector3, start_velocity: Vector3
) -> None:
    duration = pick(distance, start_velocity)

    assert is_inside_the_envelope(distance, start_velocity, duration)
    assert not is_inside_the_envelope(distance, start_velocity, duration * SHORTER)


def test_random_moves_fit_at_the_picked_duration_and_every_longer_one() -> None:
    rng = random.Random(123)
    for _ in range(40):
        distance = Vector3(rng.uniform(-2.0, 2.0), rng.uniform(-2.0, 2.0), rng.uniform(-0.6, 0.6))
        start_velocity = Vector3(rng.uniform(-0.6, 0.6), rng.uniform(-0.6, 0.6), rng.uniform(-0.3, 0.3))

        duration = pick(distance, start_velocity)

        for longer in (duration, duration * 1.5, duration * 4.0):
            assert is_inside_the_envelope(distance, start_velocity, longer), (distance, start_velocity, longer)
        if duration > MIN_DURATION:
            assert not is_inside_the_envelope(distance, start_velocity, duration * SHORTER)


def test_a_long_move_from_rest_takes_the_speed_limits_duration() -> None:
    duration = pick(Vector3(2.0, 0.0, 0.0), Vector3.ZERO)

    assert duration == pytest.approx(2.1875 * 2.0 / MAX_SPEED, rel=1e-9)


def test_a_short_move_from_rest_takes_the_acceleration_limits_duration() -> None:
    duration = pick(Vector3(0.0, 0.2, 0.0), Vector3.ZERO)

    assert duration == pytest.approx(math.sqrt(PEAK_ACCELERATION_FACTOR * 0.2 / MAX_ACCELERATION), rel=1e-6)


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

    assert peak_speed <= 0.8 * (1.0 + TOLERANCE)
    assert peak_acceleration <= MAX_ACCELERATION * (1.0 + TOLERANCE)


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


BAD_VALUES = [0.0, -0.5, math.nan, math.inf]


@pytest.mark.parametrize(
    ("name", "value"),
    [
        *(
            (limit, value)
            for limit in ["max_speed", "max_acceleration", "min_duration"]
            for value in [*BAD_VALUES, 1e-170]
        ),
        *(("asked_duration", value) for value in BAD_VALUES),
    ],
)
def test_a_limit_or_asked_duration_that_isnt_positive_and_finite_raises(name: str, value: float) -> None:
    # A limit of 1e-170 is positive, but its square rounds to 0.
    arguments = {"max_speed": MAX_SPEED, "max_acceleration": MAX_ACCELERATION, "min_duration": MIN_DURATION}
    with pytest.raises(ValueError, match="positive and finite"):
        pick_move_duration(Vector3(1.0, 0.0, 0.0), Vector3.ZERO, **(arguments | {name: value}))
