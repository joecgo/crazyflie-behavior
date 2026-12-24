"""The forged low battery wrapper (ADR-0041, ADR-0049), around a stand-in drone."""

import logging
from dataclasses import replace

import pytest
from tests.default_tuning import FAILSAFE_TEST_TUNING, FORGED_LOW_BATTERY_TUNING, SAFETY_TUNING
from tests.safety.safety_test_helpers import tick_context

from crazyflie_behavior.drone.interface import DroneInterface
from crazyflie_behavior.flight_state import FlightState
from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.programs.faults.forged_low_battery import FaultTrigger, ForgedLowBatteryDrone
from crazyflie_behavior.safety.rules import get_safety_pre_check_failures
from crazyflie_behavior.snapshot import (
    DroneStatus,
    RangeReading,
    RangeReadings,
    Snapshot,
    Stamped,
)
from crazyflie_behavior.take_off_and_landing_events import TakeOffAndLandingEvent

HEIGHT = 0.5
FLYING = DroneStatus(is_armed=True, is_flying=True, is_crashed=False, is_tumbled=False, can_arm=False, is_locked=False)
ON_THE_FLOOR = replace(FLYING, is_flying=False)


class StandInDrone(DroneInterface):
    """Records the commands it gets and returns whatever snapshot it was told to."""

    def __init__(self) -> None:
        self.calls: list[str] = []
        self.time = 0.0
        """The time its next snapshot is taken at, as if read from a clock."""
        self.status = FLYING
        self.height = HEIGHT
        self.battery_voltage: Stamped[float] | None = Stamped(3.9, arrival_time=0.0, drone_time=None)
        self.previous_battery_voltage: float | None = 3.95
        """The previous battery reading's value; it arrives a second before the snapshot's time."""
        self.down: RangeReading | None = None
        """The down range reading; None means a distance equal to the height."""
        self.down_arrival_time: float | None = None
        """When the down range reading arrived; None means at the snapshot's time (a new reading each time)."""
        self.updated_with: list[Snapshot] = []
        """The snapshot of each take-off and landing update, in order."""

    def connect(self) -> None:
        self.calls.append("connect")

    def disconnect(self) -> None:
        self.calls.append("disconnect")

    def update_take_off_and_landing(self, snapshot: Snapshot) -> None:
        self.updated_with.append(snapshot)

    def get_flight_state(self) -> FlightState:
        return FlightState()

    def drain_events(self) -> tuple[TakeOffAndLandingEvent, ...]:
        return ()

    def arm(self) -> None:
        self.calls.append("arm")

    def disarm(self) -> None:
        self.calls.append("disarm")

    def take_off(self, height: float) -> None:
        self.calls.append(f"take_off {height}")

    def land(self) -> None:
        self.calls.append("land")

    def set_velocity(self, velocity: Vector3, yaw_rate_rad_per_s: float = 0.0) -> None:
        self.calls.append(f"set_velocity {velocity} {yaw_rate_rad_per_s}")

    def move_to(self, position: Vector3, duration: float) -> None:
        self.calls.append(f"move_to {position} {duration}")

    def hover(self) -> None:
        self.calls.append("hover")

    def emergency_stop(self) -> None:
        self.calls.append("emergency_stop")

    def reset_estimate(self) -> None:
        self.calls.append("reset_estimate")

    def chirp(self) -> None:
        self.calls.append("chirp")

    def play_tone(self, pitch: float) -> None:
        self.calls.append(f"play_tone {pitch}")

    def silence(self) -> None:
        self.calls.append("silence")

    def take_snapshot(self, dt: float) -> Snapshot:
        time = self.time

        def fresh[T](value: T) -> Stamped[T]:
            return Stamped(value, arrival_time=time, drone_time=time)

        return Snapshot(
            time=time,
            dt=dt,
            position_estimate=fresh(Vector3(0.1, 0.2, self.height)),
            velocity_estimate=fresh(Vector3.ZERO),
            velocity_uncertainty=fresh(0.01),
            range_readings=RangeReadings(None, None, None, None, None, self._down_reading(time)),
            battery_voltage=None if self.battery_voltage is None else fresh(self.battery_voltage.value),
            previous_battery_voltage=(
                None
                if self.previous_battery_voltage is None
                else Stamped(self.previous_battery_voltage, arrival_time=time - 1.0, drone_time=time - 1.0)
            ),
            drone_status=fresh(self.status),
        )

    def _down_reading(self, time: float) -> Stamped[RangeReading]:
        reading = RangeReading.at_distance(self.height) if self.down is None else self.down
        arrival_time = time if self.down_arrival_time is None else self.down_arrival_time
        return Stamped(reading, arrival_time=arrival_time, drone_time=arrival_time)


