"""The mock adapter: a simple fake drone for tests and development.

It runs the Crazyflie adapter's take-off and landing code (`TakeOffAndLanding`) on a fake drone that satisfies
`FlightCommands`, and forwards to it as the Crazyflie adapter does (ADR-0118). So the initial climb, the hand-over,
the landing approach, the final descent and "may be flying" are the real code's, with that adapter's take-off and
landing tuning group and the run's reading limits (ADR-0115). A test can darken the floor with `set_dark_floor` (no
flow below a height) or cut the flow with `cut_flow`: the velocity uncertainty is then high (ADR-0054).

The fake drone has no physics. A setpoint moves it at once at the setpoint's speed (`set_velocity`, and the level
setpoints of the initial climb and the final descent), and a high-level move (`move_to`, hover, and take-off and
landing's own moves) flies a straight line at constant speed over the move's duration, then holds its target
(ADR-0118). It flies only while its motors run: a level setpoint or a high-level move starts them on an armed drone,
as on the drone (ADR-0039), and a velocity setpoint is ignored on the floor.

One known difference (backlog #203): its status stops saying flying the moment its motors stop, where the drone's
keeps saying flying for about 2 s (ADR-0032). The estimate reset is ignored while the drone may be flying, as in the
Crazyflie adapter.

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
down range reads the drone's height, never less than its reading on the floor (ADR-0052). Like a real drone, it
streams every value again each tick, until a test makes it go quiet with `stop_telemetry`.

`disconnect()` lands at once a drone that take-off and landing counts as airborne, where the Crazyflie adapter lands it
from snapshots of its own (ADR-0118). `connect()` refuses a drone still in the air unless it takes over the flight, as
the Crazyflie adapter does (ADR-0038).

A test can lose the link with `lose_link`: from then on `take_snapshot()` raises, as the Crazyflie adapter's does, and
so does `disconnect()` if no snapshot has (ADR-0084, ADR-0086). A command sent after that still moves or stops the
fake drone, which a real drone wouldn't: the run ends at the next snapshot anyway. A buzzer command reaches the fake
buzzer on the next tick, as a parameter write takes a while to reach the drone; `disconnect()` silences it after the
ones still waiting (ADR-0085), and a lost link drops those (ADR-0083).
"""

import dataclasses
import logging
import math
from dataclasses import dataclass

from crazyflie_behavior.drone.crazyflie.adapter_tuning import TakeOffAndLandingTuning
from crazyflie_behavior.drone.crazyflie.take_off_and_landing import TakeOffAndLanding
from crazyflie_behavior.drone.first_snapshot import after_first_snapshot
from crazyflie_behavior.drone.interface import DroneInterface, ReadingLimits
from crazyflie_behavior.drone.telemetry_buffer import TelemetryBuffer
from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.log_helpers import Streak
from crazyflie_behavior.snapshot import DroneStatus, RangeDirection, RangeReading, Snapshot
from crazyflie_behavior.timing.clock import Clock

logger = logging.getLogger(__name__)

CHARGED_BATTERY_VOLTAGE = 4.0
"""Volts. A freshly charged Crazyflie battery reads a little above this."""

TAKEN_OVER_HEIGHT = 0.5
"""Meters. How high the mock drone hovers when a rescue landing takes over its flight."""

FLOOR_DOWN_RANGE = 0.02
"""Meters: the down range on the floor. The real drone read 0.019-0.024 m at rest (Bench, 2026-11-04)."""

FLOOR_HEIGHT = 0.01
"""Meters: the drone's height on the floor. It starts there, and every drop and descent ends there."""

VELOCITY_UNCERTAINTY_WITH_FLOW = 0.01
"""Meters per second: the velocity uncertainty while flow arrives. An estimate reset's value (ADR-0054)."""
VELOCITY_UNCERTAINTY_WITHOUT_FLOW = 0.5
"""Meters per second: the velocity uncertainty without flow, well over any threshold."""

# From the firmware source. VERIFY at the bench that the drone's firmware
# matches (ADR-0011).
SETPOINT_LEVEL_OUT_AFTER = 0.5
"""Seconds without a set_velocity before the drone levels out: it keeps the setpoint's vertical speed, as the
firmware does. The mock also drops the horizontal speed at once, a simplification: the firmware only levels the
drone."""
SETPOINT_CUT_MOTORS_AFTER = 2.0
"""Seconds without a setpoint (set_velocity, or a level setpoint) before the motors are cut
and the drone drops."""


