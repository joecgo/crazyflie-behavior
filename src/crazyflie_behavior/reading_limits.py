"""The reading limits: one of the two tuning groups the safety rules and the drone package share."""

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
    the safety pre-check's limit grows from this with height (ADR-0064)."""
    floor_max_speed: float = 0.05
    """Meters per second. A drone on the floor is still, so with flow arriving its horizontal speed
    estimate is under this (ADR-0054, ADR-0060)."""