def snapshot_at(time: float, stand_in: StandInDrone, drone: DroneInterface | None = None) -> Snapshot:
    """The snapshot `drone` (the stand-in itself if None) returns when the stand-in's clock reads `time`."""
    stand_in.time = time
    return (drone if drone is not None else stand_in).take_snapshot(0.05)


def forged(snapshot: Snapshot) -> bool:
    return (
        snapshot.battery_voltage is not None
        and snapshot.battery_voltage.value == FORGED_LOW_BATTERY_TUNING.forged_battery_voltage
    )


def test_the_forged_voltage_is_below_the_safety_pre_checks_limit() -> None:
    assert FORGED_LOW_BATTERY_TUNING.forged_battery_voltage < SAFETY_TUNING.low_battery_voltage


def hovered_drone() -> tuple[StandInDrone, ForgedLowBatteryDrone]:
    """A wrapped drone that took off and is hovering at the height from tick time 1.0 s."""
    stand_in = StandInDrone()
    forged_drone = ForgedLowBatteryDrone(
        stand_in, FaultTrigger.HOVER, tuning=FORGED_LOW_BATTERY_TUNING, failsafe_test_tuning=FAILSAFE_TEST_TUNING
    )
    forged_drone.take_off(HEIGHT)
    snapshot_at(1.0, stand_in, forged_drone)
    return stand_in, forged_drone


def test_snapshots_are_the_real_ones_until_the_drone_has_hovered_for_the_hover_duration() -> None:
    stand_in, forged_drone = hovered_drone()

    just_before = snapshot_at(
        1.0 + FORGED_LOW_BATTERY_TUNING.hover_duration_before_fault - 0.05, stand_in, forged_drone
    )

    assert just_before == snapshot_at(1.0 + FORGED_LOW_BATTERY_TUNING.hover_duration_before_fault - 0.05, stand_in)
    assert not forged_drone.has_forged_battery_voltage


def test_after_the_hover_duration_both_battery_readings_are_forged_and_nothing_else() -> None:
    stand_in, forged_drone = hovered_drone()
    time = 1.0 + FORGED_LOW_BATTERY_TUNING.hover_duration_before_fault
    real = snapshot_at(time, stand_in)

    snapshot = snapshot_at(time, stand_in, forged_drone)

    assert forged_drone.has_forged_battery_voltage
    assert snapshot.battery_voltage is not None
    assert real.battery_voltage is not None
    assert snapshot.battery_voltage.value == FORGED_LOW_BATTERY_TUNING.forged_battery_voltage
    # The timestamps stay real, so the forged value is as fresh as the real one: only its value is a lie.
    assert snapshot.battery_voltage.arrival_time == real.battery_voltage.arrival_time
    # The previous reading is forged too, so the pre-check fails at once (ADR-0069).
    assert snapshot.previous_battery_voltage is not None
    assert real.previous_battery_voltage is not None
    assert snapshot.previous_battery_voltage.value == FORGED_LOW_BATTERY_TUNING.forged_battery_voltage
    assert snapshot.previous_battery_voltage.arrival_time == real.previous_battery_voltage.arrival_time
    every_other_field_real = replace(
        snapshot, battery_voltage=real.battery_voltage, previous_battery_voltage=real.previous_battery_voltage
    )
    assert every_other_field_real == real
    assert real.battery_voltage.value == 3.9  # the real snapshot isn't modified
    assert real.previous_battery_voltage.value == 3.95


def test_the_forged_snapshot_fails_the_real_safety_pre_check_for_the_battery_only() -> None:
    stand_in, forged_drone = hovered_drone()
    time = 1.0 + FORGED_LOW_BATTERY_TUNING.hover_duration_before_fault

    real_failures = get_safety_pre_check_failures(tick_context(snapshot_at(time, stand_in)))
    forged_failures = get_safety_pre_check_failures(tick_context(snapshot_at(time, stand_in, forged_drone)))

    assert real_failures == []
    assert len(forged_failures) == 1
    assert forged_failures[0].startswith("battery at 3.00 V")


