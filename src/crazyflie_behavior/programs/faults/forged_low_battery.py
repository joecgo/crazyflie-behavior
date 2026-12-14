"""The fault the failsafe program injects (ADR-0041): a forged low battery.

A wrapper around a drone. It hands the safety layer the real snapshot until its
trigger fires (the drone has hovered for a while, or is climbing and is clear
of the floor, ADR-0049), then the same snapshot with both battery readings
replaced by a voltage below the safety pre-check's limit, so the real pre-check
fails at once (ADR-0069) and the real failsafe lands the drone. Every other field stays real, down range
included: the landing uses it for touchdown (ADR-0032). Every call passes
through `FaultDrone` (ADR-0112).

Only the failsafe program uses this. A fitness function lists the programs
that may import from `faults/` (ADR-0041, ADR-0112): the fault must be
unreachable from a game program or a behavior, and never on by default.
"""

import logging
from dataclasses import dataclass, replace
from enum import Enum
from typing import ClassVar

from crazyflie_behavior.behaviors.failsafe_test import FailsafeTestTuning, is_at_take_off_height
from crazyflie_behavior.drone.interface import DroneInterface
from crazyflie_behavior.programs.faults.fault_drone import FaultDrone
from crazyflie_behavior.safety.safety_layer import SafetyTuning
from crazyflie_behavior.snapshot import RangeStatus, Snapshot
from crazyflie_behavior.tuning import TuningGroup, make_overridable_field

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class ForgedLowBatteryTuning(TuningGroup):
    """The forged low battery drone's tuning values (ADR-0115)."""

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


class ForgedLowBatteryDrone(FaultDrone):
    """Passes everything to the drone it wraps, the Crazyflie adapter or the mock, but forges a low battery when its
    trigger fires."""

    def __init__(
        self,
        drone: DroneInterface,
        trigger: FaultTrigger,
        *,
        tuning: ForgedLowBatteryTuning,
        failsafe_test_tuning: FailsafeTestTuning,
    ) -> None:
        """`trigger`: when the fault is injected. `failsafe_test_tuning`: the failsafe test's, for when the drone
        counts as hovering at the take-off height."""
        super().__init__(drone)
        self._trigger = trigger
        self._tuning = tuning
        self._failsafe_test_tuning = failsafe_test_tuning
        self._clear_of_floor_reading_count = 0
        """How many down range readings in a row have been at least `climb_fault_down_range`, while flying."""
        self._last_down_range_arrival: float | None = None
        """The arrival time of the last down range reading counted, so a repeated one isn't counted twice."""
        self._has_climb_trigger_fired = False
        """Whether the climb trigger has fired. Once fired, it stays fired."""
        self._take_off_height: float | None = None
        """The height of the latest take-off sent."""
        self._hover_started_at: float | None = None
        """The snapshot time of the first snapshot that showed the drone hovering at the take-off height."""
        self._has_forged = False

    @property
    def has_forged_battery_voltage(self) -> bool:
        """Whether the fault has been injected: some snapshot went out with a forged battery voltage."""
        return self._has_forged

    def take_snapshot(self, dt: float) -> Snapshot:
        """Also updates the fault trigger: once it has fired, the snapshot's battery readings are forged low
        (ADR-0049)."""
        snapshot = super().take_snapshot(dt)
        if not self._update_fault_trigger(snapshot):
            return snapshot
        battery_voltage = snapshot.battery_voltage
        if battery_voltage is None:
            return snapshot  # nothing to forge: the pre-check fails on its own without a battery voltage
        if not self._has_forged:
            logger.warning("FAULT INJECTED: battery voltage forged")
            self._has_forged = True
        # The snapshot is frozen: this is a copy with the battery readings replaced, keeping the real
        # timestamps. Both are forged, so the pre-check fails at once (ADR-0069).
        previous = snapshot.previous_battery_voltage
        forged_voltage = self._tuning.forged_battery_voltage
        return replace(
            snapshot,
            battery_voltage=replace(battery_voltage, value=forged_voltage),
            previous_battery_voltage=None if previous is None else replace(previous, value=forged_voltage),
        )

    def take_off(self, height: float) -> None:
        self._take_off_height = height
        super().take_off(height)

    def _update_fault_trigger(self, snapshot: Snapshot) -> bool:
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
            self._take_off_height is not None
            and status is not None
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
        if self._take_off_height is None or status is None or position is None:
            return False
        height_tolerance = self._failsafe_test_tuning.height_tolerance
        return status.value.is_flying and is_at_take_off_height(
            position.value.z, self._take_off_height, height_tolerance
        )
