"""The mock adapter, for tests and development: no real drone.

It hands each command to a fake drone with no physics (ADR-0118). A setpoint moves it at once at the setpoint's speed,
and a high-level move flies a straight line at constant speed over the move's duration, then holds its target. It flies
only while its motors run: a level setpoint or a high-level move starts them on an armed drone, as on the drone
(ADR-0039), and a velocity setpoint is ignored on the floor.

Like the real drone, it levels out when velocity setpoints stop arriving, keeping their vertical speed, and drops once
no setpoint has come for `SETPOINT_CUT_MOTORS_AFTER` (ADR-0011): a stream someone forgot to send every tick fails in
tests the way it would in the air. A drone dropped that way is disarmed, so the setpoints that follow can't start its
motors again. Commands it can't carry out, such as a take-off while disarmed, do nothing: the result shows up in the
snapshot.

Each `take_snapshot` copies the telemetry first, then moves the fake drone on and streams every value again. So a
snapshot shows the drone as it was at the end of the previous one, and what a command does shows two ticks later
(ADR-0055). A buzzer command reaches the fake buzzer on the next tick, as a parameter write takes a while to reach the
drone; `disconnect` silences it after the ones still waiting (ADR-0085), and a lost link drops those (ADR-0083).

Its telemetry differs from the drone's in two ways: the status stops saying flying the moment the motors stop, where the
drone's keeps saying flying for about 2 s (ADR-0032); and the battery reading comes every tick, where the drone's comes
once a second, so a low battery lands it about a second early (ADR-0069).

The room is empty: every range reading but the down one is out of range (clear) unless a test sets it with
`set_range_reading`. The floor is flat, and the drone's height on it is `FLOOR_HEIGHT`, where a descent stops. The down
range reads the drone's height, never less than its reading on the floor (ADR-0052). A test can darken the floor with
`set_dark_floor` (no flow below a height), cut the flow with `cut_flow` (ADR-0054), make every value go quiet with
`stop_telemetry`, or lose the link with `lose_link`: from then on `take_snapshot` raises, as the Crazyflie adapter's
does, and so does `disconnect` if no snapshot has (ADR-0084, ADR-0086). A command sent after that still moves the fake
drone, which a real drone wouldn't: the run ends at the next snapshot anyway.
"""

import logging
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from typing import assert_never

from crazyflie_behavior.drone.connection_helpers import (
    ALREADY_CONNECTED_MESSAGE,
    STILL_FLYING_MESSAGE,
    LinkClosure,
    choose_link_closure,
    make_lost_link_message,
)
from crazyflie_behavior.drone.fake_drone import FakeDrone
from crazyflie_behavior.drone.interface import DroneInterface
from crazyflie_behavior.drone.telemetry_buffer import TelemetryBuffer
from crazyflie_behavior.drone_commands import (
    Arm,
    Chirp,
    DroneCommand,
    HighLevelDescent,
    HighLevelMove,
    LevelSetpoint,
    RelativeHighLevelMove,
    ResetEstimate,
    Silence,
    StartTakeOff,
    StopMotors,
    Tone,
    VelocitySetpoint,
)
from crazyflie_behavior.flight_state import FlightState, make_taken_over_flight
from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.snapshot import DroneStatus, RangeDirection, RangeReading, Snapshot
from crazyflie_behavior.timing.clock import Clock

logger = logging.getLogger(__name__)

CHARGED_BATTERY_VOLTAGE = 4.0
"""Volts. A freshly charged Crazyflie battery reads a little above this."""

TAKEN_OVER_HEIGHT = 0.5
"""Meters. How high the fake drone hovers when a rescue landing takes over its flight."""

FLOOR_DOWN_RANGE = 0.02
"""Meters: the down range on the floor. The real drone read 0.019-0.024 m at rest (Bench, 2026-11-04)."""

VELOCITY_UNCERTAINTY_WITH_FLOW = 0.01
"""Meters per second: the velocity uncertainty while flow arrives. An estimate reset's value (ADR-0054)."""
VELOCITY_UNCERTAINTY_WITHOUT_FLOW = 0.5
"""Meters per second: the velocity uncertainty without flow, well over any threshold."""


@dataclass(frozen=True, slots=True)
class _Conditions:
    """What a test has asked for: the battery, the surroundings and the faults. The defaults are a normal flight."""

    battery_voltage: float = CHARGED_BATTERY_VOLTAGE
    fixed_range_readings: Mapping[RangeDirection, RangeReading] = field(
        default_factory=dict[RangeDirection, RangeReading]
    )
    """Each one set by a test. The others read clear, and the down range follows the height."""
    dark_floor_height: float = 0.0
    """Meters: no flow below this height."""
    is_flow_cut: bool = False
    is_telemetry_stopped: bool = False
    is_link_lost: bool = False
    """Once it is, `take_snapshot` raises, so no snapshot shows telemetry from after the loss."""


