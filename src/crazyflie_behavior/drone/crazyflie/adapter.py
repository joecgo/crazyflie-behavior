# pyright: basic
# Basic mode because cflib has no type hints (ADR-0004). Everything this module
# exposes is fully typed; the looseness stays inside this file.
"""The Crazyflie adapter: implements the drone interface on a real Crazyflie.

Written before the drone arrived, as a deliberate exception for learning
(ADR-0010), from the installed cflib source and docs/cflib-primer.md.
Assumptions still to check in field tests are marked VERIFY.

How the interface maps onto cflib:
- Telemetry: log blocks stream into the shared TelemetryBuffer, converted to
  SI units. Position, velocity and drone status share one block, so they come
  from the same moment (ADR-0021).
- Steering mode (set_velocity): low-level world-frame velocity setpoints.
- Take-off and landing cross the bad-flow zone level, on low-level altHold
  setpoints that update_take_off_and_landing sends each tick (ADR-0048, ADR-0055).
- Fast mode, hover, and the rest of take-off and landing: the high-level
  commander, which plans and flies trajectories on the drone.
"""

import dataclasses
import logging
from collections.abc import Callable
from typing import cast

from cflib.crazyflie.log import LogConfig

# TODO: test-only, until the tests take the bit positions from cflib themselves (#158).
from cflib.crazyflie.supervisor import BIT_IS_ARMED as BIT_IS_ARMED

# The adapter's own.
from cflib.crazyflie.supervisor import BIT_IS_AUTO_ARMED

# TODO: test-only, until the tests take the bit positions from cflib themselves (#158).
from cflib.crazyflie.supervisor import BIT_IS_FLYING as BIT_IS_FLYING
from cflib.crazyflie.syncCrazyflie import SyncCrazyflie

from crazyflie_behavior.drone.crazyflie.bad_flow_zone import FINAL_DESCENT_HEIGHT

# TODO: test-only, until the tests import it from commands.py (#158).
from crazyflie_behavior.drone.crazyflie.commands import DEFAULT_YAW_RAD as DEFAULT_YAW_RAD
from crazyflie_behavior.drone.crazyflie.commands import CrazyflieCommands, land_as_a_last_resort

# TODO: test-only, until the tests import it from link.py (#158).
from crazyflie_behavior.drone.crazyflie.link import THRUST_BASE as THRUST_BASE

# The adapter's own.
from crazyflie_behavior.drone.crazyflie.link import CrazyflieLink

# TODO: test-only, until the tests import them from log_blocks.py (#158).
from crazyflie_behavior.drone.crazyflie.log_blocks import _CONTROLLER_VARIABLES as _CONTROLLER_VARIABLES
from crazyflie_behavior.drone.crazyflie.log_blocks import _DIAGNOSTIC_VARIABLES as _DIAGNOSTIC_VARIABLES
from crazyflie_behavior.drone.crazyflie.log_blocks import _DOWN_VARIABLES as _DOWN_VARIABLES
from crazyflie_behavior.drone.crazyflie.log_blocks import _STATE_VARIABLES as _STATE_VARIABLES
from crazyflie_behavior.drone.crazyflie.log_blocks import _TAKE_OFF_VARIABLES as _TAKE_OFF_VARIABLES
from crazyflie_behavior.drone.crazyflie.log_blocks import TAKE_OFF_BLOCK_DURATION as TAKE_OFF_BLOCK_DURATION

# The adapter's own.
from crazyflie_behavior.drone.crazyflie.log_blocks import LogBlocks, drone_status_from_flags
from crazyflie_behavior.drone.crazyflie.take_off_and_landing import (
    HOVER_SETTLE_DURATION,
    MIN_MOVE_DURATION,
    TakeOffAndLanding,
)

# TODO: test-only, until the tests import them from take_off_and_landing.py (#158).
from crazyflie_behavior.drone.crazyflie.take_off_and_landing import (
    LANDING_APPROACH_AIM_BELOW as LANDING_APPROACH_AIM_BELOW,
)
from crazyflie_behavior.drone.crazyflie.take_off_and_landing import LANDING_APPROACH_BACKUP as LANDING_APPROACH_BACKUP
from crazyflie_behavior.drone.crazyflie.take_off_and_landing import TAKE_OFF_STATUS_GRACE as TAKE_OFF_STATUS_GRACE
from crazyflie_behavior.drone.crazyflie.time_limit import WAIT_SLICE
from crazyflie_behavior.drone.crazyflie.touchdown import HEIGHT_IF_UNKNOWN
from crazyflie_behavior.drone.first_snapshot import after_first_snapshot
from crazyflie_behavior.drone.interface import STALE_AFTER, DroneInterface
from crazyflie_behavior.drone.telemetry_buffer import TelemetryBuffer
from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.log_helpers import yes_or_no
from crazyflie_behavior.snapshot import DroneStatus, Snapshot, Stamped
from crazyflie_behavior.timing.clock import Clock
from crazyflie_behavior.timing.tick_rate import TICK_RATE

