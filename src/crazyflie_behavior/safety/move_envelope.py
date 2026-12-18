"""How long a move-to mode move takes: the shortest duration whose curve stays inside the speed envelope
(ADR-0123).

A `go_to` flies a 7th-order curve from the drone's current velocity to rest at the target. Its acceleration at
the start isn't in the snapshot, so it's taken as zero.
"""

import math

from crazyflie_behavior.geometry import Vector3

_SAMPLE_COUNT = 400
"""Points along the curve where its speed and acceleration are checked."""
_LONGEST_DURATION = 600.0
"""Seconds. A move that fits no shorter duration is a bug in the inputs."""
_DURATION_PRECISION = 0.001
"""Seconds. How close the picked duration is to the shortest one the search finds."""


def _get_shape_derivatives(s: float) -> tuple[float, float, float, float]:
    """The curve's two shapes at `s`, the fraction of the move done: the first and second derivatives of the part
    that covers the distance (rest to rest) and of the part that carries the starting velocity away.

    From the firmware's `poly7_nojerk`: zero jerk at both ends, at rest at the end.
    """
    distance_speed = 140.0 * s**3 - 420.0 * s**4 + 420.0 * s**5 - 140.0 * s**6
    distance_acceleration = 420.0 * s**2 - 1680.0 * s**3 + 2100.0 * s**4 - 840.0 * s**5
    velocity_speed = 1.0 - 80.0 * s**3 + 225.0 * s**4 - 216.0 * s**5 + 70.0 * s**6
    velocity_acceleration = -240.0 * s**2 + 900.0 * s**3 - 1080.0 * s**4 + 420.0 * s**5
    return distance_speed, distance_acceleration, velocity_speed, velocity_acceleration


_SHAPES = tuple(_get_shape_derivatives(index / _SAMPLE_COUNT) for index in range(_SAMPLE_COUNT + 1))
"""The shapes at each sample point, worked out once: a duration is checked many times per move."""


def get_move_peaks(distance: Vector3, start_velocity: Vector3, duration: float) -> tuple[float, float]:
    """Returns the peak speed and peak acceleration of a move of `distance` (target minus start) over `duration`
    seconds, starting at `start_velocity`."""
    dx, dy, dz = distance.x, distance.y, distance.z
    vx, vy, vz = start_velocity.x, start_velocity.y, start_velocity.z
    peak_speed_squared = 0.0
    peak_acceleration_squared = 0.0
    for distance_speed, distance_acceleration, velocity_speed, velocity_acceleration in _SHAPES:
        a = distance_speed / duration
        b = distance_acceleration / duration**2
        c = velocity_acceleration / duration
        speed_squared = (
            (dx * a + vx * velocity_speed) ** 2
            + (dy * a + vy * velocity_speed) ** 2
            + (dz * a + vz * velocity_speed) ** 2
        )
        acceleration_squared = (dx * b + vx * c) ** 2 + (dy * b + vy * c) ** 2 + (dz * b + vz * c) ** 2
        peak_speed_squared = max(peak_speed_squared, speed_squared)
        peak_acceleration_squared = max(peak_acceleration_squared, acceleration_squared)
    return math.sqrt(peak_speed_squared), math.sqrt(peak_acceleration_squared)


def pick_move_duration(
    distance: Vector3,
    start_velocity: Vector3,
    *,
    max_speed: float,
    max_acceleration: float,
    min_duration: float,
    asked_duration: float | None = None,
) -> float:
    """Returns the move's duration in seconds: the shortest the search finds, never under `min_duration`, whose
    peak speed stays within `max_speed` (or the starting speed, if faster) and whose peak acceleration within
    `max_acceleration`. A longer `asked_duration` is kept if it fits too.

    Raises ValueError on an input that isn't finite or a limit that isn't positive: the safety layer refuses
    those moves before asking.
    """
    if not (distance.is_finite() and start_velocity.is_finite()):
        raise ValueError(f"A move needs a finite distance and velocity: {distance}, {start_velocity}")
    limits = (max_speed, max_acceleration, min_duration)
    if not all(math.isfinite(limit) and limit > 0.0 for limit in limits):
        raise ValueError(f"A move's limits must be positive and finite: {limits}")
    speed_limit = max(max_speed, math.hypot(start_velocity.x, start_velocity.y, start_velocity.z))

    def fits(duration: float) -> bool:
        peak_speed, peak_acceleration = get_move_peaks(distance, start_velocity, duration)
        return peak_speed <= speed_limit and peak_acceleration <= max_acceleration

    if fits(min_duration):
        picked = min_duration
    else:
        too_short = min_duration
        long_enough = min_duration * 2.0
        while not fits(long_enough):
            too_short = long_enough
            long_enough *= 2.0
            if long_enough > _LONGEST_DURATION:
                raise ValueError(f"No move under {_LONGEST_DURATION} s fits: {distance}, {start_velocity}")
        while long_enough - too_short > _DURATION_PRECISION:
            middle = (too_short + long_enough) / 2.0
            if fits(middle):
                long_enough = middle
            else:
                too_short = middle
        picked = long_enough
    if asked_duration is not None and asked_duration > picked and fits(asked_duration):
        return asked_duration
    return picked
