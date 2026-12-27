"""The mock adapter, for tests and development: no real drone.

It runs the Crazyflie adapter's take-off and landing code (`TakeOffAndLanding`) on a fake drone that satisfies
`FlightCommands`, and forwards to it as the Crazyflie adapter does (ADR-0118). So the initial climb, the hand-over,
the landing approach, the final descent and "possibly flying" are the real code's, with that adapter's take-off and
landing tuning group and the run's reading limits (ADR-0115). A test can darken the floor with `set_dark_floor` (no
flow below a height) or cut the flow with `cut_flow`: the velocity uncertainty is then high (ADR-0054).

The fake drone has no physics. A setpoint moves it at once at the setpoint's speed (`set_velocity`, and the level
setpoints of the initial climb and the final descent), and a high-level move (`move_to`, hover, and take-off and
landing's own moves) flies a straight line at constant speed over the move's duration, then holds its target
(ADR-0118). It flies only while its motors run: a level setpoint or a high-level move starts them on an armed drone,
as on the drone (ADR-0039), and a velocity setpoint is ignored on the floor.

Its telemetry differs in two ways: the status stops saying flying the moment the motors stop, where the drone's keeps
saying flying for about 2 s (ADR-0032); and the battery reading comes every tick, where the drone's comes once a
second, so a low battery lands it about a second early (ADR-0069). The estimate reset is ignored while the drone is
possibly flying, as in the Crazyflie adapter.

`update_take_off_and_landing` moves the fake drone by the snapshot's `dt`, under the setpoint or high-level move it's
following, then
runs take-off and landing's update, and streams every value again. So a snapshot shows the drone as it was at the end
of the previous tick (ADR-0055). The update takes its time from the snapshot, and the commands after it take theirs
from the same snapshot, as the Crazyflie adapter's do (ADR-0104).

Every command but `emergency_stop` raises `RuntimeError` until the first `update_take_off_and_landing()` after
`connect()`, as the Crazyflie adapter's do (ADR-0104).

Like real hardware, it ignores commands it can't carry out (e.g. taking off while disarmed) instead of raising; the
result shows up in the snapshot.

Also like real hardware, it levels out when velocity setpoints stop arriving, keeping their vertical speed, and drops
once they've stopped for `SETPOINT_CUT_MOTORS_AFTER` (ADR-0011): a stream someone forgot to send every tick fails in
tests the way it would in the air. A drone dropped that way is disarmed, so the setpoints that follow can't start its
motors again.

The room is empty: every range reading but the down one is out of range (clear) unless a test sets it with
`set_range_reading`. The floor is flat, and the drone's height on it is `FLOOR_HEIGHT`, where a descent stops. The
down range reads the drone's height, never less than its reading on the floor (ADR-0052). The mock streams every value
again each tick, until a test makes it go quiet with `stop_telemetry`.

`disconnect()` lands at once a drone that take-off and landing counts as airborne, where the Crazyflie adapter lands it
from snapshots of its own (ADR-0118). `connect()` refuses a drone still in the air unless it takes over the flight, as
the Crazyflie adapter does (ADR-0038).

A test can lose the link with `lose_link`: from then on `take_snapshot()` raises, as the Crazyflie adapter's does, and
so does `disconnect()` if no snapshot has (ADR-0084, ADR-0086). A command sent after that still moves or stops the
fake drone, which a real drone wouldn't: the run ends at the next snapshot anyway. A buzzer command reaches the fake
buzzer on the next tick, as a parameter write takes a while to reach the drone; `disconnect()` silences it after the
ones still waiting (ADR-0085), and a lost link drops those (ADR-0083).
"""

import logging
import math

