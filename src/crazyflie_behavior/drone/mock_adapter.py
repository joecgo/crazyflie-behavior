"""The mock adapter: a simple fake drone for tests and development.

It answers commands instantly with no physics: `move_to` teleports, and
`set_velocity` moves the drone exactly. It writes its made-up telemetry
through the same `TelemetryBuffer` as every other adapter.

It mocks the Crazyflie adapter, so it uses that adapter's take-off and landing
tuning group for the bad-flow zone (ADR-0048, ADR-0055, ADR-0077, ADR-0115). A take-off
climbs level at `initial_climb_speed` to the final descent height. There, with flow, it
teleports to its height; without flow it lands, as the Crazyflie adapter does.
A test can darken the floor with `set_dark_floor` (no flow below a height) or
cut the flow with `cut_flow`: the velocity uncertainty is then high (ADR-0054).
A landing teleports down to the final descent height, then descends level at
`final_descent_speed` to the floor. During the initial climb and the final descent it ignores the commands
the Crazyflie adapter ignores there (ADR-0056); land, the motor stop, arm and
buzzer commands still go through. The estimate reset is ignored all through a flight, as in
the Crazyflie adapter.

`update_take_off_and_landing` moves the fake drone by the snapshot's `dt`,
under the command it's following, and streams every value again. So a snapshot shows the drone as
it was at the end of the previous tick (ADR-0055). The update takes its time
from the snapshot, and the commands after it take theirs from the same
snapshot, as the Crazyflie adapter's do (ADR-0104).

Every command but `emergency_stop` raises `RuntimeError` until the first
`update_take_off_and_landing()` after `connect()`, as the Crazyflie adapter's
do (ADR-0104).

Like real hardware, it ignores commands it can't carry out (e.g. taking off
while disarmed) instead of raising; the result shows up in the snapshot.

Also like real hardware, it levels out when velocity setpoints stop arriving,
keeping their vertical speed, and drops once they've stopped for
`SETPOINT_CUT_MOTORS_AFTER` (ADR-0011): a stream someone forgot to send every
tick fails in tests the way it would in the air.

The room is empty: every range reading but the down one is out of range
(clear) unless a test sets it with `set_range_reading`. The floor is flat, and
the drone's height on it is `FLOOR_HEIGHT`, where a descent stops. The down
range reads the drone's height, never less than its reading on the floor
(ADR-0052). Like a real drone, it streams every value again each tick, until a
test makes it go quiet with `stop_telemetry`.

A test can lose the link with `lose_link`: from then on `take_snapshot()`
raises, as the Crazyflie adapter's does, and so does `disconnect()` if no
snapshot has (ADR-0084, ADR-0086). A command sent after that still moves or
stops the fake drone, which a real drone wouldn't: the run ends at the next
snapshot anyway. A buzzer command reaches the fake buzzer on the next tick,
as a parameter write takes a while to reach the drone; `disconnect()`
silences it after the ones still waiting (ADR-0085), and a lost link drops
those (ADR-0083).
"""

import logging
import math

from crazyflie_behavior.drone.crazyflie.adapter_tuning import TakeOffAndLandingTuning
from crazyflie_behavior.drone.first_snapshot import NO_SNAPSHOT_MESSAGE, after_first_snapshot
from crazyflie_behavior.drone.interface import DroneInterface
from crazyflie_behavior.drone.telemetry_buffer import TelemetryBuffer
from crazyflie_behavior.geometry import Vector3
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
"""Meters: the drone's height on the floor. It starts there, and every landing, drop and descent ends there."""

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


