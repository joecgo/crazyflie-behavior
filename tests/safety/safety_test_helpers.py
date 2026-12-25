"""Hand-built snapshots, flight states and tick contexts for the safety rules' and the safety layer's tests."""

from dataclasses import replace

from tests.default_tuning import DECISION_TUNING, TAKE_OFF_AND_LANDING_TUNING

from crazyflie_behavior.flight_state import FlightState, LevelSetpoint, SentMovement
from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.safety.limits import DecisionTuning
from crazyflie_behavior.safety.tick_context import TickContext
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

IN_FLIGHT = FlightState(flight_started_at=NOW - 5.0, was_taken_over=True)
"""A flight with no take-off grace, so whether the drone is possibly flying follows its status."""
NO_FLIGHT = FlightState()
"""Before the first take-off, or after a motor stop: the drone isn't flying, whatever its status says."""
JUST_TOOK_OFF = FlightState(flight_started_at=NOW)
"""In the take-off grace: the drone is possibly flying, whatever its status says."""
IN_THE_INITIAL_CLIMB = replace(
    JUST_TOOK_OFF,
    latest_movement=SentMovement(LevelSetpoint(TAKE_OFF_AND_LANDING_TUNING.initial_climb_speed), NOW, NOW, None),
)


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
) -> Snapshot:
    """A hand-built snapshot: everything fresh and the battery charged, unless asked otherwise.

    The previous battery reading, if any, arrived a second before the latest.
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
    )


def tick_context(
    snapshot: Snapshot, flight_state: FlightState = IN_FLIGHT, tuning: DecisionTuning = DECISION_TUNING
) -> TickContext:
    """The tick context for a hand-built snapshot. By default, whether the drone is possibly flying follows its
    status."""
    return TickContext(snapshot, flight_state, tuning)