from crazyflie_behavior.drone.crazyflie.take_off_and_landing import TakeOffAndLanding
from crazyflie_behavior.drone.fake_drone import FakeDrone
from crazyflie_behavior.drone.first_snapshot import after_first_snapshot
from crazyflie_behavior.drone.interface import DroneInterface
from crazyflie_behavior.drone.telemetry_buffer import TelemetryBuffer
from crazyflie_behavior.flight_state import FlightState, HighLevelMove, RelativeHighLevelMove, VelocitySetpoint
from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.log_helpers import Streak
from crazyflie_behavior.reading_limits import ReadingLimits
from crazyflie_behavior.snapshot import DroneStatus, RangeDirection, RangeReading, Snapshot
from crazyflie_behavior.take_off_and_landing_events import TakeOffAndLandingEvent
from crazyflie_behavior.take_off_and_landing_tuning import TakeOffAndLandingTuning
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


class MockAdapter(DroneInterface):
    """Runs the Crazyflie adapter's take-off and landing code on a fake drone (ADR-0118)."""

    def __init__(
        self,
        clock: Clock,
        *,
        reading_limits: ReadingLimits,
        take_off_and_landing_tuning: TakeOffAndLandingTuning,
        take_over_flight: bool = False,
    ) -> None:
        """`reading_limits` and `take_off_and_landing_tuning`: the run's, which the Crazyflie adapter would have
        (ADR-0115).

        `take_over_flight`: the rescue landing's setting (ADR-0038). `connect()` then finds the
        drone armed and hovering at `TAKEN_OVER_HEIGHT`, as if a program had been lost with it
        in the air, so the rescue landing has something to land."""
        self._clock = clock
        self._reading_limits = reading_limits
        self._tuning = take_off_and_landing_tuning
        self._take_over_flight = take_over_flight
        self._telemetry = TelemetryBuffer(clock)
        # Names of the commands received, in order, for tests to check, with connect and disconnect, and a land
        # that `disconnect()` adds itself.
        self.command_log: list[str] = []
        self.tone_pitches: list[float] = []
        """Hertz: the pitch of each tone received, in order, for tests to check. The buzzer makes no sound."""
        self._is_connected = False
        self._fake_drone = FakeDrone()
        self._build_take_off_and_landing_and_streaks()
        self._range_readings = dict.fromkeys(RangeDirection, RangeReading.out_of_range())
        self._is_down_range_set_by_test = False
        """Once a test sets the down range, it stays as set instead of following the height."""
        self._battery_voltage = CHARGED_BATTERY_VOLTAGE
        self._is_telemetry_streaming = True
        self._dark_floor_height = 0.0
        """Meters: no flow below this height."""
        self._is_flow_cut = False
        self._is_link_lost = False
        self._is_lost_link_raised = False
        """A snapshot has raised for the lost link, so `disconnect()` doesn't raise for it again."""
        self._buzzer_writes: list[float | None] = []
        """Buzzer commands on their way to the fake buzzer, oldest first: a tone's pitch in hertz, or None."""
        self._playing_tone: float | None = None

    def _build_take_off_and_landing_and_streaks(self) -> None:
        """A fresh take-off and landing and fresh streaks, as the Crazyflie adapter builds at each `connect()`
        (ADR-0093). The fake drone stays: it's the drone, not a part of the adapter."""
        self._take_off_and_landing = TakeOffAndLanding(
            self._fake_drone, reading_limits=self._reading_limits, tuning=self._tuning
        )
        """Take-off and landing (ADR-0118), with no flight under way and no snapshot, so every drone interface command
        but the emergency stop raises until the first tick (ADR-0104)."""
        self._ignored_on_the_floor_streak = Streak()
        """Hovers and moves ignored while `is_possibly_flying` is false: the log line comes once per streak."""
        self._ignored_estimate_reset_streak = Streak()
        """Estimate resets ignored because the drone is possibly flying: the warning comes once per streak."""

    @property
    def playing_tone(self) -> float | None:
        """Hertz: the tone the fake buzzer plays, or None, for tests to check (ADR-0083)."""
        return self._playing_tone

    # --- Test hooks: set the telemetry a test needs -----------------------------
    # A value set here arrives at once, so a test can set it and then stop the telemetry.

    def set_range_reading(self, direction: RangeDirection, reading: RangeReading) -> None:
        """Fixes one reading from now on. For the down range, that replaces following the height."""
        self._range_readings[direction] = reading
        if direction is RangeDirection.DOWN:
            self._is_down_range_set_by_test = True
        if self._is_telemetry_streaming:
            self._telemetry.write_range_readings({direction: reading}, self._clock.now())

    def set_battery_voltage(self, voltage: float) -> None:
        self._battery_voltage = voltage
        if self._is_telemetry_streaming:
            self._telemetry.write_battery_voltage(voltage, self._clock.now())

    def set_dark_floor(self, height: float) -> None:
        """No flow below `height` meters from now on, as over a dark floor (ADR-0054)."""
        self._dark_floor_height = height
        self._publish_state()

    def cut_flow(self) -> None:
        """A fault: no flow at any height from now on, so the velocity uncertainty is high (ADR-0054)."""
        self._is_flow_cut = True
        self._publish_state()

    def stop_telemetry(self) -> None:
        """Stop streaming, as if the link went quiet: every value goes stale from now on."""
        self._is_telemetry_streaming = False

    def lose_link(self) -> None:
        """A fault: the link is lost from now on (ADR-0084). The telemetry stops, and the next snapshot raises."""
        self._is_link_lost = True
        self._is_telemetry_streaming = False
        logger.error("The radio link to the drone was lost: the mock adapter lost it on cue")

    # --- DroneInterface ---------------------------------------------------------

    def connect(self) -> None:
        if self._is_connected:
            raise RuntimeError("Already connected: call disconnect() first, also after a lost link.")
        self.command_log.append("connect")
        if self._fake_drone.is_flying and not self._take_over_flight:
            # As the Crazyflie adapter refuses it (ADR-0038).
            raise RuntimeError(
                "The drone is still flying: run the rescue landing, or wait a few seconds if it just landed."
            )
        self._is_connected = True
        self._build_take_off_and_landing_and_streaks()
        if self._take_over_flight:
            self._fake_drone.hover_at(TAKEN_OVER_HEIGHT)
        self._publish_state()
        if self._take_over_flight:
            self._take_off_and_landing.take_over_flight(self.take_snapshot(0.0))

    def disconnect(self) -> None:
        self.command_log.append("disconnect")
        if self._is_link_lost:
            self._buzzer_writes.clear()  # the link closed with them still waiting
            self._is_connected = False
            self._log_closing_after_the_lost_link()
            if not self._is_lost_link_raised:
                self._raise_if_the_link_is_lost()
            return
        if self._take_off_and_landing.is_airborne:
            # Decided as the Crazyflie adapter decides. It lands from snapshots of its own and waits for touchdown;
            # the mock lands at once.
            self.command_log.append("land")
            self._fake_drone.land_at_once()
            self._publish_state()  # the last telemetry, so a test can see where the drone ended up
        # The Crazyflie adapter's silence and its wait: the writes before it reach the drone first (ADR-0085).
        self._deliver_buzzer_writes()
        self._playing_tone = None
        self._is_connected = False

    @property
    def has_snapshot(self) -> bool:
        """Whether an update has given take-off and landing a snapshot since `connect()`, as in the Crazyflie adapter
        (ADR-0105)."""
        return self._take_off_and_landing.snapshot is not None

    @after_first_snapshot
    def arm(self) -> None:
        self.command_log.append("arm")
        if self._is_connected:
            self._fake_drone.arm()

    @after_first_snapshot
    def disarm(self) -> None:
        """Stop the motors through take-off and landing, so it no longer counts the drone as airborne, then disarm."""
        self.command_log.append("disarm")
        self._take_off_and_landing.stop_motors()
        self._fake_drone.disarm()

    @after_first_snapshot
    def take_off(self, height: float) -> None:
        """Raises for a height at or below the final descent height, where the initial climb ends: a take-off's
        target must be above it (ADR-0056, ADR-0077)."""
        self.command_log.append("take_off")
        final_descent_height = self._tuning.final_descent_height
        if height <= final_descent_height:
            raise ValueError(
                f"Take-off height must be above the final descent height, {final_descent_height:g} m: {height}"
            )
        if self._take_off_and_landing.log_if_ignored_while_crossing_the_bad_flow_zone("Take-off"):
            return
        if not self._take_off_and_landing.is_possibly_flying(self._take_off_and_landing.get_snapshot_for_commands()):
            # A new flight from the floor: a hover, move or reset ignored after it is a new streak. A take-off while
            # already flying ends neither streak.
            self._ignored_on_the_floor_streak.end()
            self._ignored_estimate_reset_streak.end()
        self._take_off_and_landing.take_off(height)

    @after_first_snapshot
    def land(self) -> None:
        self.command_log.append("land")
        self._take_off_and_landing.land()

    @after_first_snapshot
    def set_velocity(self, velocity: Vector3, yaw_rate_rad_per_s: float = 0.0) -> None:
        self.command_log.append("set_velocity")
        if self._take_off_and_landing.log_if_ignored_while_crossing_the_bad_flow_zone("Set-velocity"):
            return
        self._take_off_and_landing.cancel_phase()
        self._take_off_and_landing.send(VelocitySetpoint(velocity, yaw_rate_rad_per_s))

    @after_first_snapshot
    def move_to(self, position: Vector3, duration: float) -> None:
        self.command_log.append("move_to")
        if duration <= 0.0:
            raise ValueError(f"Move duration must be positive: {duration}")
        if self._take_off_and_landing.log_if_ignored_while_crossing_the_bad_flow_zone("Move-to"):
            return
        if self._log_if_ignored_on_the_floor("Move-to"):
            return
        self._take_off_and_landing.cancel_phase()
        self._take_off_and_landing.send(HighLevelMove(position, max(duration, self._tuning.min_move_duration)))

    @after_first_snapshot
    def hover(self) -> None:
        self.command_log.append("hover")
        if self._take_off_and_landing.log_if_ignored_while_crossing_the_bad_flow_zone("Hover"):
            return
        if self._log_if_ignored_on_the_floor("Hover"):
            return
        self._take_off_and_landing.cancel_phase()
        self._take_off_and_landing.send(RelativeHighLevelMove(Vector3.ZERO, self._tuning.hover_settle_duration))

    def emergency_stop(self) -> None:
        """Needs no snapshot, as the Crazyflie adapter's (ADR-0013, ADR-0104)."""
        self.command_log.append("emergency_stop")
        self._take_off_and_landing.emergency_stop()

    @after_first_snapshot
    def reset_estimate(self) -> None:
        """Ignored while the drone is possibly flying, as in the Crazyflie adapter (ADR-0039)."""
        self.command_log.append("reset_estimate")
        snapshot = self._take_off_and_landing.get_snapshot_for_commands()
        if self._take_off_and_landing.is_possibly_flying(snapshot):
            if self._ignored_estimate_reset_streak.start():
                logger.warning("Estimate reset ignored: the drone is possibly flying. Warned once per streak.")
            return
        self._ignored_estimate_reset_streak.end()  # this reset goes through
        self._fake_drone.reset_estimate()
        self._publish_state()

    @after_first_snapshot
    def chirp(self) -> None:
        self.command_log.append("chirp")
        self._buzzer_writes.append(None)  # a chirp stops by itself

    @after_first_snapshot
    def play_tone(self, pitch: float) -> None:
        self.command_log.append("play_tone")
        if not (math.isfinite(pitch) and pitch > 0.0):
            raise ValueError(f"Tone pitch must be positive: {pitch}")
        self.tone_pitches.append(pitch)
        self._buzzer_writes.append(pitch)

    @after_first_snapshot
    def silence(self) -> None:
        self.command_log.append("silence")
        self._buzzer_writes.append(None)

    def take_snapshot(self, dt: float) -> Snapshot:
        """Raises after a lost link, as the Crazyflie adapter's does (ADR-0086)."""
        self._raise_if_the_link_is_lost()
        return self._telemetry.make_snapshot(dt)

    def get_flight_state(self) -> FlightState:
        return self._take_off_and_landing.flight_state

    def update_take_off_and_landing(self, snapshot: Snapshot) -> None:
        """Moves the fake drone by the snapshot's `dt`, under the setpoint or high-level move it's following, then
        moves a take-off or landing under way on by one tick, and streams every value (ADR-0055, ADR-0118). The buzzer
        commands sent since the last call reach the fake buzzer. Commands may run from now on (ADR-0104)."""
        self._deliver_buzzer_writes()
        self._fake_drone.move_on(snapshot.time, snapshot.dt)
        self._take_off_and_landing.update(snapshot)
        self._publish_state()

    def drain_events(self) -> tuple[TakeOffAndLandingEvent, ...]:
        return self._take_off_and_landing.drain_events()

    # --- Internals --------------------------------------------------------------

    def _log_if_ignored_on_the_floor(self, command: str) -> bool:
        """Whether a hover or a move is ignored, as in the Crazyflie adapter (ADR-0039)."""
        snapshot = self._take_off_and_landing.get_snapshot_for_commands()
        if self._take_off_and_landing.is_possibly_flying(snapshot):
            self._ignored_on_the_floor_streak.end()  # this command goes through
            return False
        if self._ignored_on_the_floor_streak.start():
            logger.info("%s ignored: the drone isn't flying. Logged once per streak.", command)
        return True

    def _raise_if_the_link_is_lost(self) -> None:
        if self._is_link_lost:
            self._is_lost_link_raised = True
            raise ConnectionError("The radio link to the drone was lost: the mock adapter lost it on cue")

    def _log_closing_after_the_lost_link(self) -> None:
        # The Crazyflie adapter's lines, judged as it judges them: on the snapshot the latest update was given.
        if self._take_off_and_landing.is_possibly_flying(self._take_off_and_landing.snapshot):
            logger.error(
                "Closing without landing: the link is lost and the drone is possibly still flying. "
                "Run the rescue landing, or tools/emergency_stop.py with something soft under the drone."
            )
        else:
            logger.error("Closing without landing: the link is lost. The drone wasn't flying.")

    def _deliver_buzzer_writes(self) -> None:
        """The buzzer commands on their way reach the fake buzzer, in order, so the last one decides. After a lost
        link they're dropped instead (ADR-0083)."""
        if self._buzzer_writes and not self._is_link_lost:
            self._playing_tone = self._buzzer_writes[-1]
        self._buzzer_writes.clear()

    def _has_flow(self) -> bool:
        return not self._is_flow_cut and self._fake_drone.position.z >= self._dark_floor_height

    def _publish_state(self) -> None:
        if not self._is_telemetry_streaming:
            return
        drone_time = self._clock.now()
        drone = self._fake_drone
        if not self._is_down_range_set_by_test:
            down_range = max(drone.position.z, FLOOR_DOWN_RANGE)
            self._range_readings[RangeDirection.DOWN] = RangeReading.at_distance(down_range)
        self._telemetry.write_range_readings(self._range_readings, drone_time)
        self._telemetry.write_battery_voltage(self._battery_voltage, drone_time)
        self._telemetry.write_position_estimate(drone.position, drone_time)
        self._telemetry.write_velocity_estimate(drone.velocity, drone_time)
        uncertainty = VELOCITY_UNCERTAINTY_WITH_FLOW if self._has_flow() else VELOCITY_UNCERTAINTY_WITHOUT_FLOW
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