class MockAdapter(DroneInterface):
    """A fake drone that does what it's told with no physics: at once, but for the initial climb and the final
    descent."""

    def __init__(
        self, clock: Clock, *, take_off_and_landing_tuning: TakeOffAndLandingTuning, take_over_flight: bool = False
    ) -> None:
        """`take_off_and_landing_tuning`: the run's, which the Crazyflie adapter would have (ADR-0115).

        `take_over_flight`: the rescue landing's setting (ADR-0038). `connect()` then finds the
        drone armed and hovering at `TAKEN_OVER_HEIGHT`, as if a program had been lost with it
        in the air, so the rescue landing has something to land."""
        self._clock = clock
        self._tuning = take_off_and_landing_tuning
        self._take_over_flight = take_over_flight
        self._telemetry = TelemetryBuffer(clock)
        # Names of the commands received, in order, for tests to check, with connect and disconnect, and a land
        # that `disconnect()` adds itself.
        self.command_log: list[str] = []
        self.tone_pitches: list[float] = []
        """Hertz: the pitch of each tone received, in order, for tests to check. The buzzer makes no sound."""
        self._is_connected = False
        self._snapshot_time: float | None = None
        """The time of the snapshot `update_take_off_and_landing()` last handed over, which commands take their times
        from. None until the first after `connect()`: commands raise until then (ADR-0104)."""
        self._is_armed = False
        self._is_flying = False
        self._position = Vector3(0.0, 0.0, FLOOR_HEIGHT)
        self._velocity = Vector3.ZERO
        # When the last set_velocity arrived; None when not in steering mode.
        self._last_velocity_setpoint_time: float | None = None
        self._take_off_height: float | None = None
        """Meters: the take-off height while an initial climb is under way, else None, so it also says whether one
        is."""
        self._is_in_final_descent = False
        self._last_level_setpoint_time: float | None = None
        """When the last level setpoint went out; None outside the initial climb and the final descent."""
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
        self._is_connected = True
        self._snapshot_time = None
        if self._take_over_flight:
            self._is_armed = True
            self._is_flying = True
            self._position = Vector3(self._position.x, self._position.y, TAKEN_OVER_HEIGHT)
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
        if self._is_flying:
            # The Crazyflie adapter lands from snapshots of its own and waits for touchdown; the mock lands at once.
            self.command_log.append("land")
            self._drop_to_ground()
            self._publish_state()  # the last telemetry, so a test can see where the drone ended up
        # The Crazyflie adapter's silence and its wait: the writes before it reach the drone first (ADR-0085).
        self._deliver_buzzer_writes()
        self._playing_tone = None
        self._is_connected = False

    @property
    def has_snapshot(self) -> bool:
        """Whether an update has been given a snapshot since `connect()`, as in the Crazyflie adapter (ADR-0105)."""
        return self._snapshot_time is not None

    @after_first_snapshot
    def arm(self) -> None:
        self.command_log.append("arm")
        if self._is_connected:
            self._is_armed = True

    @after_first_snapshot
    def disarm(self) -> None:
        self.command_log.append("disarm")
        self._is_armed = False
        self._drop_to_ground()

    @after_first_snapshot
    def take_off(self, height: float) -> None:
        sent_at = self._get_time_for_commands()
        self.command_log.append("take_off")
        final_descent_height = self._tuning.final_descent_height
        if height <= final_descent_height:
            raise ValueError(
                f"Take-off height must be above the final descent height, {final_descent_height:g} m: {height}"
            )
        if self._is_armed and not self._is_flying:
            self._is_flying = True
            self._take_off_height = height
            self._start_level_part(self._tuning.initial_climb_speed, sent_at)

    @after_first_snapshot
    def land(self) -> None:
        sent_at = self._get_time_for_commands()
        self.command_log.append("land")
        if not self._is_flying:
            self._drop_to_ground()
        elif not self._is_in_final_descent:
            self._start_final_descent(sent_at)

    @after_first_snapshot
    def set_velocity(self, velocity: Vector3, yaw_rate_rad_per_s: float = 0.0) -> None:
        sent_at = self._get_time_for_commands()
        self.command_log.append("set_velocity")
        # The mock models no yaw, so it ignores the yaw rate; the Crazyflie adapter sends it.
        if self._is_flying and not self._is_in_level_part():
            self._velocity = velocity
            self._last_velocity_setpoint_time = sent_at

    @after_first_snapshot
    def move_to(self, position: Vector3, duration: float) -> None:
        self.command_log.append("move_to")
        if duration <= 0.0:
            raise ValueError(f"Move duration must be positive: {duration}")
        if self._is_flying and not self._is_in_level_part():
            self._position = position
            self._velocity = Vector3.ZERO
            self._last_velocity_setpoint_time = None

    @after_first_snapshot
    def hover(self) -> None:
        self.command_log.append("hover")
        if not self._is_in_level_part():
            self._velocity = Vector3.ZERO
            self._last_velocity_setpoint_time = None

    def emergency_stop(self) -> None:
        """Needs no snapshot, as the Crazyflie adapter's (ADR-0013, ADR-0104)."""
        self.command_log.append("emergency_stop")
        self._is_armed = False
        self._drop_to_ground()

    @after_first_snapshot
    def reset_estimate(self) -> None:
        """Ignored while flying, as the Crazyflie adapter ignores it while the drone may be flying."""
        self.command_log.append("reset_estimate")
        if not self._is_flying:
            self._position = Vector3(0.0, 0.0, self._position.z)
            self._velocity = Vector3.ZERO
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
        return self._telemetry.make_snapshot(
            dt, is_in_initial_climb=self._take_off_height is not None, may_be_flying=self._is_flying
        )

    def update_take_off_and_landing(self, snapshot: Snapshot) -> None:
        """Also moves the fake drone by the snapshot's `dt`, under the command it's following, and streams every value
        (ADR-0055).
        The buzzer commands sent since the last call reach the fake buzzer. Commands may run from now on
        (ADR-0104)."""
        self._snapshot_time = snapshot.time
        self._deliver_buzzer_writes()
        self._apply_setpoint_timeout(snapshot.time)
        if self._is_flying:
            self._position = self._position + self._velocity * snapshot.dt
            if self._position.z < FLOOR_HEIGHT:  # the floor stops a descent: still flying, with no vertical speed
                self._position = Vector3(self._position.x, self._position.y, FLOOR_HEIGHT)
                self._velocity = Vector3(self._velocity.x, self._velocity.y, 0.0)
        if self._take_off_height is not None and self._position.z >= self._tuning.final_descent_height:
            if self._has_flow():
                # The initial climb is over: the high-level climb to the height, teleported.
                self._position = Vector3(self._position.x, self._position.y, self._take_off_height)
                self._velocity = Vector3.ZERO
                self._take_off_height = None
                self._last_level_setpoint_time = None
            else:
                # No flow at the final descent height: the drone lands (ADR-0077).
                self._start_final_descent(snapshot.time)
        elif self._is_in_final_descent and self._position.z <= FLOOR_HEIGHT:
            self._drop_to_ground()  # touchdown: the motors stop
        elif self._is_in_level_part():
            self._last_level_setpoint_time = snapshot.time  # this tick's level setpoint
        self._publish_state()

    # --- Internals --------------------------------------------------------------

    def _get_time_for_commands(self) -> float:
        """The time of the snapshot the latest update handed over, which every command takes its times from. Raises
        before the first, with the Crazyflie adapter's message (ADR-0104)."""
        if self._snapshot_time is None:
            raise RuntimeError(NO_SNAPSHOT_MESSAGE)
        return self._snapshot_time

    def _raise_if_the_link_is_lost(self) -> None:
        if self._is_link_lost:
            self._is_lost_link_raised = True
            raise ConnectionError("The radio link to the drone was lost: the mock adapter lost it on cue")

    def _log_closing_after_the_lost_link(self) -> None:
        # The Crazyflie adapter's lines.
        if self._is_flying:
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

    def _start_final_descent(self, sent_at: float) -> None:
        """`sent_at`: when its first level setpoint goes out."""
        # The landing approach, teleported. During the initial climb the final descent starts from
        # where the drone is, at most the final descent height (ADR-0049).
        height = min(self._position.z, self._tuning.final_descent_height)
        self._position = Vector3(self._position.x, self._position.y, height)
        self._take_off_height = None
        self._is_in_final_descent = True
        self._start_level_part(-self._tuning.final_descent_speed, sent_at)

    def _has_flow(self) -> bool:
        return not self._is_flow_cut and self._position.z >= self._dark_floor_height

    def _is_in_level_part(self) -> bool:
        return self._take_off_height is not None or self._is_in_final_descent

    def _start_level_part(self, vertical_speed: float, sent_at: float) -> None:
        """`sent_at`: when its first level setpoint goes out."""
        self._velocity = Vector3(0.0, 0.0, vertical_speed)
        self._last_velocity_setpoint_time = None
        self._last_level_setpoint_time = sent_at

    def _apply_setpoint_timeout(self, now: float) -> None:
        if self._last_level_setpoint_time is not None:
            # A level setpoint is level already, so the level-out changes nothing: only the motor cut applies.
            if now - self._last_level_setpoint_time > SETPOINT_CUT_MOTORS_AFTER:
                self._drop_to_ground()
            return
        if self._last_velocity_setpoint_time is None:
            return
        time_since_setpoint = now - self._last_velocity_setpoint_time
        if time_since_setpoint > SETPOINT_CUT_MOTORS_AFTER:
            self._drop_to_ground()
        elif time_since_setpoint > SETPOINT_LEVEL_OUT_AFTER:
            self._velocity = Vector3(0.0, 0.0, self._velocity.z)  # the level-out keeps the setpoint's z

    def _drop_to_ground(self) -> None:
        self._is_flying = False
        self._position = Vector3(self._position.x, self._position.y, FLOOR_HEIGHT)
        self._velocity = Vector3.ZERO
        self._last_velocity_setpoint_time = None
        self._take_off_height = None
        self._is_in_final_descent = False
        self._last_level_setpoint_time = None

    def _publish_state(self) -> None:
        if not self._is_telemetry_streaming:
            return
        drone_time = self._clock.now()
        if not self._is_down_range_set_by_test:
            down_range = max(self._position.z, FLOOR_DOWN_RANGE)
            self._range_readings[RangeDirection.DOWN] = RangeReading.at_distance(down_range)
        self._telemetry.write_range_readings(self._range_readings, drone_time)
        self._telemetry.write_battery_voltage(self._battery_voltage, drone_time)
        self._telemetry.write_position_estimate(self._position, drone_time)
        self._telemetry.write_velocity_estimate(self._velocity, drone_time)
        uncertainty = VELOCITY_UNCERTAINTY_WITH_FLOW if self._has_flow() else VELOCITY_UNCERTAINTY_WITHOUT_FLOW
        self._telemetry.write_velocity_uncertainty(uncertainty, drone_time)
        self._telemetry.write_drone_status(
            DroneStatus(
                is_armed=self._is_armed,
                is_flying=self._is_flying,
                is_crashed=False,
                is_tumbled=False,
                can_arm=self._is_connected and not self._is_armed and not self._is_flying,
                is_locked=False,  # the mock never locks (ADR-0058)
            ),
            drone_time,
        )