@dataclass(frozen=True, slots=True)
class _HighLevelMove:
    """A high-level move the fake drone flies: a straight line at constant speed from `start` to `target` (ADR-0118)."""

    start: Vector3
    target: Vector3
    starts_at: float
    """When it was sent: the time of the tick's snapshot, which every command takes (ADR-0104)."""
    duration: float

    def compute_position(self, time: float) -> Vector3:
        """Where the drone is on the line at `time`: the target from the move's end on, where it holds."""
        progress = (time - self.starts_at) / self.duration
        if progress >= 1.0:
            return self.target
        return self.start + (self.target - self.start) * max(progress, 0.0)

    def compute_velocity(self, time: float) -> Vector3:
        """The line's constant velocity until the move's end, then zero."""
        if time - self.starts_at >= self.duration:
            return Vector3.ZERO
        return (self.target - self.start) * (1.0 / self.duration)


class _FakeDrone:
    """The mock's drone: no physics, at once for setpoints and in a straight line for high-level moves (ADR-0118).

    Has every send `FlightCommands` lists, so take-off and landing sends to it as to the Crazyflie (ADR-0093). It
    takes the time of each command from the latest `move_on`, the time of the tick's snapshot (ADR-0104).
    """

    def __init__(self) -> None:
        self.is_armed = False
        self.is_flying = False
        """The motors run."""
        self.position = Vector3(0.0, 0.0, FLOOR_HEIGHT)
        self.velocity = Vector3.ZERO
        self._time: float | None = None
        """The time of the snapshot the latest `move_on` was given, which every command takes its time from."""
        self._move: _HighLevelMove | None = None
        """The high-level move it's flying or holding the target of; None while following a setpoint or on the
        floor."""
        self._last_velocity_setpoint_time: float | None = None
        """When the last set_velocity arrived; None when not in steering mode."""
        self._last_level_setpoint_time: float | None = None
        """When the last level setpoint arrived; None when not following level setpoints."""

    # --- FlightCommands (ADR-0093) ---------------------------------------------

    def send_level_setpoint(self, vertical_speed: float) -> None:
        """A level setpoint: straight up or down at `vertical_speed`. It starts the motors of an armed drone."""
        if not self.is_armed:
            return
        self.is_flying = True
        self._move = None
        self.velocity = Vector3(0.0, 0.0, vertical_speed)
        self._last_velocity_setpoint_time = None
        self._last_level_setpoint_time = self._get_time()

    def go_to(self, position: Vector3, duration: float) -> None:
        """A high-level move to `position` over `duration`, in a straight line, ending any setpoint stream. It starts
        the motors of an armed drone on the floor, as on the drone (ADR-0039)."""
        if not self.is_armed:
            return
        self.is_flying = True
        self._move = _HighLevelMove(start=self.position, target=position, starts_at=self._get_time(), duration=duration)
        self.velocity = self._move.compute_velocity(self._get_time())
        self._last_velocity_setpoint_time = None
        self._last_level_setpoint_time = None

    def go_to_relative(self, offset: Vector3, duration: float, *, linear: bool = False) -> None:
        """A high-level move by `offset` from the fake drone's position now, which during a move is the point it has
        reached on that move's line. The firmware also starts a relative move from the point its move under way has
        reached. Every move here is a straight line, so `linear` (the firmware's straight-line option) changes
        nothing."""
        self.go_to(self.position + offset, duration)

    def stop_motors(self) -> None:
        """Stop the motors: a drone in the air drops to the floor."""
        self._drop_to_floor()

    def emergency_stop(self) -> None:
        self.is_armed = False
        self._drop_to_floor()

    # --- The rest of the commands --------------------------------------------

    def send_velocity_setpoint(self, velocity: Vector3) -> None:
        if not self.is_flying:
            return
        self._move = None
        self.velocity = velocity
        self._last_velocity_setpoint_time = self._get_time()
        self._last_level_setpoint_time = None

    def arm(self) -> None:
        self.is_armed = True

    def disarm(self) -> None:
        self.is_armed = False
        self._drop_to_floor()

    def reset_estimate(self) -> None:
        self.position = Vector3(0.0, 0.0, self.position.z)
        self.velocity = Vector3.ZERO

    def hover_at(self, height: float) -> None:
        """Armed and hovering at `height`, as a flight the rescue landing takes over finds it (ADR-0038)."""
        self.is_armed = True
        self.is_flying = True
        self.position = Vector3(self.position.x, self.position.y, height)
        self.velocity = Vector3.ZERO

    def land_at_once(self) -> None:
        """On the floor with the motors stopped, at once: the mock's landing at disconnect (ADR-0118)."""
        self._drop_to_floor()

    # --- Moving on by a tick ---------------------------------------------------

    def move_on(self, time: float, dt: float) -> None:
        """Move on to `time`, `dt` after the previous call, under the setpoint or high-level move being followed."""
        self._time = time
        self._apply_setpoint_timeout(time)
        if not self.is_flying:
            return
        if self._move is not None:
            self.position = self._move.compute_position(time)
            self.velocity = self._move.compute_velocity(time)
        else:
            self.position = self.position + self.velocity * dt
        if self.position.z < FLOOR_HEIGHT:  # the floor stops a descent: still flying, with no vertical speed
            self.position = Vector3(self.position.x, self.position.y, FLOOR_HEIGHT)
            self.velocity = Vector3(self.velocity.x, self.velocity.y, 0.0)

    def _get_time(self) -> float:
        """The time every command takes: commands come only after the first snapshot (ADR-0104)."""
        if self._time is None:
            raise RuntimeError("The fake drone has no time before its first move_on()")
        return self._time

    def _apply_setpoint_timeout(self, now: float) -> None:
        if self._last_level_setpoint_time is not None:
            # A level setpoint is level already, so the level-out changes nothing: only the motor cut applies.
            if now - self._last_level_setpoint_time > SETPOINT_CUT_MOTORS_AFTER:
                self._cut_the_motors()
            return
        if self._last_velocity_setpoint_time is None:
            return
        time_since_setpoint = now - self._last_velocity_setpoint_time
        if time_since_setpoint > SETPOINT_CUT_MOTORS_AFTER:
            self._cut_the_motors()
        elif time_since_setpoint > SETPOINT_LEVEL_OUT_AFTER:
            self.velocity = Vector3(0.0, 0.0, self.velocity.z)  # the level-out keeps the setpoint's z

    def _cut_the_motors(self) -> None:
        """The setpoint timeout's motor cut. It disarms too, so take-off and landing's next level setpoint can't start
        the motors again. On the drone, the setpoint timeout puts the supervisor in a state that keeps the motors off
        whatever arrives; disarming is the mock's simple version of that."""
        self.is_armed = False
        self._drop_to_floor()

    def _drop_to_floor(self) -> None:
        self.is_flying = False
        self.position = Vector3(self.position.x, self.position.y, FLOOR_HEIGHT)
        self.velocity = Vector3.ZERO
        self._move = None
        self._last_velocity_setpoint_time = None
        self._last_level_setpoint_time = None