logger = logging.getLogger(__name__)

DEFAULT_URI = "radio://0/80/2M/E7E7E7E7E7"

# Time limits for connecting and closing the link (ADR-0029). VERIFY at the bench, and measure (backlog #25).
TELEMETRY_WAIT_TIME_LIMIT = 3.0
"""Seconds for telemetry to arrive for the first time, in each of connect's two waits: for the drone status
(ADR-0038), then for every value (ADR-0031). The battery voltage comes last: it streams least often
(`BATTERY_PERIOD_MS`)."""
NOT_FLYING_TIME_LIMIT = 3.0
"""Seconds that closing the link waits, after a motor stop, for the drone to report not flying
(ADR-0058). Its status keeps saying flying for 2 s after the motors stop."""
WAIT_AFTER_SILENCE = 1.0
"""Seconds the link stays open after the silence at disconnect: closing it throws away writes not yet sent
(ADR-0085)."""
TOUCHDOWN_POLL_PERIOD = 1.0 / TICK_RATE
"""Seconds between the passes of the landing at disconnect: a tick's length (ADR-0104, ADR-0105)."""

LOW_LIGHT_IMAGE_QUALITY = 60
"""The Flow deck's image quality (`motion.squal`) under which a take-off logs a low-light warning
(ADR-0054)."""
LAST_RESORT_LANDING_SPEED = 0.3
"""Meters per second: sets the last-resort landing's fixed time, the time to come down from the highest
height assumed (ADR-0084, ADR-0099)."""