def test_it_logs_one_warning_when_the_fault_is_injected_not_one_per_snapshot(
    caplog: pytest.LogCaptureFixture,
) -> None:
    stand_in, forged_drone = hovered_drone()

    with caplog.at_level(logging.WARNING):
        for tick in range(5):
            snapshot_at(
                1.0 + FORGED_LOW_BATTERY_TUNING.hover_duration_before_fault + tick * 0.05, stand_in, forged_drone
            )

    assert [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING] == [
        "FAULT INJECTED: battery voltage forged"
    ]


def test_the_battery_stays_forged_in_every_later_snapshot() -> None:
    stand_in, forged_drone = hovered_drone()

    snapshots = [
        snapshot_at(1.0 + FORGED_LOW_BATTERY_TUNING.hover_duration_before_fault + tick * 0.05, stand_in, forged_drone)
        for tick in range(3)
    ]

    assert all(forged(snapshot) for snapshot in snapshots)


def test_nothing_is_forged_before_a_take_off() -> None:
    stand_in = StandInDrone()
    forged_drone = ForgedLowBatteryDrone(
        stand_in, FaultTrigger.HOVER, tuning=FORGED_LOW_BATTERY_TUNING, failsafe_test_tuning=FAILSAFE_TEST_TUNING
    )

    snapshot = snapshot_at(100.0, stand_in, forged_drone)

    assert not forged(snapshot)


def test_the_hover_is_counted_from_reaching_the_height_not_from_the_take_off() -> None:
    stand_in = StandInDrone()
    forged_drone = ForgedLowBatteryDrone(
        stand_in, FaultTrigger.HOVER, tuning=FORGED_LOW_BATTERY_TUNING, failsafe_test_tuning=FAILSAFE_TEST_TUNING
    )
    forged_drone.take_off(HEIGHT)
    stand_in.height = 0.2  # still climbing
    snapshot_at(1.0, stand_in, forged_drone)
    snapshot_at(1.0 + FORGED_LOW_BATTERY_TUNING.hover_duration_before_fault, stand_in, forged_drone)
    stand_in.height = HEIGHT  # arrives at 10 s
    snapshot_at(10.0, stand_in, forged_drone)

    still_real = snapshot_at(
        10.0 + FORGED_LOW_BATTERY_TUNING.hover_duration_before_fault - 0.05, stand_in, forged_drone
    )
    forged_now = snapshot_at(10.0 + FORGED_LOW_BATTERY_TUNING.hover_duration_before_fault, stand_in, forged_drone)

    assert not forged(still_real)
    assert forged(forged_now)


def test_a_drone_the_status_says_is_on_the_floor_is_not_hovering() -> None:
    stand_in = StandInDrone()
    stand_in.status = ON_THE_FLOOR
    forged_drone = ForgedLowBatteryDrone(
        stand_in, FaultTrigger.HOVER, tuning=FORGED_LOW_BATTERY_TUNING, failsafe_test_tuning=FAILSAFE_TEST_TUNING
    )
    forged_drone.take_off(HEIGHT)

    snapshots = [snapshot_at(tick * 1.0, stand_in, forged_drone) for tick in range(10)]

    assert not any(forged(snapshot) for snapshot in snapshots)


def test_the_hover_duration_can_be_set() -> None:
    stand_in = StandInDrone()
    forged_drone = ForgedLowBatteryDrone(
        stand_in,
        FaultTrigger.HOVER,
        tuning=replace(FORGED_LOW_BATTERY_TUNING, hover_duration_before_fault=0.5),
        failsafe_test_tuning=FAILSAFE_TEST_TUNING,
    )
    forged_drone.take_off(HEIGHT)
    snapshot_at(1.0, stand_in, forged_drone)

    assert not forged(snapshot_at(1.45, stand_in, forged_drone))
    assert forged(snapshot_at(1.5, stand_in, forged_drone))


def test_a_missing_battery_voltage_is_left_missing_for_the_pre_check_to_fail_on() -> None:
    stand_in = StandInDrone()
    stand_in.battery_voltage = None
    forged_drone = ForgedLowBatteryDrone(
        stand_in,
        FaultTrigger.HOVER,
        tuning=replace(FORGED_LOW_BATTERY_TUNING, hover_duration_before_fault=0.0),
        failsafe_test_tuning=FAILSAFE_TEST_TUNING,
    )
    forged_drone.take_off(HEIGHT)

    snapshot = snapshot_at(1.0, stand_in, forged_drone)

    assert snapshot.battery_voltage is None
    assert not forged_drone.has_forged_battery_voltage


