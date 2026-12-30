"""Hand-built snapshots, flight states and tick contexts for the safety layer's tests, and the rules in a verdict."""

from dataclasses import replace

from tests.default_tuning import DECISION_TUNING

from crazyflie_behavior.flight_state import (
    Cruise,
    FinalDescent,
    FlightState,
    HighLevelClimb,
    InitialClimb,
    LandingApproach,
    LandingHover,
)
from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.safety.approved_commands import ApprovedCommand, Verdict
from crazyflie_behavior.safety.limits import DecisionTuning
from crazyflie_behavior.safety.requests import BrokenRule, Refused, SafetyRule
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

IN_FLIGHT = FlightState(flight_started_at=NOW - 5.0, was_taken_over=True, phase=Cruise())
"""A flight with no take-off grace, so whether the drone is possibly flying follows its status."""
NO_FLIGHT = FlightState()
"""Before the first take-off, or after a motor stop: the drone isn't flying, whatever its status says."""
JUST_TOOK_OFF = FlightState(flight_started_at=NOW)
"""In the take-off grace, after a take-off whose send raised: the drone is possibly flying, whatever its status says."""
IN_THE_INITIAL_CLIMB = replace(JUST_TOOK_OFF, phase=InitialClimb())
IN_THE_HIGH_LEVEL_CLIMB = replace(IN_FLIGHT, phase=HighLevelClimb(ends_at=NOW + 1.0))
IN_THE_LANDING_HOVER = replace(IN_FLIGHT, phase=LandingHover(ends_at=NOW + 1.0))
IN_THE_LANDING_APPROACH = replace(IN_FLIGHT, phase=LandingApproach(ends_at=NOW + 1.0))
IN_THE_FINAL_DESCENT = replace(IN_FLIGHT, phase=FinalDescent(is_level=True))
IN_A_BLIND_DESCENT = replace(IN_FLIGHT, phase=FinalDescent(is_level=False))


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
    velocity_uncertainty: float = 0.01,
    velocity_uncertainty_age: float = 0.0,
) -> Snapshot:
    """A hand-built snapshot: everything fresh and the battery charged, unless asked otherwise."""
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
        drone_status=stamped(status, status_age),
    )


def with_estimate(base: Snapshot, *, position: Vector3 = Vector3.ZERO, velocity: Vector3 = Vector3.ZERO) -> Snapshot:
    assert base.position_estimate is not None
    assert base.velocity_estimate is not None
    return replace(
        base,
        position_estimate=replace(base.position_estimate, value=position),
        velocity_estimate=replace(base.velocity_estimate, value=velocity),
    )


def with_down_range(base: Snapshot, reading: RangeReading) -> Snapshot:
    down = base.range_readings.down
    assert down is not None
    return replace(base, range_readings=replace(base.range_readings, down=replace(down, value=reading)))


def tick_context(
    snapshot: Snapshot, flight_state: FlightState = IN_FLIGHT, tuning: DecisionTuning = DECISION_TUNING
) -> TickContext:
    """The tick context for a hand-built snapshot. By default, whether the drone is possibly flying follows its
    status."""
    return TickContext(snapshot, flight_state, tuning)


def is_approved(verdict: Verdict) -> bool:
    return isinstance(verdict, ApprovedCommand)


def get_rules(broken_rules: tuple[BrokenRule, ...]) -> list[SafetyRule]:
    """The broken rules' names, in the order they're reported."""
    return [broken_rule.rule for broken_rule in broken_rules]


def get_refusing_rules(verdict: Verdict) -> list[SafetyRule]:
    """The names of the rules that refused a request. Empty if it wasn't refused."""
    return get_rules(verdict.broken_rules) if isinstance(verdict, Refused) else []
