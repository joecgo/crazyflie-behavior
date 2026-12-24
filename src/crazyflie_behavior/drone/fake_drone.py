"""The mock adapter's fake drone: no physics, at once for setpoints and in a straight line for high-level moves.

The mock adapter owns one and runs the Crazyflie adapter's take-off and landing code on it (ADR-0118).
"""

from dataclasses import dataclass

from crazyflie_behavior.geometry import Vector3

FLOOR_HEIGHT = 0.01
"""Meters: the drone's height on the floor. It starts there, and every drop and descent ends there."""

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


class FakeDrone:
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

    def send_velocity_setpoint(self, velocity: Vector3, yaw_rate_rad_per_s: float) -> None:
        """A velocity setpoint, ignored on the floor. The fake drone has no yaw, so it ignores the yaw rate."""
        if not self.is_flying:
            return
        self._move = None
        self.velocity = velocity
        self._last_velocity_setpoint_time = self._get_time()
        self._last_level_setpoint_time = None

    def go_to(self, position: Vector3, duration: float) -> None:
        """A high-level move to `position` over `duration`, in a straight line, ending any setpoint stream. It starts
        the motors of an armed drone on the floor, as on the drone (ADR-0039). A duration of 0 or less is a bug, as
        in both adapters' `move_to`: the line's position divides by it."""
        if duration <= 0.0:
            raise ValueError(f"Move duration must be positive: {duration}")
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