def _log_no_take_off_warnings(snapshot: Snapshot) -> None:
    """The mock has no light level or thrust base to warn about before an initial climb."""


class MockAdapter(DroneInterface):
    """A fake drone that runs the Crazyflie adapter's take-off and landing code (ADR-0118)."""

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
        self._fake_drone = _FakeDrone()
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
        self._ignored_hover_streak = Streak()
        """Hovers ignored while `may_be_flying` is false: the log line comes once per streak."""
        self._ignored_estimate_reset_streak = Streak()
        """Estimate resets ignored because the drone may be flying: the warning comes once per streak."""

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
            self._take_off_and_landing.take_over_flight()
        self._publish_state()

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
        if not self._take_off_and_landing.take_off(height, _log_no_take_off_warnings):
            return
        if self._take_off_and_landing.is_in_initial_climb:
            # A new flight from the floor: a hover or reset ignored after it is a new streak. A take-off while
            # already flying ends neither.
            self._ignored_hover_streak.end()
            self._ignored_estimate_reset_streak.end()

    @after_first_snapshot
    def land(self) -> None:
        self.command_log.append("land")
        self._take_off_and_landing.land()

    @after_first_snapshot
    def set_velocity(self, velocity: Vector3, yaw_rate_rad_per_s: float = 0.0) -> None:
        self.command_log.append("set_velocity")
        if self._take_off_and_landing.log_if_ignored_while_crossing_the_bad_flow_zone("Set-velocity"):
            return
        self._take_off_and_landing.cancel_landing()
        # The mock models no yaw, so it ignores the yaw rate; the Crazyflie adapter sends it.
        self._fake_drone.send_velocity_setpoint(velocity)

    @after_first_snapshot
    def move_to(self, position: Vector3, duration: float) -> None:
        self.command_log.append("move_to")
        if duration <= 0.0:
            raise ValueError(f"Move duration must be positive: {duration}")
        if self._take_off_and_landing.log_if_ignored_while_crossing_the_bad_flow_zone("Move-to"):
            return
        self._take_off_and_landing.cancel_landing()
        self._fake_drone.go_to(position, max(duration, self._tuning.min_move_duration))

    @after_first_snapshot
    def hover(self) -> None:
        self.command_log.append("hover")
        snapshot = self._take_off_and_landing.get_snapshot_for_commands()
        if self._take_off_and_landing.log_if_ignored_while_crossing_the_bad_flow_zone("Hover"):
            return
        if not self._take_off_and_landing.may_be_flying(snapshot):
            # Ignored on the floor, as in the Crazyflie adapter (ADR-0039).
            if self._ignored_hover_streak.start():
                logger.info("Hover ignored: the drone isn't flying. Logged once per streak.")
            return
        self._ignored_hover_streak.end()  # this hover goes through
        self._take_off_and_landing.cancel_landing()
        self._fake_drone.go_to_relative(Vector3.ZERO, self._tuning.hover_settle_duration)

    def emergency_stop(self) -> None:
        """Needs no snapshot, as the Crazyflie adapter's (ADR-0013, ADR-0104)."""
        self.command_log.append("emergency_stop")
        self._take_off_and_landing.emergency_stop()

    @after_first_snapshot
    def reset_estimate(self) -> None:
        """Ignored while the drone may be flying, as in the Crazyflie adapter (ADR-0039)."""
        self.command_log.append("reset_estimate")
        snapshot = self._take_off_and_landing.get_snapshot_for_commands()
        if self._take_off_and_landing.may_be_flying(snapshot):
            if self._ignored_estimate_reset_streak.start():
                logger.warning("Estimate reset ignored: the drone may be flying. Warned once per streak.")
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
        # As in the Crazyflie adapter: the copy says may be flying until take-off and landing judges it on the copy's
        # own drone status and time (ADR-0104).
        copy = self._telemetry.make_snapshot(
            dt, is_in_initial_climb=self._take_off_and_landing.is_in_initial_climb, may_be_flying=True
        )
        return dataclasses.replace(copy, may_be_flying=self._take_off_and_landing.may_be_flying(copy))

    def update_take_off_and_landing(self, snapshot: Snapshot) -> None:
        """Moves the fake drone by the snapshot's `dt`, under the setpoint or high-level move it's following, then
        moves a take-off or landing under way on by one tick, and streams every value (ADR-0055, ADR-0118). The buzzer
        commands sent since the last call reach the fake buzzer. Commands may run from now on (ADR-0104)."""
        self._deliver_buzzer_writes()
        self._fake_drone.move_on(snapshot.time, snapshot.dt)
        self._take_off_and_landing.update(snapshot)
        self._publish_state()

    # --- Internals --------------------------------------------------------------

    def _raise_if_the_link_is_lost(self) -> None:
        if self._is_link_lost:
            self._is_lost_link_raised = True
            raise ConnectionError("The radio link to the drone was lost: the mock adapter lost it on cue")

    def _log_closing_after_the_lost_link(self) -> None:
        # The Crazyflie adapter's lines, judged as it judges them: on the snapshot the latest update was given.
        if self._take_off_and_landing.may_be_flying(self._take_off_and_landing.snapshot):
            logger.error(
                "Closing without landing: the link is lost and the drone may still be flying. "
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