def test_a_missing_previous_battery_reading_is_left_missing_and_the_forged_one_fails_alone() -> None:
    stand_in, forged_drone = hovered_drone()
    stand_in.previous_battery_voltage = None

    snapshot = snapshot_at(1.0 + FORGED_LOW_BATTERY_TUNING.hover_duration_before_fault, stand_in, forged_drone)

    assert snapshot.previous_battery_voltage is None
    assert forged(snapshot)
    assert get_safety_pre_check_failures(tick_context(snapshot))[0].startswith("battery at 3.00 V")


def test_every_command_goes_to_the_real_drone_unchanged() -> None:
    stand_in = StandInDrone()
    forged_drone = ForgedLowBatteryDrone(
        stand_in, FaultTrigger.HOVER, tuning=FORGED_LOW_BATTERY_TUNING, failsafe_test_tuning=FAILSAFE_TEST_TUNING
    )

    forged_drone.connect()
    forged_drone.arm()
    forged_drone.take_off(0.5)
    forged_drone.set_velocity(Vector3(0.1, 0.0, 0.0), 0.2)
    forged_drone.move_to(Vector3(1.0, 0.0, 0.5), 2.0)
    forged_drone.hover()
    forged_drone.land()
    forged_drone.disarm()
    forged_drone.emergency_stop()
    forged_drone.chirp()
    forged_drone.play_tone(523.25)
    forged_drone.silence()
    forged_drone.disconnect()

    assert stand_in.calls == [
        "connect",
        "arm",
        "take_off 0.5",
        f"set_velocity {Vector3(0.1, 0.0, 0.0)} 0.2",
        f"move_to {Vector3(1.0, 0.0, 0.5)} 2.0",
        "hover",
        "land",
        "disarm",
        "emergency_stop",
        "chirp",
        "play_tone 523.25",
        "silence",
        "disconnect",
    ]


def test_the_take_off_and_landing_update_goes_to_the_real_drone_with_the_snapshot_it_was_given() -> None:
    stand_in, forged_drone = hovered_drone()
    forged_snapshot = snapshot_at(1.0 + FORGED_LOW_BATTERY_TUNING.hover_duration_before_fault, stand_in, forged_drone)
    assert forged(forged_snapshot)

    forged_drone.update_take_off_and_landing(forged_snapshot)

    assert stand_in.updated_with == [forged_snapshot]


def test_the_failsafe_test_waits_longer_than_the_hover_before_the_fault() -> None:
    # Otherwise the failsafe test gives up and lands before the fault is ever injected (ADR-0041).
    assert FAILSAFE_TEST_TUNING.hover_time_limit > FORGED_LOW_BATTERY_TUNING.hover_duration_before_fault


# --- The climb trigger (Failsafe low, ADR-0049) ---------------------------------------


def climbing_drone(height: float = 0.02) -> tuple[StandInDrone, ForgedLowBatteryDrone]:
    """A wrapped drone with the climb trigger, a take-off sent, flying at `height` (meters)."""
    stand_in = StandInDrone()
    stand_in.height = height
    forged_drone = ForgedLowBatteryDrone(
        stand_in, FaultTrigger.CLIMB, tuning=FORGED_LOW_BATTERY_TUNING, failsafe_test_tuning=FAILSAFE_TEST_TUNING
    )
    forged_drone.take_off(HEIGHT)
    return stand_in, forged_drone


def test_the_climb_trigger_forges_once_the_down_range_has_cleared_the_floor_for_the_readings_in_a_row() -> None:
    stand_in, forged_drone = climbing_drone()
    snapshot_at(1.0, stand_in, forged_drone)
    stand_in.height = FORGED_LOW_BATTERY_TUNING.climb_fault_down_range

    in_a_row = [
        snapshot_at(1.0 + tick * 0.05, stand_in, forged_drone)
        for tick in range(1, FORGED_LOW_BATTERY_TUNING.climb_fault_readings + 1)
    ]

    assert not any(forged(snapshot) for snapshot in in_a_row[:-1])
    assert forged(in_a_row[-1])
    assert forged_drone.has_forged_battery_voltage


def test_the_climb_trigger_does_not_wait_for_the_take_off_height_or_a_hover() -> None:
    stand_in, forged_drone = climbing_drone(height=0.12)  # far below the 0.5 m take-off height

    snapshots = [
        snapshot_at(1.0 + tick * 0.05, stand_in, forged_drone)
        for tick in range(FORGED_LOW_BATTERY_TUNING.climb_fault_readings)
    ]

    assert forged(snapshots[-1])


