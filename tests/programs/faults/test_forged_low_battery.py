"""The forged low battery (ADR-0041, ADR-0049), on a stand-in drone."""

import logging
from dataclasses import replace
from typing import NoReturn

import pytest
from tests.default_tuning import FAILSAFE_TEST_TUNING, FORGED_LOW_BATTERY_TUNING, SAFETY_TUNING
from tests.safety.safety_test_helpers import FLYING, ON_THE_FLOOR

from crazyflie_behavior.drone.interface import DroneInterface
from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.programs.faults.forged_low_battery import (
    FaultTrigger,
    ForgedLowBattery,
    ForgedLowBatteryTuning,
)
from crazyflie_behavior.snapshot import RangeReading, RangeReadings, Snapshot, Stamped

HEIGHT = FAILSAFE_TEST_TUNING.take_off_height
HOVER_DURATION = FORGED_LOW_BATTERY_TUNING.hover_duration_before_fault
REAL_VOLTAGE = 3.9


def _not_used(*_arguments: object) -> NoReturn:
    raise AssertionError("The fault only takes snapshots")


class StandInDrone:
    """Its snapshots show whatever a test sets, with the fault in them."""

    def __init__(self, trigger: FaultTrigger, tuning: ForgedLowBatteryTuning = FORGED_LOW_BATTERY_TUNING) -> None:
        self.status = FLYING
        self.height = HEIGHT
        self.has_battery_voltage = True
        self.down: RangeReading | None = None
        """The down range reading; None means a distance equal to the height."""
        self.down_arrival_time: float | None = None
        """When the down range reading arrived; None means at the snapshot's time (a new reading each time)."""
        self.fault = ForgedLowBattery(trigger, tuning=tuning, failsafe_test_tuning=FAILSAFE_TEST_TUNING)
        self._time = 0.0
        self.interface = DroneInterface(
            connect=_not_used,
            take_snapshot=self._take_snapshot,
            send=_not_used,
            disconnect=_not_used,
            emergency_stop=_not_used,
        )
        self.fault_drone = self.fault.make_fault_drone(self.interface)

    def take_snapshot_at(self, time: float) -> Snapshot:
        """The fault drone's snapshot at `time`."""
        self._time = time
        return self.fault_drone.take_snapshot(0.05)

    def _take_snapshot(self, dt: float) -> Snapshot:
        time = self._time

        def fresh[T](value: T) -> Stamped[T]:
            return Stamped(value, arrival_time=time, drone_time=time)

        down = RangeReading.at_distance(self.height) if self.down is None else self.down
        down_arrival_time = time if self.down_arrival_time is None else self.down_arrival_time
        # The battery's report comes once a second, so its latest is a while old.
        battery_voltage = Stamped(REAL_VOLTAGE, arrival_time=time - 0.7, drone_time=time - 0.7)
        return Snapshot(
            time=time,
            dt=dt,
            position_estimate=fresh(Vector3(0.1, 0.2, self.height)),
            velocity_estimate=fresh(Vector3.ZERO),
            velocity_uncertainty=fresh(0.01),
            range_readings=RangeReadings(None, None, None, None, None, Stamped(down, down_arrival_time, None)),
            battery_voltage=battery_voltage if self.has_battery_voltage else None,
            drone_status=fresh(self.status),
        )


def is_forged(snapshot: Snapshot) -> bool:
    battery_voltage = snapshot.battery_voltage
    return battery_voltage is not None and battery_voltage.value == FORGED_LOW_BATTERY_TUNING.forged_battery_voltage


def test_the_forged_voltage_is_below_the_safety_pre_checks_limit() -> None:
    assert FORGED_LOW_BATTERY_TUNING.forged_battery_voltage < SAFETY_TUNING.low_battery_voltage


def test_a_fault_drone_is_the_real_one_but_for_its_snapshots() -> None:
    drone = StandInDrone(FaultTrigger.HOVER)

    assert replace(drone.fault_drone, take_snapshot=drone.interface.take_snapshot) == drone.interface


# --- The hover trigger (Failsafe high) ------------------------------------------------


@pytest.fixture
def hovering() -> StandInDrone:
    """A drone hovering at the take-off height, seen there first at 1.0 s."""
    drone = StandInDrone(FaultTrigger.HOVER)
    drone.take_snapshot_at(1.0)
    return drone


def test_the_battery_reading_is_the_real_one_until_the_hover_has_lasted(hovering: StandInDrone) -> None:
    just_before = hovering.take_snapshot_at(1.0 + HOVER_DURATION - 0.05)

    assert just_before == hovering.interface.take_snapshot(0.05)
    assert not hovering.fault.has_forged


def test_only_the_battery_reading_is_forged_as_a_new_report_on_every_tick(hovering: StandInDrone) -> None:
    """The pre-check needs two low reports. Real ones come once a second: too slow for a climb of half a second."""
    for time in (1.0 + HOVER_DURATION, 1.05 + HOVER_DURATION):
        snapshot = hovering.take_snapshot_at(time)

        real = hovering.interface.take_snapshot(0.05)
        assert snapshot.battery_voltage is not None
        assert snapshot.battery_voltage.value == FORGED_LOW_BATTERY_TUNING.forged_battery_voltage
        assert snapshot.battery_voltage.arrival_time == time
        assert replace(snapshot, battery_voltage=real.battery_voltage) == real
    assert hovering.fault.has_forged