class CrazyflieAdapter(DroneInterface):
    """Drives a real Crazyflie over the Crazyradio."""

    def __init__(
        self,
        clock: Clock,
        uri: str = DEFAULT_URI,
        cache_directory: str = "./cache",
        *,
        take_over_flight: bool = False,
        is_take_off_log_enabled: bool = False,
    ) -> None:
        """`take_over_flight`: only the rescue landing sets this (ADR-0038). `connect()` then
        accepts a drone that is flying, skips the position estimate reset and treats the
        drone as airborne, as if this adapter had sent the take-off. It also skips the
        diagnostic and controller blocks (ADR-0067).

        `is_take_off_log_enabled`: run the take-off block, from the end of connect until `TAKE_OFF_BLOCK_DURATION`
        after the first tick, and from each take-off (ADR-0063, ADR-0065, ADR-0104)."""
        self._clock = clock
        self._uri = uri
        self._cache_directory = cache_directory
        self._take_over_flight = take_over_flight
        self._is_take_off_log_enabled = is_take_off_log_enabled
        self._is_drone_state_unknown = False
        """True from the start of `connect()` until the drone is known to be on the floor or its
        flight is taken over (ADR-0038). It stays True when the drone is found flying and refused:
        while True, the drone may be flying, so the link is closed without a zero-thrust setpoint."""
        self._build_parts()

    def _build_parts(self) -> None:
        """Build fresh parts and clear the adapter's once-per-streak flags (ADR-0093). `_is_drone_state_unknown`
        isn't here: `connect()` sets it True, and `__init__` False."""
        self._commands = CrazyflieCommands(lambda: self._link.crazyflie)
        """The commands sent to the drone (ADR-0093), with no setpoint stream."""
        self._take_off_and_landing = TakeOffAndLanding(self._commands)
        """Take-off and landing (ADR-0093), with no flight under way and no snapshot, so every command but the
        emergency stop raises until the first tick (ADR-0104). It keeps the commands it's built with, so it's built
        right after them."""
        self._log_blocks = LogBlocks(self._clock, lambda: self._link.crazyflie, take_over_flight=self._take_over_flight)
        """The log blocks, which own the telemetry buffer (ADR-0093), with no values: the wait for the first telemetry
        can't pass on values from an earlier link (ADR-0031), and there's no earlier drone timestamp, since the drone
        may have rebooted."""
        self._link = CrazyflieLink(
            self._clock, self._uri, self._cache_directory, take_over_flight=self._take_over_flight
        )
        """The radio link (ADR-0093), with no lost link and no thrust base report."""
        self._is_ignoring_hover = False
        """The latest hover was ignored because the drone isn't one that may be flying: the log line for
        it comes once per streak."""
        self._is_ignoring_estimate_reset = False
        """The latest estimate reset was ignored because the drone may be flying: the warning for it
        comes once per streak."""

    # --- Connection ---------------------------------------------------------

    def connect(self) -> None:
        """Raises while a link is open, also after a lost link: `disconnect()` comes first (ADR-0102).

        After a lost link, a step that fails ends it with the lost link's error, raised while handling the step's
        error so the traceback shows that error first. When the step was a wait that raised the lost link's error,
        that error passes through (ADR-0095)."""
        if self._link.has_link_to_close:
            # Before anything changes: new parts would lose track of the open link, and the except branch below
            # would close it.
            raise RuntimeError("Already connected: call disconnect() first, also after a lost link.")
        self._is_drone_state_unknown = True
        # A new link learns what the drone is doing from the drone: nothing carries over from an earlier one.
        self._build_parts()
        try:
            self._link.open()
            if not self._link.is_deck_attached("deck.bcFlow2", "deck.bcFlow"):  # Flow deck v2 or v1
                raise RuntimeError("Flow deck not detected: autonomous flight needs it.")
            # Find out whether the drone is flying before anything else touches it: the
            # estimate reset below expects a drone sitting still (ADR-0038).
            self._log_blocks.start_state_logging()
            drone_status = self._wait_for_drone_status()
            if self._take_over_flight:
                self._take_over_the_flight()
            else:
                self._raise_if_flying(drone_status)
                self._is_drone_state_unknown = False  # on the floor: a normal link close is safe from here
                self._reset_the_estimate_and_the_telemetry_buffer()
            self._link.write_thrust_base()
            self._log_blocks.start_remaining_logging(has_multiranger=self._link.is_deck_attached("deck.bcMultiranger"))
            self._wait_for_first_telemetry()
            self._log_whether_the_drone_arms_itself()
            self._log_whether_the_buzzer_deck_is_attached()
            if self._is_take_off_log_enabled:
                # Last, so it starts just before the first tick: cflib starts a block once it's created, and its run
                # counts from the first tick (ADR-0065, ADR-0104).
                self._log_blocks.create_take_off_block()
        except Exception:
            self._close_link()
            self._raise_if_lost_while_connecting()
            raise
        except BaseException:  # the interrupt signal among them: never replaced by the lost link's error (ADR-0095)
            self._close_link()
            raise

    def disconnect(self) -> None:
        if not self._link.has_link_to_close:
            return
        try:
            if not self._link.is_lost:
                self._land_silence_and_wait()
            if not self._link.is_lost_link_raised:
                # Lost since the last snapshot, or while disconnecting: the run must still end with an error.
                self._link.raise_if_lost()
        finally:
            # After a lost link, also one found while landing or waiting here.
            if self._link.is_lost:
                self._log_closing_after_the_lost_link()
            # Clean up even if landing failed.
            self._shut_down_link()

    def _land_silence_and_wait(self) -> None:
        """Disconnecting with the link up: land a drone that may be flying, silence the buzzer and keep the link
        open after it, then wait for not flying."""
        # cflib's close_link() sends a zero-thrust setpoint, which would drop a
        # flying drone. Land first and wait until the motors are stopped:
        # blocking is fine at shutdown.
        was_airborne = self._take_off_and_landing.is_airborne
        try:
            # The landing below updates only take-off and landing, so nothing else would stop the take-off block
            # (ADR-0065).
            self._log_blocks.stop_take_off_block()
            if self._take_off_and_landing.is_airborne:
                self._land_at_disconnect()
        except Exception:
            if was_airborne and not self._link.is_lost:
                land_as_a_last_resort(
                    lambda: self._link.crazyflie,
                    HEIGHT_IF_UNKNOWN / LAST_RESORT_LANDING_SPEED,
                    self._clock,
                    self._link.close_radio_link_only,
                )
            raise
        self._silence_and_keep_the_link_open()
        if self._take_off_and_landing.has_stopped_motors:
            # That setpoint also locks a drone that still reports flying (ADR-0058).
            self._wait_for_not_flying()

    def _land_at_disconnect(self) -> None:
        """The landing at disconnect, the backup for a tick loop that ended with the drone airborne (ADR-0083): it
        lands, or keeps a landing under way going, cutting short any take-off. It blocks until the motors are stopped,
        so only `disconnect()` may run it.

        Each pass stands in for a tick, and starts a tick's length after the previous one did (ADR-0104, ADR-0105).
        """
        start = self._clock.now()
        self._take_off_and_landing.update(self.take_snapshot(self._time_since_the_latest_update(start)))
        if self._take_off_and_landing.is_airborne:  # unless that update stopped the motors
            # In an initial climb, the update may just have sent one more climb setpoint: the final descent replaces
            # it at once.
            self._take_off_and_landing.land()
        while self._take_off_and_landing.is_landing:
            self._clock.sleep_until(start + TOUCHDOWN_POLL_PERIOD)
            previous_start, start = start, self._clock.now()
            self._take_off_and_landing.update(self.take_snapshot(start - previous_start))

    def _time_since_the_latest_update(self, start: float) -> float:
        """The first `dt` of a wait at disconnect: since the snapshot the latest update was given, or 0.0 with none
        (ADR-0105)."""
        latest = self._take_off_and_landing.snapshot
        return 0.0 if latest is None else start - latest.time

    # --- Commands -----------------------------------------------------------
    # Every command but the emergency stop carries `@after_first_snapshot`, so it raises before the first snapshot.
    # Those that judge the drone's state decide from the snapshot take-off and landing keeps from its update
    # (ADR-0104, ADR-0105).

    @property
    def has_snapshot(self) -> bool:
        """Whether an update has given take-off and landing a snapshot since `connect()`. `@after_first_snapshot`
        reads it (ADR-0105)."""
        return self._take_off_and_landing.snapshot is not None

    @after_first_snapshot
    def arm(self) -> None:
        snapshot = self._take_off_and_landing.snapshot_for_commands()
        status = snapshot.drone_status
        if status is not None:
            # The drone answers an arm request with only "refused", never why (ADR-0058).
            level = logging.WARNING if status.value.is_locked else logging.INFO
            logger.log(
                level,
                "Arm requested. The drone status, %.2f s old: armed %s, can arm %s, locked %s.",
                status.age(snapshot.time),
                yes_or_no(status.value.is_armed),
                yes_or_no(status.value.can_arm),
                yes_or_no(status.value.is_locked),
            )
        self._commands.arm()

    @after_first_snapshot
    def disarm(self) -> None:
        self._take_off_and_landing.stop_motors()
        self._commands.disarm()

    @after_first_snapshot
    def take_off(self, height: float) -> None:
        """Raises for a height at or below the final descent height: no hover there can fly (ADR-0056, ADR-0077)."""
        if height <= FINAL_DESCENT_HEIGHT:
            raise ValueError(
                f"Take-off height must be above the final descent height, {FINAL_DESCENT_HEIGHT:g} m: {height}"
            )
        if not self._take_off_and_landing.take_off(height, self._log_take_off_warnings):
            return
        self._is_ignoring_hover = False  # flying from now on: a hover on the floor later is a new streak
        # After the take-off's own commands (ADR-0065). The take-off just used the snapshot, so it's there.
        self._log_blocks.run_take_off_block(self._take_off_and_landing.snapshot_for_commands())

    @after_first_snapshot
    def land(self) -> None:
        self._take_off_and_landing.land()

    @after_first_snapshot
    def set_velocity(self, velocity: Vector3, yaw_rate_rad_per_s: float = 0.0) -> None:
        if self._take_off_and_landing.is_ignored_while_crossing_the_bad_flow_zone("Set-velocity"):
            return
        self._take_off_and_landing.cancel_landing()
        self._commands.send_velocity_setpoint(velocity, yaw_rate_rad_per_s)

    @after_first_snapshot
    def move_to(self, position: Vector3, duration: float) -> None:
        if duration <= 0.0:
            raise ValueError(f"Move duration must be positive: {duration}")
        if self._take_off_and_landing.is_ignored_while_crossing_the_bad_flow_zone("Move-to"):
            return
        self._take_off_and_landing.cancel_landing()
        self._commands.go_to(position, max(duration, MIN_MOVE_DURATION))

    @after_first_snapshot
    def hover(self) -> None:
        snapshot = self._take_off_and_landing.snapshot_for_commands()
        if self._take_off_and_landing.is_ignored_while_crossing_the_bad_flow_zone("Hover"):
            return
        if not self._take_off_and_landing.may_be_flying(snapshot):
            # Ignored on the floor: a hover is a go_to, and on the floor that would spin up
            # an armed drone's motors (ADR-0039).
            if not self._is_ignoring_hover:
                logger.info("Hover ignored: the drone isn't flying. Logged once per streak.")
                self._is_ignoring_hover = True
            return
        self._is_ignoring_hover = False  # this hover goes through: the streak is over
        self._take_off_and_landing.cancel_landing()
        # Holds at the high-level commander's own setpoint, or its own estimate after a setpoint stream, with no
        # radio delay, and keeps the yaw (ADR-0103).
        self._commands.go_to_relative(Vector3.ZERO, HOVER_SETTLE_DURATION)

    def emergency_stop(self) -> None:
        """Needs no snapshot: the kill switch calls it on its own thread, at any time (ADR-0013, ADR-0104)."""
        self._take_off_and_landing.emergency_stop()

    @after_first_snapshot
    def reset_estimate(self) -> None:
        snapshot = self._take_off_and_landing.snapshot_for_commands()
        # Re-judged from the tick's snapshot, so a take-off sent earlier in the tick still counts (ADR-0104).
        if self._take_off_and_landing.may_be_flying(snapshot):
            # Just after a take-off, the drone status still says not flying and the down
            # range still reads the floor, so the safety layer can't tell (ADR-0039).
            if not self._is_ignoring_estimate_reset:
                logger.warning("Estimate reset ignored: the drone may be flying. Warned once per streak.")
                self._is_ignoring_estimate_reset = True
            return
        self._is_ignoring_estimate_reset = False  # this reset goes through: the streak is over
        self._commands.send_estimate_reset(snapshot)

    @after_first_snapshot
    def chirp(self) -> None:
        self._commands.chirp()

    @after_first_snapshot
    def play_tone(self, pitch: float) -> None:
        self._commands.play_tone(pitch)

    @after_first_snapshot
    def silence(self) -> None:
        self._commands.silence()

    def take_snapshot(self, dt: float) -> Snapshot:
        """Raises after a lost link (ADR-0084). Every tick starts with a snapshot, so nothing else a tick calls
        needs its own check (ADR-0086)."""
        self._link.raise_if_lost()
        # "May be flying" is judged on the new copy's drone status and time (ADR-0104). Until then it says flying,
        # the safe side when unsure (ADR-0039).
        copy = self._log_blocks.telemetry.snapshot(
            dt, is_in_initial_climb=self._take_off_and_landing.is_in_initial_climb, may_be_flying=True
        )
        return dataclasses.replace(copy, may_be_flying=self._take_off_and_landing.may_be_flying(copy))

    def update_take_off_and_landing(self, snapshot: Snapshot) -> None:
        """Take-off and landing keeps `snapshot` for the tick's commands (ADR-0104). Also runs the take-off block's
        part of the tick (ADR-0065)."""
        self._take_off_and_landing.update(snapshot)
        self._log_blocks.update_take_off_block(snapshot)

    # --- Internals ----------------------------------------------------------

    def _close_link(self) -> None:
        """Only the radio link while the drone is airborne or its state is unknown: cflib's close_link() would drop a
        flying drone (ADR-0038)."""
        self._link.close(radio_link_only=self._take_off_and_landing.is_airborne or self._is_drone_state_unknown)

    def _raise_if_lost_while_connecting(self) -> None:
        """After a lost link, raise its error, unless a wait already did. Called while handling the failed step's
        error, which Python keeps as its context, not its cause: the loss made the step fail (ADR-0095)."""
        if not self._link.is_lost_link_raised:
            self._link.raise_if_lost()

    def _log_closing_after_the_lost_link(self) -> None:
        """Judged on the latest snapshot taken before the loss: a snapshot after it raises (ADR-0104). With none
        yet, a drone that's airborne may be flying."""
        if self._take_off_and_landing.may_be_flying(self._take_off_and_landing.snapshot):
            logger.error(
                "Closing without landing: the link is lost and the drone may still be flying. "
                "Run the rescue landing, or tools/emergency_stop.py with something soft under the drone."
            )
        else:
            logger.error("Closing without landing: the link is lost. The drone wasn't flying.")

    def _silence_and_keep_the_link_open(self) -> None:
        """Silence the buzzer, then keep the link open for WAIT_AFTER_SILENCE (ADR-0085). A write that fails gets
        a warning instead, and no wait."""
        if self._commands.silence_at_disconnect():
            self._clock.sleep_until(self._clock.now() + WAIT_AFTER_SILENCE)

    def _log_low_light_warning(self, snapshot: Snapshot) -> None:
        """At take-off, warn of sideways drift when the Flow deck sees little (ADR-0054). Never refuses.

        Image quality isn't in the snapshot (ADR-0050): its age is taken at the snapshot's time (ADR-0104)."""
        quality = self._log_blocks.latest_image_quality
        if quality is None or quality.is_stale(snapshot.time, STALE_AFTER):
            logger.warning("Taking off with the Flow deck's image quality unknown: it may be low light.")
        elif quality.value < LOW_LIGHT_IMAGE_QUALITY:
            logger.warning(
                "Low light: the Flow deck's image quality is %d (under %d). "
                "The take-off may drift sideways until flow arrives.",
                quality.value,
                LOW_LIGHT_IMAGE_QUALITY,
            )

    def _log_thrust_base_warning(self) -> None:
        """At take-off, warn of a slow climb unless the drone confirmed the thrust base (ADR-0061). Never refuses."""
        if not self._link.is_thrust_base_confirmed:
            logger.warning("Taking off without a confirmed thrust base: the climb may be slow.")

    def _log_take_off_warnings(self, snapshot: Snapshot) -> None:
        """Just before an initial climb: the low-light and thrust base warnings."""
        self._log_low_light_warning(snapshot)
        self._log_thrust_base_warning()

    def _shut_down_link(self) -> None:
        self._log_blocks.stop_log_blocks()
        self._close_link()

    # --- Test-only forwards to the parts (ADR-0093) --------------------------
    # TODO: test-only, until the tests reach the take-off and landing part themselves (#158).

    @property
    def _is_in_initial_climb(self) -> bool:
        return self._take_off_and_landing.is_in_initial_climb

    @property
    def _take_off_sent_at(self) -> float:
        return self._take_off_and_landing._take_off_sent_at

    @_take_off_sent_at.setter
    def _take_off_sent_at(self, sent_at: float) -> None:
        self._take_off_and_landing._take_off_sent_at = sent_at

    @property
    def _landing_approach_ends_at(self) -> float:
        return self._take_off_and_landing._landing_approach_ends_at

    @property
    def _has_stopped_motors(self) -> bool:
        return self._take_off_and_landing.has_stopped_motors

    @_has_stopped_motors.setter
    def _has_stopped_motors(self, has_stopped_motors: bool) -> None:
        self._take_off_and_landing._has_stopped_motors = has_stopped_motors

    # TODO: test-only, until the tests reach the log-block part themselves (#158).

    @property
    def _telemetry(self) -> TelemetryBuffer:
        return self._log_blocks.telemetry

    @property
    def _log_configs(self) -> list[LogConfig]:
        return self._log_blocks._log_configs

    @property
    def _latest_status_flags(self) -> int | None:
        return self._log_blocks.latest_status_flags

    @_latest_status_flags.setter
    def _latest_status_flags(self, status_flags: int | None) -> None:
        self._log_blocks._latest_status_flags = status_flags

    @property
    def _latest_image_quality(self) -> Stamped[int] | None:
        return self._log_blocks.latest_image_quality

    @_latest_image_quality.setter
    def _latest_image_quality(self, quality: Stamped[int] | None) -> None:
        self._log_blocks._latest_image_quality = quality

    @property
    def _take_off_block(self) -> LogConfig | None:
        return self._log_blocks._take_off_block

    @_take_off_block.setter
    def _take_off_block(self, block: LogConfig | None) -> None:
        self._log_blocks._take_off_block = block

    @property
    def _is_take_off_block_running(self) -> bool:
        return self._log_blocks._is_take_off_block_running

    @_is_take_off_block_running.setter
    def _is_take_off_block_running(self, is_running: bool) -> None:
        self._log_blocks._is_take_off_block_running = is_running

    @property
    def _on_state(self) -> Callable[[int, dict[str, float], LogConfig], None]:
        return self._log_blocks._on_state

    @property
    def _on_down_range(self) -> Callable[[int, dict[str, float], LogConfig], None]:
        return self._log_blocks._on_down_range

    @property
    def _on_diagnostic(self) -> Callable[[int, dict[str, float], LogConfig], None]:
        return self._log_blocks._on_diagnostic

    @property
    def _on_controller(self) -> Callable[[int, dict[str, float], LogConfig], None]:
        return self._log_blocks._on_controller

    @property
    def _on_take_off_block(self) -> Callable[[int, dict[str, float], LogConfig], None]:
        return self._log_blocks._on_take_off_block

    @property
    def _on_multiranger(self) -> Callable[[int, dict[str, float], LogConfig], None]:
        return self._log_blocks._on_multiranger

    # TODO: test-only, until the tests reach the link part themselves (#158).

    @property
    def _sync_crazyflie(self) -> SyncCrazyflie | None:
        return self._link._sync_crazyflie

    @_sync_crazyflie.setter
    def _sync_crazyflie(self, sync_crazyflie: SyncCrazyflie | None) -> None:
        self._link._sync_crazyflie = sync_crazyflie

    @property
    def _on_connection_lost(self) -> Callable[[str, str], None]:
        return self._link._on_connection_lost

    @property
    def _on_thrust_base_reported(self) -> Callable[[str, str], None]:
        return self._link._on_thrust_base_reported

    @property
    def _is_thrust_base_confirmed(self) -> bool:
        return self._link.is_thrust_base_confirmed

    # --- Connect's and disconnect's steps -----------------------------------

    def _wait_for_drone_status(self) -> DroneStatus:
        """Return the drone status of the first state packet since connecting (ADR-0038).

        It arrives after the state block started, so it's fresh. A status that
        never arrives is a time-limit error: unknown fails safe.
        """
        self._wait_until(
            lambda: self._log_blocks.latest_status_flags is not None,
            TELEMETRY_WAIT_TIME_LIMIT,
            lambda: (
                f"Waiting for the drone's status took longer than {TELEMETRY_WAIT_TIME_LIMIT:g} s. "
                "Check the Crazyflie is in range, and that its firmware logs its status."
            ),
        )
        status_flags = self._log_blocks.latest_status_flags
        if status_flags is None:
            raise RuntimeError("The drone's status vanished after it arrived")  # the callback never clears it
        return drone_status_from_flags(status_flags)

    def _take_over_the_flight(self) -> None:
        """Take over the flight: count the drone as flying, whatever its status says, and skip the estimate
        reset (ADR-0038)."""
        logger.warning("Taking over the flight: no estimate reset.")
        self._take_off_and_landing.take_over_flight()
        self._is_drone_state_unknown = False

    def _raise_if_flying(self, drone_status: DroneStatus) -> None:
        """Refuse a drone whose status says flying, before the estimate reset (ADR-0038)."""
        if drone_status.is_flying:
            # Its state stays unknown, so closing the link sends nothing that could stop its motors (ADR-0038).
            # A drone that just landed ends up here too: its status says flying for a while after the motors
            # stop (ADR-0032).
            raise RuntimeError(
                "The drone is still flying: run the rescue landing, or wait a few seconds if it just landed."
            )

    def _reset_the_estimate_and_the_telemetry_buffer(self) -> None:
        """Send the estimate reset, then replace the telemetry buffer, dropping every value from before it
        (ADR-0038, ADR-0054)."""
        # No wait for the estimate to settle: the safety layer judges it at each take-off request (ADR-0054).
        # The snapshot, taken just before, is only for the reset's log line (ADR-0104).
        self._commands.send_estimate_reset(self.take_snapshot(0.0))
        # The state block kept streaming, so drop what it wrote before the reset (ADR-0038).
        # Nothing waits for the reset, so values from before it can still arrive until it
        # reaches the drone, and a take-off judged on them may be refused (ADR-0054).
        self._log_blocks.replace_telemetry_buffer()

    def _wait_for_first_telemetry(self) -> None:
        """Return once every telemetry value has arrived once (ADR-0031)."""
        missing_values: list[str] = []

        def has_every_value() -> bool:
            nonlocal missing_values
            missing_values = self._log_blocks.telemetry.missing_values()
            return not missing_values

        # The message uses the list from the check that timed out: a value arriving just after
        # it can't change what the message says.
        self._wait_until(
            has_every_value,
            TELEMETRY_WAIT_TIME_LIMIT,
            lambda: self._first_telemetry_time_limit_message(missing_values),
        )

    def _first_telemetry_time_limit_message(self, missing_values: list[str]) -> str:
        message = (
            f"Waiting for the first telemetry took longer than "
            f"{TELEMETRY_WAIT_TIME_LIMIT:g} s. Still missing: {', '.join(missing_values)}. "
        )
        if self._take_over_flight and ("position estimate" in missing_values or "velocity estimate" in missing_values):
            # The status wait already got a state packet, which carries the estimates too, so
            # every packet received had a value that isn't finite for the missing estimate
            # (ADR-0045). A take-over's drone may be in the air or on the floor: in the air, it
            # can't follow our landings, which are position commands.
            return message + (
                "If the drone is in the air, it can't land under control without its estimate: "
                "use tools/emergency_stop.py, with something soft under the drone first."
            )
        return message + "Check the Crazyflie is in range, and that its firmware logs these values."

    def _wait_for_not_flying(self) -> None:
        """Wait until a fresh drone status says not flying, so the link close can't lock the drone (ADR-0058).

        At the time limit, warns and returns: the link closes anyway. Each pass takes a snapshot (ADR-0104).
        """
        # The last pass's drone status. A cast, not an annotation: pyright can't see is_not_flying() set it, so after
        # a plain `= None` it would take the lines below the None check as unreachable and not check them.
        status = cast(Stamped[DroneStatus] | None, None)
        previous_start: float | None = None

        def is_not_flying() -> bool:
            nonlocal status, previous_start
            # dt start to start, as in the landing at disconnect (ADR-0105).
            start = self._clock.now()
            dt = self._time_since_the_latest_update(start) if previous_start is None else start - previous_start
            previous_start = start
            snapshot = self.take_snapshot(dt)
            status = snapshot.drone_status
            if status is None or status.is_stale(snapshot.time, STALE_AFTER):
                return False
            return not status.value.is_flying

        try:
            self._wait_until(
                is_not_flying,
                NOT_FLYING_TIME_LIMIT,
                lambda: (
                    f"The drone still didn't report not flying after {NOT_FLYING_TIME_LIMIT:g} s of waiting. "
                    "Closing the link anyway: if it still counts as flying, it may lock and need a power cycle."
                ),
            )
        except TimeoutError as error:
            logger.warning("%s", error)
            return
        if status is None:
            return  # can't happen: the wait just saw it in the last pass's snapshot
        if status.value.is_locked:
            logger.warning("The drone reports it's locked: it refuses to arm until it's power cycled.")
        else:
            logger.info("The drone reports not flying and isn't locked. Can arm: %s.", yes_or_no(status.value.can_arm))

    def _wait_until(
        self, is_done: Callable[[], bool], time_limit: float, time_limit_message: Callable[[], str]
    ) -> None:
        """Wait up to `time_limit` seconds for `is_done()`, or raise a TimeoutError.

        Checks every wait slice. Unlike cflib's waits (ADR-0029), a plain sleep
        ends at once on the interrupt signal, so this needs no helper thread.
        A lost link ends the wait at once with its error (ADR-0084).
        """
        deadline = self._clock.now() + time_limit
        while not is_done():
            self._link.raise_if_lost()
            now = self._clock.now()
            if now >= deadline:
                raise TimeoutError(time_limit_message())
            self._clock.sleep_until(min(deadline, now + WAIT_SLICE))

    def _log_whether_the_drone_arms_itself(self) -> None:
        """Log once whether the firmware arms the drone by itself (ADR-0037)."""
        status_flags = self._log_blocks.latest_status_flags
        if status_flags is None:
            return  # can't happen once the first telemetry has arrived (ADR-0031)
        if (status_flags >> BIT_IS_AUTO_ARMED) & 1:
            logger.info("The drone arms itself (auto-arming is on): a disarm won't last.")
        else:
            logger.info("The drone doesn't arm itself: it needs an arm request before it can fly.")

    def _log_whether_the_buzzer_deck_is_attached(self) -> None:
        """Log once whether the Buzzer deck is attached (ADR-0053). Flying doesn't need it."""
        if self._link.is_deck_attached("deck.bcBuzzer"):
            logger.info("Buzzer deck detected.")
        else:
            logger.info("No Buzzer deck: buzzer commands will make no sound.")
