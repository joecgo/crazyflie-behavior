"""How long a move-to mode move takes: the shortest duration whose curve stays inside the speed envelope
(ADR-0123).

A `go_to` flies a 7th-order curve from the drone's current velocity to rest at the target. Its acceleration at
the start isn't in the snapshot, so it's taken as zero. At each point along the curve, each limit gives the
shortest duration that keeps that point inside it; the move takes the longest of those, so no duration is searched
for.
"""

import math
from collections.abc import Callable
from typing import NamedTuple

from crazyflie_behavior.geometry import Vector3

_POINT_COUNT = 32
"""Points along the curve checked first; the worst one is then narrowed down to the exact peak."""
_NARROWING_STEPS = 25
"""Golden-section steps around the worst point: they find the peak to about 1e-13 of the limit."""
_ROOT_STEPS = 100
"""At most this many steps to solve one point's acceleration limit; it takes about five."""
_RELATIVE_PRECISION = 1e-12
"""When solving one point's acceleration limit stops: the answer is never shorter than the exact one."""
_GOLDEN_RATIO = (math.sqrt(5.0) - 1.0) / 2.0


class _Shape(NamedTuple):
    """The curve's shapes at one fraction of the move, from the firmware's `poly7_nojerk`: the speed and
    acceleration of the part that covers the distance (rest to rest), and of the part that carries the starting
    velocity away."""

    distance_speed: float
    distance_acceleration: float
    velocity_speed: float
    velocity_speed_lost: float
    """1 minus `velocity_speed`, worked out on its own so it stays exact near the start."""
    velocity_acceleration: float


def _get_shape(s: float) -> _Shape:
    return _Shape(
        distance_speed=140.0 * s**3 - 420.0 * s**4 + 420.0 * s**5 - 140.0 * s**6,
        distance_acceleration=420.0 * s**2 - 1680.0 * s**3 + 2100.0 * s**4 - 840.0 * s**5,
        velocity_speed=1.0 - 80.0 * s**3 + 225.0 * s**4 - 216.0 * s**5 + 70.0 * s**6,
        velocity_speed_lost=80.0 * s**3 - 225.0 * s**4 + 216.0 * s**5 - 70.0 * s**6,
        velocity_acceleration=-240.0 * s**2 + 900.0 * s**3 - 1080.0 * s**4 + 420.0 * s**5,
    )


_SHAPES = tuple((index / _POINT_COUNT, _get_shape(index / _POINT_COUNT)) for index in range(1, _POINT_COUNT))
"""The points checked first, worked out once."""


class _Move(NamedTuple):
    """A move cut down to the plane it flies in: the distance, the starting velocity's part along it, and the
    squares of the starting speed and the speed limit."""

    distance: float
    velocity_along: float
    speed_squared: float
    speed_limit_squared: float
    max_acceleration: float


def _get_speed_duration(move: _Move, shape: _Shape) -> float:
    """The shortest duration that keeps the speed at this point within the limit; every longer one does too.

    The speed is |distance x distance_speed / T + velocity x velocity_speed|, a quadratic in 1/T.
    """
    across_squared = max(0.0, move.speed_squared - move.velocity_along**2)
    root = math.sqrt(max(0.0, move.speed_limit_squared - shape.velocity_speed**2 * across_squared))
    margin = move.speed_limit_squared - move.speed_squared
    margin += move.speed_squared * shape.velocity_speed_lost * (1.0 + shape.velocity_speed)
    if margin <= 0.0:
        # Above 0 for every point after the start. It rounds to 0 only right at the start of a move already at
        # the speed limit, which _get_start_speed_duration covers.
        return 0.0
    return move.distance * shape.distance_speed * (root + shape.velocity_speed * move.velocity_along) / margin


def _get_start_speed_duration(move: _Move) -> float:
    """The speed limit's duration as the fraction of the move goes to 0: above 0 only when the drone already
    goes as fast as the limit."""
    if move.speed_limit_squared > move.speed_squared:
        return 0.0
    # _get_speed_duration with only both shapes' leading terms, 140 s^3 and 80 s^3: its square root tends to
    # the size of the velocity's part along the distance.
    along = move.velocity_along
    return 0.875 * move.distance * (abs(along) + along) / move.speed_limit_squared


def _get_acceleration_duration(move: _Move, shape: _Shape, at_least: float = 0.0) -> float:
    """The shortest duration from which every longer one keeps the acceleration at this point within the limit.
    Returns early with a duration that isn't shorter, once it can't beat `at_least`.

    The acceleration is |a / T^2 + b / T|, so the duration is the largest root of
    limit^2 T^4 - |b|^2 T^2 - 2 (a.b) T - |a|^2.
    """
    limit = move.max_acceleration
    a = abs(shape.distance_acceleration) * move.distance
    b = abs(shape.velocity_acceleration) * math.sqrt(move.speed_squared)
    a_dot_b = shape.distance_acceleration * shape.velocity_acceleration * move.distance * move.velocity_along
    if a == 0.0:
        return b / limit
    # |a + bT| is at most |a| + |b|T, and at least |a| plus b's part along a times T.
    upper = (b + math.sqrt(b * b + 4.0 * limit * a)) / (2.0 * limit)
    along = a_dot_b / a
    lower = (along + math.sqrt(along * along + 4.0 * limit * a)) / (2.0 * limit)
    if upper <= at_least or upper - lower <= _RELATIVE_PRECISION * upper:
        return upper
    return _get_largest_root(limit * limit, b * b, a_dot_b, a * a, lower, upper)


