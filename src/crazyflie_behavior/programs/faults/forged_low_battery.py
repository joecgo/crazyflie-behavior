"""The fault the failsafe program injects (ADR-0041): a forged low battery.

It makes a fault drone: a real drone's interface with its own `take_snapshot`. That hands out the real snapshot until
the trigger fires (the drone has hovered for a while, or is climbing and is clear of the floor, ADR-0049), then the same
snapshot with a battery reading below the safety pre-check's limit. Each forged reading counts as a new report, and the
pre-check needs two low ones in a row (ADR-0069), so the real pre-check fails one tick after the first and the real
failsafe lands the drone. Every other field stays real, the down range included: the landing uses it for touchdown
(ADR-0032).

Only the failsafe program uses this. A fitness function lists the programs
that may import from `faults/` (ADR-0041, ADR-0112): the fault must be
unreachable from a game program or a behavior, and never on by default.
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass, replace
from enum import Enum

from crazyflie_behavior.behaviors.failsafe_test import FailsafeTestTuning
from crazyflie_behavior.behaviors.take_off import is_at_take_off_height
from crazyflie_behavior.drone.interface import DroneInterface
from crazyflie_behavior.safety.limits import SafetyTuning
from crazyflie_behavior.snapshot import RangeStatus, Snapshot
from crazyflie_behavior.tuning import make_overridable_field

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class ForgedLowBatteryTuning:
    """The forged low battery's tuning values (ADR-0115)."""

    hover_duration_before_fault: float = make_overridable_field(3.0, lowest=0.0, unit="s")
    """Seconds the drone hovers at the take-off height before the battery voltage is forged. Its override range
    has no maximum: a wait past the failsafe test's `hover_time_limit` fails the test, which lands normally."""
    forged_battery_voltage: float = SafetyTuning().low_battery_voltage - 0.2
    """Volts: 0.2 V below the default low-battery limit, so the safety pre-check fails on it."""
    climb_fault_down_range: float = 0.05
    """Meters: the climb trigger needs the down range at least this far, above what the down range reads on the
    floor, so the floor itself never counts (ADR-0049, ADR-0057)."""
    climb_fault_readings: int = 2
    """Down range readings in a row that must be at least `climb_fault_down_range`, so one bad sample doesn't
    fire it. Counted by reading, not by snapshot: when the next reading is late, the same one shows up in two
    snapshots."""


class FaultTrigger(Enum):
    """When the fault is injected (ADR-0049)."""

    CLIMB = "climb"
    """During the take-off's climb: the down range at least `climb_fault_down_range`,
    `climb_fault_readings` in a row (Failsafe low)."""
    HOVER = "hover"
    """After hovering at the take-off height for `hover_duration_before_fault` (Failsafe high)."""


@dataclass(frozen=True, slots=True)
class _WaitingToClearTheFloor:
    """The climb trigger, before it fires."""

    clear_reading_count: int = 0
    """How many down range readings in a row have been at least `climb_fault_down_range`, while flying."""
    last_down_range_arrival: float | None = None
    """The arrival time of the last down range reading counted, so a repeated one isn't counted twice."""


@dataclass(frozen=True, slots=True)
class _WaitingToHover:
    """The hover trigger, before the drone is seen hovering at the take-off height."""


@dataclass(frozen=True, slots=True)
class _Hovering:
    """The hover trigger, once the drone hovers at the take-off height, until the hover has lasted long enough."""

    started_at: float
    """The snapshot time of the first snapshot that showed the drone hovering at the take-off height."""


@dataclass(frozen=True, slots=True)
class _Fired:
    """Either trigger, once it has fired. It stays fired."""


type _TriggerState = _WaitingToClearTheFloor | _WaitingToHover | _Hovering | _Fired

_START_STATES: dict[FaultTrigger, _TriggerState] = {
    FaultTrigger.CLIMB: _WaitingToClearTheFloor(),
    FaultTrigger.HOVER: _WaitingToHover(),
}