def test_one_reading_below_the_floor_limit_starts_the_count_again() -> None:
    stand_in, forged_drone = climbing_drone(height=0.2)
    snapshot_at(1.0, stand_in, forged_drone)
    stand_in.height = FORGED_LOW_BATTERY_TUNING.climb_fault_down_range - 0.01  # one low reading breaks the run
    snapshot_at(1.05, stand_in, forged_drone)
    stand_in.height = 0.2

    snapshots = [
        snapshot_at(1.05 + tick * 0.05, stand_in, forged_drone)
        for tick in range(1, FORGED_LOW_BATTERY_TUNING.climb_fault_readings + 1)
    ]

    assert not any(forged(snapshot) for snapshot in snapshots[:-1])
    assert forged(snapshots[-1])


def test_a_reading_repeated_in_later_snapshots_counts_once() -> None:
    """A late reading can show up in two snapshots: it is still one sample."""
    stand_in, forged_drone = climbing_drone(height=0.2)
    stand_in.down_arrival_time = 1.0

    snapshots = [snapshot_at(1.0 + tick * 0.05, stand_in, forged_drone) for tick in range(5)]

    assert not any(forged(snapshot) for snapshot in snapshots)


@pytest.mark.parametrize(
    "down",
    [
        RangeReading.out_of_range(),
        RangeReading.invalid(),
        RangeReading.at_distance(FORGED_LOW_BATTERY_TUNING.climb_fault_down_range - 0.001),
    ],
    ids=["out of range", "invalid", "just below the limit"],
)
def test_a_down_range_that_isnt_clear_of_the_floor_never_fires_it(down: RangeReading) -> None:
    stand_in, forged_drone = climbing_drone(height=0.2)
    stand_in.down = down

    snapshots = [snapshot_at(1.0 + tick * 0.05, stand_in, forged_drone) for tick in range(10)]

    assert not any(forged(snapshot) for snapshot in snapshots)


def test_the_climb_trigger_needs_a_take_off_sent() -> None:
    stand_in = StandInDrone()
    stand_in.height = 0.2
    forged_drone = ForgedLowBatteryDrone(
        stand_in, FaultTrigger.CLIMB, tuning=FORGED_LOW_BATTERY_TUNING, failsafe_test_tuning=FAILSAFE_TEST_TUNING
    )

    snapshots = [snapshot_at(1.0 + tick * 0.05, stand_in, forged_drone) for tick in range(10)]

    assert not any(forged(snapshot) for snapshot in snapshots)


def test_the_climb_trigger_needs_the_status_to_say_flying() -> None:
    stand_in, forged_drone = climbing_drone(height=0.2)
    stand_in.status = ON_THE_FLOOR

    snapshots = [snapshot_at(1.0 + tick * 0.05, stand_in, forged_drone) for tick in range(10)]

    assert not any(forged(snapshot) for snapshot in snapshots)


def test_once_the_climb_trigger_fires_the_battery_stays_forged_even_back_near_the_floor() -> None:
    """The landing comes back down through the trigger's range: the trigger must not let the real battery back in."""
    stand_in, forged_drone = climbing_drone(height=0.2)
    for tick in range(FORGED_LOW_BATTERY_TUNING.climb_fault_readings):
        snapshot_at(1.0 + tick * 0.05, stand_in, forged_drone)
    stand_in.height = 0.02

    later = snapshot_at(2.0, stand_in, forged_drone)

    assert forged(later)


def test_the_hover_trigger_ignores_the_down_range_while_climbing() -> None:
    stand_in = StandInDrone()
    stand_in.height = 0.2  # clear of the floor, below the take-off height
    forged_drone = ForgedLowBatteryDrone(
        stand_in, FaultTrigger.HOVER, tuning=FORGED_LOW_BATTERY_TUNING, failsafe_test_tuning=FAILSAFE_TEST_TUNING
    )
    forged_drone.take_off(HEIGHT)

    snapshots = [snapshot_at(1.0 + tick * 0.05, stand_in, forged_drone) for tick in range(10)]

    assert not any(forged(snapshot) for snapshot in snapshots)


def test_the_climb_trigger_needs_more_than_one_reading() -> None:
    # One reading is one possibly bad sample (ADR-0049).
    assert FORGED_LOW_BATTERY_TUNING.climb_fault_readings >= 2