def _get_largest_root(
    limit_squared: float, b_squared: float, a_dot_b: float, a_squared: float, lower: float, upper: float
) -> float:
    """The largest root of f(T) = limit_squared T^4 - b_squared T^2 - 2 a_dot_b T - a_squared, between `lower`
    and `upper`, never under it.

    f bends up past `bend` and down before it, so Newton's method from `upper` comes down onto the largest root
    without passing it, unless the root is before `bend`, where it's the only root and halving finds it.
    """

    def f(t: float) -> float:
        return ((limit_squared * t * t - b_squared) * t - 2.0 * a_dot_b) * t - a_squared

    def slope(t: float) -> float:
        return (4.0 * limit_squared * t * t - 2.0 * b_squared) * t - 2.0 * a_dot_b

    bend = math.sqrt(b_squared / (6.0 * limit_squared))
    root_is_past_bend = lower >= bend or f(bend) < 0.0
    t = upper
    for _ in range(_ROOT_STEPS):
        value = f(t)
        if value <= 0.0:
            return t
        rate = slope(t)
        if rate <= 0.0:
            break
        step = value / rate
        if not root_is_past_bend and t - step < bend:
            break
        t -= step
        if step <= _RELATIVE_PRECISION * t:
            return t
    else:
        return t
    if root_is_past_bend:
        return t
    too_short, long_enough = lower, bend
    while long_enough - too_short > _RELATIVE_PRECISION * long_enough:
        middle = (too_short + long_enough) / 2.0
        if f(middle) >= 0.0:
            long_enough = middle
        else:
            too_short = middle
    return long_enough


def _get_narrowed_peak(get_duration: Callable[[float], float], s: float) -> float:
    """The longest duration around the point at `s`, found by golden-section search between its neighbours."""
    step = 1.0 / _POINT_COUNT
    low, high = max(0.0, s - step), min(1.0, s + step)
    left = high - _GOLDEN_RATIO * (high - low)
    right = low + _GOLDEN_RATIO * (high - low)
    left_duration, right_duration = get_duration(left), get_duration(right)
    longest = max(left_duration, right_duration)
    for _ in range(_NARROWING_STEPS):
        if left_duration < right_duration:
            low, left, left_duration = left, right, right_duration
            right = low + _GOLDEN_RATIO * (high - low)
            right_duration = get_duration(right)
        else:
            high, right, right_duration = right, left, left_duration
            left = high - _GOLDEN_RATIO * (high - low)
            left_duration = get_duration(left)
        longest = max(longest, left_duration, right_duration)
    return longest


def pick_move_duration(
    distance: Vector3,
    start_velocity: Vector3,
    *,
    max_speed: float,
    max_acceleration: float,
    min_duration: float,
    asked_duration: float | None = None,
) -> float:
    """Returns the move's duration in seconds: the shortest from which every longer one keeps peak speed within
    `max_speed` (or the starting speed, if faster) and peak acceleration within `max_acceleration`, never under
    `min_duration`. A longer `asked_duration` is kept.

    Raises ValueError on an input that isn't finite, or a limit or asked duration that isn't positive: the safety
    layer refuses those moves before asking.
    """
    if not (distance.is_finite() and start_velocity.is_finite()):
        raise ValueError(f"A move needs a finite distance and velocity: {distance}, {start_velocity}")
    limits = (max_speed, max_acceleration, min_duration)
    if not all(math.isfinite(limit) and limit > 0.0 and limit * limit > 0.0 for limit in limits):
        raise ValueError(f"A move's limits must be positive and finite, with a square above 0: {limits}")
    if asked_duration is not None and not (math.isfinite(asked_duration) and asked_duration > 0.0):
        raise ValueError(f"A move's asked duration must be positive and finite: {asked_duration}")
    length = math.sqrt(distance.x**2 + distance.y**2 + distance.z**2)
    speed_squared = start_velocity.x**2 + start_velocity.y**2 + start_velocity.z**2
    dot = distance.x * start_velocity.x + distance.y * start_velocity.y + distance.z * start_velocity.z
    move = _Move(
        distance=length,
        velocity_along=dot / length if length > 0.0 else 0.0,
        speed_squared=speed_squared,
        speed_limit_squared=max(max_speed**2, speed_squared),
        max_acceleration=max_acceleration,
    )

    speed_duration, speed_s = _get_start_speed_duration(move), 0.0
    acceleration_duration, acceleration_s = 0.0, 0.0
    for s, shape in _SHAPES:
        duration = _get_speed_duration(move, shape)
        if duration > speed_duration:
            speed_duration, speed_s = duration, s
        duration = _get_acceleration_duration(move, shape, at_least=acceleration_duration)
        if duration > acceleration_duration:
            acceleration_duration, acceleration_s = duration, s
    if speed_duration > 0.0:
        narrowed = _get_narrowed_peak(lambda s: _get_speed_duration(move, _get_shape(s)), speed_s)
        speed_duration = max(speed_duration, narrowed)
    if acceleration_duration > 0.0:
        narrowed = _get_narrowed_peak(lambda s: _get_acceleration_duration(move, _get_shape(s)), acceleration_s)
        acceleration_duration = max(acceleration_duration, narrowed)

    picked = max(min_duration, speed_duration, acceleration_duration)
    if asked_duration is not None and asked_duration > picked:
        return asked_duration
    return picked