class MockAdapter:
    """Provides the drone interface with a fake drone (ADR-0118)."""

    def __init__(self, clock: Clock, *, take_over_flight: bool = False) -> None:
        """`take_over_flight`: the rescue landing's setting (ADR-0038). `connect()` then finds the drone armed and
        hovering at `TAKEN_OVER_HEIGHT`, as if a program had been lost with it in the air, so the rescue landing has
        something to land."""
        self._clock = clock
        self._take_over_flight = take_over_flight
        self._telemetry = TelemetryBuffer(clock)
        self.sent_commands: list[DroneCommand] = []
        """Every command sent, in order, for tests to check."""
        self.link_closure: LinkClosure | None = None
        """How `disconnect()` closed the link, for tests to check. None before it, and after a lost link."""
        self.fake_drone = FakeDrone()
        """Where the drone really is, for tests to check. The telemetry shows it later, or not at all."""
        self._is_connected = False
        self._conditions = _Conditions()
        self._is_lost_link_raised = False
        """A snapshot has raised for the lost link, so `disconnect()` doesn't raise for it again."""
        self._buzzer_writes: list[float | None] = []
        """Buzzer commands on their way to the fake buzzer, oldest first: a tone's pitch in hertz, or None."""
        self._playing_tone: float | None = None

    def make_interface(self) -> DroneInterface:
        """This adapter as the drone interface."""
        return DroneInterface(
            connect=self.connect,
            take_snapshot=self.take_snapshot,
            send=self.send,
            disconnect=self.disconnect,
            emergency_stop=self.emergency_stop,
        )

    @property
    def playing_tone(self) -> float | None:
        """Hertz: the tone the fake buzzer plays, or None, for tests to check (ADR-0083)."""
        return self._playing_tone

    # --- Test hooks: set the telemetry a test needs -----------------------------
    # A value set here arrives at once, so a test can set it and then stop the telemetry.

    def set_range_reading(self, direction: RangeDirection, reading: RangeReading) -> None:
        """Fixes one reading from now on. For the down range, that replaces following the height."""
        fixed_range_readings = {**self._conditions.fixed_range_readings, direction: reading}
        self._conditions = replace(self._conditions, fixed_range_readings=fixed_range_readings)
        if not self._conditions.is_telemetry_stopped:
            self._telemetry.write_range_readings({direction: reading}, self._clock.now())

    def set_battery_voltage(self, voltage: float) -> None:
        self._conditions = replace(self._conditions, battery_voltage=voltage)
        if not self._conditions.is_telemetry_stopped:
            self._telemetry.write_battery_voltage(voltage, self._clock.now())

    def set_dark_floor(self, height: float) -> None:
        """No flow below `height` meters from now on, as over a dark floor (ADR-0054)."""
        self._conditions = replace(self._conditions, dark_floor_height=height)
        self._publish_state()

    def cut_flow(self) -> None:
        """A fault: no flow at any height from now on, so the velocity uncertainty is high (ADR-0054)."""
        self._conditions = replace(self._conditions, is_flow_cut=True)
        self._publish_state()

    def stop_telemetry(self) -> None:
        """Stop streaming, as if the link went quiet: every value goes stale from now on."""
        self._conditions = replace(self._conditions, is_telemetry_stopped=True)

    def lose_link(self) -> None:
        """A fault: the link is lost from now on (ADR-0084). The telemetry stops, and the next snapshot raises."""
        self._conditions = replace(self._conditions, is_link_lost=True)
        logger.error("The radio link to the drone was lost: the mock adapter lost it on cue")

    # --- The drone interface ------------------------------------------------------

    def connect(self) -> FlightState:
        if self._is_connected:
            raise RuntimeError(ALREADY_CONNECTED_MESSAGE)
        if self.fake_drone.is_flying and not self._take_over_flight:
            raise RuntimeError(STILL_FLYING_MESSAGE)
        self._is_connected = True
        self.link_closure = None
        if self._take_over_flight:
            self.fake_drone.hover_at(TAKEN_OVER_HEIGHT)
        self._publish_state()
        return make_taken_over_flight(self.take_snapshot(0.0).time) if self._take_over_flight else FlightState()

    def take_snapshot(self, dt: float) -> Snapshot:
        """Copies the telemetry. Then the buzzer commands sent since the last call reach the fake buzzer, the fake drone
        moves on by `dt` under the setpoint or high-level move it's following, and every value is streamed again
        (ADR-0055). Raises after a lost link, as the Crazyflie adapter's does (ADR-0086)."""
        self._raise_if_the_link_is_lost()
        snapshot = self._telemetry.make_snapshot(dt)
        self._deliver_buzzer_writes()
        self.fake_drone.move_on(snapshot.time, dt)
        self._publish_state()
        return snapshot

    def send(self, command: DroneCommand) -> None:
        self.sent_commands.append(command)
        fake_drone = self.fake_drone
        match command:
            case Arm():
                fake_drone.arm()
            case StartTakeOff() | LevelSetpoint():
                fake_drone.send_level_setpoint(command.vertical_speed)
            case VelocitySetpoint():
                fake_drone.send_velocity_setpoint(command.velocity, command.yaw_rate_rad_per_s)
            case HighLevelMove():
                fake_drone.go_to(command.position, command.duration)
            case RelativeHighLevelMove():
                fake_drone.go_to_relative(command.offset, command.duration)
            case HighLevelDescent():
                fake_drone.go_to_relative(Vector3(0.0, 0.0, -command.distance), command.duration, linear=True)
            case StopMotors():
                fake_drone.stop_motors()
            case ResetEstimate():
                fake_drone.reset_estimate()
            case Tone():
                self._buzzer_writes.append(command.pitch)
            case Chirp() | Silence():
                self._buzzer_writes.append(None)  # a chirp stops by itself
            case _:
                assert_never(command)

    def disconnect(self, flight_state: FlightState | None) -> None:
        """Closes as the Crazyflie adapter does, but lands at once where that one sends the last-resort landing, and
        waits for nothing."""
        self._is_connected = False
        if self._conditions.is_link_lost:
            self._buzzer_writes.clear()  # the link closed with them still waiting
            if flight_state is not None:
                logger.error("%s", make_lost_link_message(flight_state))
            if not self._is_lost_link_raised:
                self._raise_if_the_link_is_lost()
            return
        if flight_state is None:
            return
        self.link_closure = choose_link_closure(flight_state)
        if self.link_closure is LinkClosure.LAST_RESORT_LANDING:
            logger.critical("Our landing failed: the mock adapter lands the fake drone at once as a last resort.")
            self.fake_drone.land_at_once()
            self._publish_state()  # the last telemetry, so a test can see where the drone ended up
            return
        # The Crazyflie adapter's silence and its wait: the writes before it reach the drone first (ADR-0085).
        self._deliver_buzzer_writes()
        self._playing_tone = None

    def emergency_stop(self) -> None:
        self.fake_drone.emergency_stop()

    # --- Internals --------------------------------------------------------------

    def _raise_if_the_link_is_lost(self) -> None:
        if self._conditions.is_link_lost:
            self._is_lost_link_raised = True
            raise ConnectionError("The radio link to the drone was lost: the mock adapter lost it on cue")

    def _deliver_buzzer_writes(self) -> None:
        """The buzzer commands on their way reach the fake buzzer, in order, so the last one decides."""
        if self._buzzer_writes:
            self._playing_tone = self._buzzer_writes[-1]
        self._buzzer_writes.clear()

    def _publish_state(self) -> None:
        conditions = self._conditions
        if conditions.is_telemetry_stopped:
            return
        drone_time = self._clock.now()
        drone = self.fake_drone
        range_readings = {
            **dict.fromkeys(RangeDirection, RangeReading.out_of_range()),
            RangeDirection.DOWN: RangeReading.at_distance(max(drone.position.z, FLOOR_DOWN_RANGE)),
            **conditions.fixed_range_readings,
        }
        self._telemetry.write_range_readings(range_readings, drone_time)
        self._telemetry.write_battery_voltage(conditions.battery_voltage, drone_time)
        self._telemetry.write_position_estimate(drone.position, drone_time)
        self._telemetry.write_velocity_estimate(drone.velocity, drone_time)
        has_flow = not conditions.is_flow_cut and drone.position.z >= conditions.dark_floor_height
        uncertainty = VELOCITY_UNCERTAINTY_WITH_FLOW if has_flow else VELOCITY_UNCERTAINTY_WITHOUT_FLOW
        self._telemetry.write_velocity_uncertainty(uncertainty, drone_time)
        self._telemetry.write_drone_status(
            DroneStatus(
                is_armed=drone.is_armed,
                is_flying=drone.is_flying,
                is_crashed=False,
                is_tumbled=False,
                can_arm=self._is_connected and not drone.is_armed and not drone.is_flying,
                is_locked=False,  # the mock never locks (ADR-0058)
            ),
            drone_time,
        )
