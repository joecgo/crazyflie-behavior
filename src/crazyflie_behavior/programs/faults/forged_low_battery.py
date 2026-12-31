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
from typing import ClassVar

from crazyflie_behavior.behaviors.failsafe_test import FailsafeTestTuning
from crazyflie_behavior.behaviors.take_off import is_at_take_off_height
from crazyflie_behavior.drone.interface import DroneInterface
from crazyflie_behavior.safety.limits import SafetyTuning
from crazyflie_behavior.snapshot import RangeStatus, Snapshot
from crazyflie_behavior.tuning import TuningGroup, make_overridable_field

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class ForgedLowBatteryTuning(TuningGroup):
    """The forged low battery's tuning values (ADR-0115)."""

    NAME: ClassVar[str] = "forged_low_battery"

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


class ForgedLowBattery:
    """The fault, with its trigger. `make_fault_drone` puts it into a drone, the Crazyflie adapter's or the mock's."""

    def __init__(
        self, trigger: FaultTrigger, *, tuning: ForgedLowBatteryTuning, failsafe_test_tuning: FailsafeTestTuning
    ) -> None:
        """`trigger`: when the fault is injected. `failsafe_test_tuning`: the failsafe test's, for when the drone
        counts as hovering at the take-off height."""
        self._trigger = trigger
        self._tuning = tuning
        self._failsafe_test_tuning = failsafe_test_tuning
        self._clear_of_floor_reading_count = 0
        """How many down range readings in a row have been at least `climb_fault_down_range`, while flying."""
        self._last_down_range_arrival: float | None = None
        """The arrival time of the last down range reading counted, so a repeated one isn't counted twice."""
        self._has_climb_trigger_fired = False
        """Whether the climb trigger has fired. Once fired, it stays fired."""
        self._hover_started_at: float | None = None
        """The snapshot time of the first snapshot that showed the drone hovering at the take-off height."""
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
        if not self._update_trigger(snapshot):
            return snapshot
        battery_voltage = snapshot.battery_voltage
        if battery_voltage is None:
            return snapshot  # nothing to forge: the pre-check fails on its own without a battery voltage
        if not self._has_forged:
            logger.warning("FAULT INJECTED: battery voltage forged")
            self._has_forged = True
        # Its arrival time too: real reports come only once a second, and by the second one the climb would be over.
        forged = replace(battery_voltage, value=self._tuning.forged_battery_voltage, arrival_time=snapshot.time)
        return replace(snapshot, battery_voltage=forged)

    def _update_trigger(self, snapshot: Snapshot) -> bool:
        """Updates the trigger with this snapshot; returns whether it has fired. Once fired, it stays fired."""
        if self._trigger is FaultTrigger.CLIMB:
            self._update_climb_trigger(snapshot)
            return self._has_climb_trigger_fired
        if self._hover_started_at is None and self._is_hovering(snapshot):
            self._hover_started_at = snapshot.time
        return (
            self._hover_started_at is not None
            and snapshot.time - self._hover_started_at >= self._tuning.hover_duration_before_fault
        )

    def _update_climb_trigger(self, snapshot: Snapshot) -> None:
        status = snapshot.drone_status
        down = snapshot.range_readings.down
        if down is not None:
            if down.arrival_time == self._last_down_range_arrival:
                return  # the same reading as last time: it neither adds to the streak nor breaks it
            self._last_down_range_arrival = down.arrival_time
        is_clear_of_floor = (
            status is not None
            and status.value.is_flying
            and down is not None
            and down.value.status is RangeStatus.DISTANCE
            and down.value.distance is not None
            and down.value.distance >= self._tuning.climb_fault_down_range
        )
        self._clear_of_floor_reading_count = self._clear_of_floor_reading_count + 1 if is_clear_of_floor else 0
        if self._clear_of_floor_reading_count >= self._tuning.climb_fault_readings:
            self._has_climb_trigger_fired = True

    def _is_hovering(self, snapshot: Snapshot) -> bool:
        status = snapshot.drone_status
        position = snapshot.position_estimate
        if status is None or position is None:
            return False
        tuning = self._failsafe_test_tuning
        return status.value.is_flying and is_at_take_off_height(
            position.value.z, tuning.take_off_height, tuning.height_tolerance
        )


def _swap_take_snapshot(drone: DroneInterface, take_snapshot: Callable[[float], Snapshot]) -> DroneInterface:
    """`drone` with another `take_snapshot`. A function of its own because pyright doesn't check what `replace` is
    given."""
    return replace(drone, take_snapshot=take_snapshot)