class ForgedLowBattery:
    """The fault, with its trigger. `make_fault_drone` puts it into a drone, the Crazyflie adapter's or the mock's."""

    def __init__(
        self, trigger: FaultTrigger, *, tuning: ForgedLowBatteryTuning, failsafe_test_tuning: FailsafeTestTuning
    ) -> None:
        """`trigger`: when the fault is injected. `failsafe_test_tuning`: the failsafe test's, for when the drone
        counts as hovering at the take-off height."""
        self._tuning = tuning
        self._failsafe_test_tuning = failsafe_test_tuning
        self._trigger_state = _START_STATES[trigger]
        self._has_forged = False

    @property
    def has_forged(self) -> bool:
        """Whether the fault has been injected: some snapshot went out with a forged battery voltage."""
        return self._has_forged

    def make_fault_drone(self, drone: DroneInterface) -> DroneInterface:
        """`drone` with this fault in its snapshots."""
        return _swap_take_snapshot(drone, lambda dt: self._forge_if_triggered(drone.take_snapshot(dt)))

    def _forge_if_triggered(self, snapshot: Snapshot) -> Snapshot:
        """Also updates the trigger: once it has fired, every snapshot's battery reading is forged low (ADR-0049)."""
        self._trigger_state = _update_trigger(self._trigger_state, snapshot, self._tuning, self._failsafe_test_tuning)
        battery_voltage = snapshot.battery_voltage
        if not isinstance(self._trigger_state, _Fired) or battery_voltage is None:
            return snapshot  # without a battery voltage there's nothing to forge: the pre-check fails on its own
        if not self._has_forged:
            logger.warning("FAULT INJECTED: battery voltage forged")
            self._has_forged = True
        # Its arrival time too: real reports come only once a second, and by the second one the climb would be over.
        forged = replace(battery_voltage, value=self._tuning.forged_battery_voltage, arrival_time=snapshot.time)
        return replace(snapshot, battery_voltage=forged)


def _update_trigger(
    state: _TriggerState,
    snapshot: Snapshot,
    tuning: ForgedLowBatteryTuning,
    failsafe_test_tuning: FailsafeTestTuning,
) -> _TriggerState:
    """The trigger's state once it has seen this snapshot. Only this function fires a trigger."""
    match state:
        case _WaitingToClearTheFloor():
            waiting = _count_clear_readings(state, snapshot, tuning)
            return _Fired() if waiting.clear_reading_count >= tuning.climb_fault_readings else waiting
        case _WaitingToHover():
            if not _is_hovering(snapshot, failsafe_test_tuning):
                return state
            hovering = _Hovering(started_at=snapshot.time)
            return _Fired() if _has_hover_lasted(hovering, snapshot, tuning) else hovering
        case _Hovering():
            return _Fired() if _has_hover_lasted(state, snapshot, tuning) else state
        case _Fired():
            return state


def _count_clear_readings(
    state: _WaitingToClearTheFloor, snapshot: Snapshot, tuning: ForgedLowBatteryTuning
) -> _WaitingToClearTheFloor:
    """`state` with this snapshot's down range reading counted. One that isn't clear of the floor, or is missing,
    starts the count again."""
    status = snapshot.drone_status
    down = snapshot.range_readings.down
    if down is None:
        return replace(state, clear_reading_count=0)
    if down.arrival_time == state.last_down_range_arrival:
        return state  # the same reading as last time: it neither adds to the streak nor breaks it
    is_clear_of_floor = (
        status is not None
        and status.value.is_flying
        and down.value.status is RangeStatus.DISTANCE
        and down.value.distance is not None
        and down.value.distance >= tuning.climb_fault_down_range
    )
    count = state.clear_reading_count + 1 if is_clear_of_floor else 0
    return _WaitingToClearTheFloor(count, down.arrival_time)


def _has_hover_lasted(state: _Hovering, snapshot: Snapshot, tuning: ForgedLowBatteryTuning) -> bool:
    """Whether the hover has lasted `hover_duration_before_fault`. With 0, it has from its first snapshot."""
    return snapshot.time - state.started_at >= tuning.hover_duration_before_fault


def _is_hovering(snapshot: Snapshot, tuning: FailsafeTestTuning) -> bool:
    status = snapshot.drone_status
    position = snapshot.position_estimate
    if status is None or position is None:
        return False
    return status.value.is_flying and is_at_take_off_height(
        position.value.z, tuning.take_off_height, tuning.height_tolerance
    )


def _swap_take_snapshot(drone: DroneInterface, take_snapshot: Callable[[float], Snapshot]) -> DroneInterface:
    """`drone` with another `take_snapshot`. A function of its own because pyright doesn't check what `replace` is
    given."""
    return replace(drone, take_snapshot=take_snapshot)
