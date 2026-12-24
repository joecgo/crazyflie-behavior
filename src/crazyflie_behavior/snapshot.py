"""The snapshot: one consistent, read-only picture of the drone's world per tick.

Each tick starts with a snapshot, a copy of the telemetry buffer; every
behavior in that tick reads the same one (ADR-0007). Every
telemetry value is stamped, so its age can always be checked.

The snapshot is a frozen dataclass, so nothing can modify it after it's taken
(ADR-0018).
"""

import math
from dataclasses import dataclass
from enum import Enum
from typing import TypeGuard

from crazyflie_behavior.geometry import Vector3


@dataclass(frozen=True, slots=True)
class Stamped[T]:
    """A telemetry value with its arrival time and the drone's timestamp.

    Staleness checks use `arrival_time`, which is on the PC's clock. The
    drone's timestamp is kept for latency measurement, recording and replay.
    """

    value: T
    arrival_time: float
    """When the value arrived on the PC, in seconds on the injected clock."""
    drone_time: float | None
    """When the drone measured it, in seconds on the drone's clock. None if the
    source doesn't provide a timestamp."""

    def compute_age(self, now: float) -> float:
        """Seconds since this value arrived on the PC, never negative in a snapshot (ADR-0046).

        It can be exactly 0, so never divide by an age. Test staleness with `is_stale`.
        """
        return now - self.arrival_time

    def is_stale(self, time: float, stale_after: float) -> bool:
        """Whether this value is older than `stale_after` seconds at `time`: still fresh at exactly its age limit
        (ADR-0081, ADR-0104). A NaN age counts as stale: when unsure, stale. `is_value_usable` also finds a missing or
        non-finite value."""
        return not self.compute_age(time) <= stale_after


type TelemetryValue = float | Vector3 | RangeReading | DroneStatus
"""What a stamped value in a snapshot can hold."""


@dataclass(frozen=True, slots=True)
class Missing:
    """No value has arrived yet."""


@dataclass(frozen=True, slots=True)
class Stale:
    """The value is older than its age limit."""

    age: float
    """Seconds."""


@dataclass(frozen=True, slots=True)
class NotFinite:
    """The value has a number in it that is NaN or infinite."""

    value: TelemetryValue


type UnusableReason = Missing | Stale | NotFinite
"""Why no decision can rest on a value."""


def get_unusable_reason(
    stamped: Stamped[TelemetryValue] | None, time: float, stale_after: float
) -> UnusableReason | None:
    """Why no decision can rest on this value at `time`, or None if it's usable.

    An out-of-range or invalid range reading is usable: it arrived and is fresh, so check its status before using its
    distance.
    """
    if stamped is None:
        return Missing()
    if stamped.is_stale(time, stale_after):
        return Stale(stamped.compute_age(time))
    return None if _is_finite(stamped.value) else NotFinite(stamped.value)


def is_value_usable[T: TelemetryValue](
    stamped: Stamped[T] | None, time: float, stale_after: float
) -> TypeGuard[Stamped[T]]:
    """Whether a decision can rest on this value: `get_unusable_reason` finds no reason against it. The `TypeGuard`
    tells pyright that a usable value isn't None."""
    return get_unusable_reason(stamped, time, stale_after) is None


def _is_finite(value: TelemetryValue) -> bool:
    """Whether no number in `value` is NaN or infinite. Pyright reports a type without a case."""
    match value:
        case float() | int():
            return math.isfinite(value)
        case Vector3():
            return value.is_finite()
        case RangeReading(distance=distance):
            return distance is None or math.isfinite(distance)
        case DroneStatus():
            return True  # flags, never a number


class RangeStatus(Enum):
    """Whether a range reading is a distance, out of range or invalid (glossary: Range status)."""

    DISTANCE = "distance"
    """Something was detected at a known distance."""
    OUT_OF_RANGE = "out_of_range"
    """Nothing within the sensor's range: clear."""
    INVALID = "invalid"
    """No valid reading: unknown. Never treat this as clear."""


@dataclass(frozen=True, slots=True)
class RangeReading:
    """The distance a range sensor measures in one direction."""

    status: RangeStatus
    distance: float | None
    """Meters to the detected surface. Set only when `status` is DISTANCE."""

    def __post_init__(self) -> None:
        has_distance = self.distance is not None
        if (self.status is RangeStatus.DISTANCE) != has_distance:
            raise ValueError(f"A {self.status.value} reading can't have distance={self.distance}")
        if self.distance is not None and self.distance < 0.0:
            raise ValueError(f"Distance can't be negative: {self.distance}")

    @classmethod
    def at_distance(cls, distance: float) -> "RangeReading":
        return cls(RangeStatus.DISTANCE, distance)

    @classmethod
    def out_of_range(cls) -> "RangeReading":
        return cls(RangeStatus.OUT_OF_RANGE, None)

    @classmethod
    def invalid(cls) -> "RangeReading":
        return cls(RangeStatus.INVALID, None)


class RangeDirection(Enum):
    """The six named directions a range reading can point, relative to the drone (ADR-0008)."""

    FRONT = "front"
    BACK = "back"
    LEFT = "left"
    RIGHT = "right"
    UP = "up"
    DOWN = "down"


@dataclass(frozen=True, slots=True)
class RangeReadings:
    """The six range readings in a snapshot. None means no reading has arrived yet."""

    front: Stamped[RangeReading] | None
    back: Stamped[RangeReading] | None
    left: Stamped[RangeReading] | None
    right: Stamped[RangeReading] | None
    up: Stamped[RangeReading] | None
    down: Stamped[RangeReading] | None
    """Distance to whatever is below. Altitude comes from the position estimate."""


@dataclass(frozen=True, slots=True)
class DroneStatus:
    """The drone's state flags, as the drone reports them."""

    is_armed: bool
    is_flying: bool
    is_crashed: bool
    is_tumbled: bool
    can_arm: bool
    """An arm request would be accepted now. False while armed."""
    is_locked: bool
    """The drone refuses to arm until it's power cycled (the Crazyflie's term)."""


@dataclass(frozen=True, slots=True)
class Snapshot:
    """Everything a behavior knows about the drone for one tick.

    Telemetry fields are None until their first value arrives.
    """

    time: float
    """When the snapshot was taken, in seconds, read after its values are copied (ADR-0046).
    Behaviors read time here, never from a clock (ADR-0009)."""
    dt: float
    """Seconds since the previous tick, start to start: 0.0 on the first, and in `connect()`. In `disconnect()`'s
    waits each pass counts as a tick, and a wait's first pass counts from the last snapshot that take-off and
    landing was given (ADR-0105)."""
    position_estimate: Stamped[Vector3] | None
    """The drone's estimated position: world frame, meters. It drifts. Its height comes
    mostly from the down range sensor, so it isn't an independent check on that reading."""
    velocity_estimate: Stamped[Vector3] | None
    """The drone's estimated velocity: world frame, meters per second."""
    velocity_uncertainty: Stamped[float] | None
    """Meters per second: how far off the horizontal velocity estimate may be (ADR-0054)."""
    range_readings: RangeReadings
    battery_voltage: Stamped[float] | None
    """Battery voltage in volts."""
    previous_battery_voltage: Stamped[float] | None
    """The battery reading before `battery_voltage`, in volts (ADR-0069). None until a second one arrives."""
    drone_status: Stamped[DroneStatus] | None