def test_it_logs_one_warning_when_the_fault_is_injected_not_one_per_snapshot(
    hovering: StandInDrone, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.WARNING):
        for tick in range(5):
            hovering.take_snapshot_at(1.0 + HOVER_DURATION + tick * 0.05)

    assert caplog.messages == ["FAULT INJECTED: battery voltage forged"]


def test_the_hover_is_counted_from_reaching_the_height_not_from_the_take_off() -> None:
    drone = StandInDrone(FaultTrigger.HOVER)
    drone.height = 0.2  # still climbing, and clear of the floor
    drone.take_snapshot_at(1.0)
    assert not is_forged(drone.take_snapshot_at(1.0 + HOVER_DURATION))
    drone.height = HEIGHT  # arrives at 10 s
    drone.take_snapshot_at(10.0)

    still_real = drone.take_snapshot_at(10.0 + HOVER_DURATION - 0.05)
    forged_now = drone.take_snapshot_at(10.0 + HOVER_DURATION)

    assert not is_forged(still_real)
    assert is_forged(forged_now)


def test_the_hover_duration_can_be_set() -> None:
    drone = StandInDrone(FaultTrigger.HOVER, replace(FORGED_LOW_BATTERY_TUNING, hover_duration_before_fault=0.5))
    drone.take_snapshot_at(1.0)

    assert not is_forged(drone.take_snapshot_at(1.45))
    assert is_forged(drone.take_snapshot_at(1.5))


def test_a_missing_battery_voltage_is_left_missing_for_the_pre_check_to_fail_on(hovering: StandInDrone) -> None:
    hovering.has_battery_voltage = False

    snapshot = hovering.take_snapshot_at(1.0 + HOVER_DURATION)

    assert snapshot.battery_voltage is None
    assert not hovering.fault.has_forged


def test_the_failsafe_test_waits_longer_than_the_hover_before_the_fault() -> None:
    # Otherwise the failsafe test gives up and lands before the fault is ever injected (ADR-0041).
    assert FAILSAFE_TEST_TUNING.hover_time_limit > HOVER_DURATION


@pytest.mark.parametrize("trigger", FaultTrigger)
def test_neither_trigger_fires_while_the_status_says_not_flying(trigger: FaultTrigger) -> None:
    drone = StandInDrone(trigger)
    drone.status = ON_THE_FLOOR

    snapshots = [drone.take_snapshot_at(1.0 + tick) for tick in range(10)]

    assert not any(is_forged(snapshot) for snapshot in snapshots)


# --- The climb trigger (Failsafe low, ADR-0049) ---------------------------------------

READINGS_IN_A_ROW = FORGED_LOW_BATTERY_TUNING.climb_fault_readings
CLEAR_OF_THE_FLOOR = FORGED_LOW_BATTERY_TUNING.climb_fault_down_range


@pytest.fixture
def climbing() -> StandInDrone:
    """A drone climbing, far below the take-off height, its down range just clear of the floor."""
    drone = StandInDrone(FaultTrigger.CLIMB)
    drone.height = CLEAR_OF_THE_FLOOR
    return drone


def take_snapshots(drone: StandInDrone, count: int, start: float = 1.0) -> list[bool]:
    """Whether each of `count` snapshots, a tick apart, has a forged battery voltage."""
    return [is_forged(drone.take_snapshot_at(start + tick * 0.05)) for tick in range(count)]


def test_the_climb_trigger_fires_once_enough_readings_in_a_row_are_clear_of_the_floor(climbing: StandInDrone) -> None:
    climbing.height = 0.02
    assert take_snapshots(climbing, 5) == [False] * 5
    climbing.height = CLEAR_OF_THE_FLOOR

    assert take_snapshots(climbing, READINGS_IN_A_ROW, start=2.0) == [False] * (READINGS_IN_A_ROW - 1) + [True]
    assert climbing.fault.has_forged


def test_one_reading_below_the_floor_limit_starts_the_count_again(climbing: StandInDrone) -> None:
    climbing.take_snapshot_at(1.0)
    climbing.height = CLEAR_OF_THE_FLOOR - 0.01
    climbing.take_snapshot_at(1.05)
    climbing.height = CLEAR_OF_THE_FLOOR

    assert take_snapshots(climbing, READINGS_IN_A_ROW, start=2.0) == [False] * (READINGS_IN_A_ROW - 1) + [True]


def test_a_reading_repeated_in_later_snapshots_counts_once(climbing: StandInDrone) -> None:
    """A late reading can show up in two snapshots: it is still one sample."""
    climbing.down_arrival_time = 1.0

    assert not any(take_snapshots(climbing, 5))


@pytest.mark.parametrize(
    "down",
    [RangeReading.out_of_range(), RangeReading.invalid(), RangeReading.at_distance(CLEAR_OF_THE_FLOOR - 0.001)],
    ids=["out of range", "invalid", "just below the limit"],
)
def test_a_down_range_that_isnt_clear_of_the_floor_never_fires_it(down: RangeReading, climbing: StandInDrone) -> None:
    climbing.down = down

    assert not any(take_snapshots(climbing, 10))


def test_once_the_climb_trigger_fires_the_battery_stays_forged_even_back_near_the_floor(climbing: StandInDrone) -> None:
    """The landing comes back down through the trigger's range: the trigger must not let the real battery back in."""
    take_snapshots(climbing, READINGS_IN_A_ROW)
    climbing.height = 0.02

    assert is_forged(climbing.take_snapshot_at(2.0))


def test_the_climb_trigger_needs_more_than_one_reading() -> None:
    # One reading is one possibly bad sample (ADR-0049).
    assert READINGS_IN_A_ROW >= 2
