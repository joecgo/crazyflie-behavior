"""The reading limits: one of the two tuning groups the safety rules and the drone package share."""

import math
from dataclasses import dataclass
from typing import ClassVar

from crazyflie_behavior.tuning import TuningGroup


@dataclass(frozen=True, slots=True)
class ReadingLimits(TuningGroup):
    """The limits the safety layer and the adapters share (ADR-0115): one object, so they can't disagree."""

    NAME: ClassVar[str] = "reading_limits"

    stale_after: float = 0.25
    """Seconds. The age limit of every value but the battery voltage (ADR-0081)."""
    touchdown_down_range: float = 0.05
    """Meters. A down range at or below this means the drone is resting on something (ADR-0012)."""
    flow_velocity_uncertainty: float = 0.03
    """Meters per second. A velocity uncertainty under this means flow is arriving (ADR-0054). In flight,
    the limit grows from this with height (`compute_in_flight_velocity_uncertainty_limit`)."""
    velocity_uncertainty_limit_per_meter: float = 0.1
    """Meters per second, per meter of height: in flight, the velocity uncertainty must be under this times the
    height, kept between `flow_velocity_uncertainty` and the cap below (ADR-0064)."""
    max_velocity_uncertainty_limit: float = 0.1
    """Meters per second: the cap on the in-flight velocity uncertainty limit (ADR-0064)."""
    floor_max_speed: float = 0.05
    """Meters per second. A drone on the floor is still, so with flow arriving its horizontal speed
    estimate is under this (ADR-0054, ADR-0060)."""


def compute_in_flight_velocity_uncertainty_limit(height: float | None, reading_limits: ReadingLimits) -> float:
    """Meters per second: in flight, the velocity uncertainty must be under this at `height` meters (ADR-0064).

    An unknown height (None, or not finite) gets the lowest limit.
    """
    if height is None or not math.isfinite(height):
        return reading_limits.flow_velocity_uncertainty
    limit_at_height = reading_limits.velocity_uncertainty_limit_per_meter * height
    return min(
        reading_limits.max_velocity_uncertainty_limit, max(reading_limits.flow_velocity_uncertainty, limit_at_height)
    )
