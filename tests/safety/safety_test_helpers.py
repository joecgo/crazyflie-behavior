"""Hand-built snapshots for the safety rules' and the safety layer's tests (ADR-0106)."""

from dataclasses import replace

from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.snapshot import (
    DroneStatus,
    RangeReading,
    RangeReadings,
    Snapshot,
    Stamped,
)

NOW = 10.0
"""The tick's time in every hand-built snapshot."""

ON_THE_FLOOR = DroneStatus(
    is_armed=False, is_flying=False, is_crashed=False, is_tumbled=False, can_arm=True, is_locked=False
)
ARMED = replace(ON_THE_FLOOR, is_armed=True)
FLYING = replace(ARMED, is_flying=True)


def stamped[T](value: T, age: float) -> Stamped[T]:
    return Stamped(value, arrival_time=NOW - age, drone_time=None)


def snapshot(
    status: DroneStatus = ON_THE_FLOOR,
    *,
    position_age: float = 0.0,
    status_age: float = 0.0,
    down_age: float = 0.0,
    battery_voltage: float = 4.0,
    battery_age: float = 0.0,
    previous_battery_voltage: float | None = None,
    velocity_uncertainty: float = 0.01,
    velocity_uncertainty_age: float = 0.0,
    is_in_initial_climb: bool = False,
    may_be_flying: bool | None = None,
) -> Snapshot:
    """A hand-built snapshot: everything fresh and the battery charged, unless asked otherwise.

    The previous battery reading, if any, arrived a second before the latest.

    `may_be_flying` follows the status unless set.
    """
    height = 0.5 if status.is_flying else 0.0
    return Snapshot(
        time=NOW,
        dt=0.05,
        position_estimate=stamped(Vector3(0.0, 0.0, height), position_age),
        velocity_estimate=stamped(Vector3.ZERO, position_age),
        velocity_uncertainty=stamped(velocity_uncertainty, velocity_uncertainty_age),
        range_readings=RangeReadings(
            front=None,
            back=None,
            left=None,
            right=None,
            up=None,
            down=stamped(RangeReading.at_distance(height), down_age),
        ),
        battery_voltage=stamped(battery_voltage, battery_age),
        previous_battery_voltage=(
            None if previous_battery_voltage is None else stamped(previous_battery_voltage, battery_age + 1.0)
        ),
        drone_status=stamped(status, status_age),
        is_in_initial_climb=is_in_initial_climb,
        may_be_flying=status.is_flying if may_be_flying is None else may_be_flying,
    )
