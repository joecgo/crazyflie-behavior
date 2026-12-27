# pyright: basic
# Basic mode because cflib has no type hints (ADR-0004). Everything this module
# exposes is fully typed; the looseness stays inside this file.
"""The Crazyflie adapter: implements the drone interface on a real Crazyflie.

Written from the installed cflib source and docs/cflib-primer.md (ADR-0010).
In this package, assumptions still to check in field tests are marked VERIFY.

How the interface maps onto cflib:
- Telemetry: log blocks stream into the shared TelemetryBuffer, converted to
  SI units. Position, velocity and drone status share one block, so they come
  from the same moment (ADR-0021).
- Steering mode (set_velocity): low-level world-frame velocity setpoints.
- Take-off and landing cross the bad-flow zone level, on low-level altHold
  setpoints that update_take_off_and_landing sends each tick (ADR-0048, ADR-0055).
- Move-to mode (move_to), hover, and the rest of take-off and landing: the
  high-level commander, which plans and flies trajectories on the drone.
"""

import logging
from collections.abc import Callable
from typing import cast

from cflib.crazyflie.supervisor import BIT_IS_AUTO_ARMED

from crazyflie_behavior.drone.crazyflie.adapter_tuning import (
    DroneProfile,
    LinkTuning,
    LogPeriods,
)
from crazyflie_behavior.drone.crazyflie.commands import CrazyflieCommands, land_as_a_last_resort
from crazyflie_behavior.drone.crazyflie.link import CrazyflieLink
from crazyflie_behavior.drone.crazyflie.log_blocks import LogBlocks, make_drone_status_from_flags
from crazyflie_behavior.drone.crazyflie.take_off_and_landing import TakeOffAndLanding
from crazyflie_behavior.drone.crazyflie.time_limit import WAIT_SLICE
from crazyflie_behavior.drone.first_snapshot import after_first_snapshot
from crazyflie_behavior.drone.interface import DroneInterface
from crazyflie_behavior.flight_state import FlightState, HighLevelMove, RelativeHighLevelMove, VelocitySetpoint
from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.log_helpers import Streak, format_yes_or_no
from crazyflie_behavior.reading_limits import ReadingLimits
from crazyflie_behavior.snapshot import DroneStatus, Snapshot, Stamped
from crazyflie_behavior.take_off_and_landing_events import TakeOffAndLandingEvent
from crazyflie_behavior.take_off_and_landing_tuning import TakeOffAndLandingTuning
from crazyflie_behavior.timing.clock import Clock
from crazyflie_behavior.timing.tick_rate import TICK_RATE

logger = logging.getLogger(__name__)

DEFAULT_URI = "radio://0/80/2M/E7E7E7E7E7"

LANDING_AT_DISCONNECT_PASS_PERIOD = 1.0 / TICK_RATE
"""Seconds between the passes of the landing at disconnect: a tick period (ADR-0104, ADR-0105)."""


class CrazyflieAdapter(DroneInterface):
    """Drives a real Crazyflie over the Crazyradio."""

    def __init__(
        self,
        clock: Clock,
        uri: str = DEFAULT_URI,
        cache_directory: str = "./cache",
        *,
        reading_limits: ReadingLimits,
        take_off_and_landing_tuning: TakeOffAndLandingTuning,
        link_tuning: LinkTuning,
        log_periods: LogPeriods,
        drone_profile: DroneProfile,
        take_over_flight: bool = False,
        is_take_off_log_enabled: bool = False,
    ) -> None:
        """The tuning groups are the run's (ADR-0115). The safety rules read the same `reading_limits` and
        `take_off_and_landing_tuning`, from the tick context's tuning.

        `take_over_flight`: only the rescue landing program sets this (ADR-0038). `connect()` then
        accepts a drone that is flying, skips the estimate reset and counts the drone as
        airborne, with no take-off grace. It also skips the diagnostic and controller blocks
        (ADR-0067).

        `is_take_off_log_enabled`: run the take-off block, from the end of connect until `take_off_block_duration`
        after the first tick, and from each take-off (ADR-0063, ADR-0065, ADR-0104)."""
        self._clock = clock
        self._uri = uri
        self._cache_directory = cache_directory
        self._take_over_flight = take_over_flight
        self._is_take_off_log_enabled = is_take_off_log_enabled
        self._reading_limits = reading_limits
        self._take_off_and_landing_tuning = take_off_and_landing_tuning
        self._link_tuning = link_tuning
        self._log_periods = log_periods
        self._drone_profile = drone_profile
        self._is_drone_state_unknown = False
        """True from the start of `connect()` until the drone is known to be on the floor or its
        flight is taken over (ADR-0038). It stays True when the drone is found flying and refused:
        while True, nothing says the drone is on the floor, so the link is closed without a zero-thrust
        setpoint."""
        self._build_parts_and_streaks()

    def _build_parts_and_streaks(self) -> None:
        """Build fresh parts and end the adapter's streaks (ADR-0093, ADR-0111). `_is_drone_state_unknown`
        isn't here: `connect()` sets it True, and `__init__` False."""
        self._commands = CrazyflieCommands(lambda: self._link.crazyflie, reading_limits=self._reading_limits)
        """The commands sent to the drone (ADR-0093). No setpoint stream has started yet."""
        self._take_off_and_landing = TakeOffAndLanding(
            self._commands, reading_limits=self._reading_limits, tuning=self._take_off_and_landing_tuning
        )
        """Take-off and landing (ADR-0093), with no flight under way and no snapshot, so every drone interface command
        but the emergency stop raises until the first tick (ADR-0104). It's given the commands part, so it's built
        after it."""
        self._log_blocks = LogBlocks(
            self._clock,
            lambda: self._link.crazyflie,
            take_over_flight=self._take_over_flight,
            log_periods=self._log_periods,
        )
        """The log blocks, which own the telemetry buffer (ADR-0093), with no values: the wait for the first telemetry
        can't pass on values from an earlier link (ADR-0031), and it keeps no drone timestamp from an earlier
        link, since the drone may have rebooted and restarted its clock."""
        self._link = CrazyflieLink(
            self._clock,
            self._uri,
            self._cache_directory,
            take_over_flight=self._take_over_flight,
            link_tuning=self._link_tuning,
            drone_profile=self._drone_profile,
        )
        """The radio link (ADR-0093), with no lost link, and no thrust base or velocity cap confirmed yet."""
        self._ignored_on_the_floor_streak = Streak()
        """Hovers and moves ignored while `is_possibly_flying` is false: the log line comes once per streak."""
        self._ignored_estimate_reset_streak = Streak()
        """Estimate resets ignored because the drone is possibly flying: the warning comes once per streak."""

    # --- Connection ---------------------------------------------------------

    def connect(self) -> None:
        """Opens the link, refuses a flying drone unless it takes over the flight, resets the estimate of a drone on
        the floor, and waits for the drone's first telemetry (ADR-0031, ADR-0038). Raises if a link is already open,
        also after a lost link: `disconnect()` comes first (ADR-0102).

        After a lost link, a step of connect's that fails ends connect with the lost link's error, raised while
        handling the step's error so the traceback shows the step's error first. When the step was a wait that raised
        the lost link's error, that error passes through (ADR-0095)."""
        if self._link.has_link_to_close:
            # Before anything changes: new parts would lose track of the open link, and a check after them would
            # read the new, unopened one and never raise.
            raise RuntimeError("Already connected: call disconnect() first, also after a lost link.")
        self._is_drone_state_unknown = True
        # A new link learns what the drone is doing from the drone: nothing carries over from an earlier one.
        self._build_parts_and_streaks()
        try:
            self._link.open()
            if not self._link.is_deck_attached("deck.bcFlow2", "deck.bcFlow"):  # Flow deck v2 or v1
                raise RuntimeError("Flow deck not detected: autonomous flight needs it.")
            # Find out whether the drone is flying before anything else touches it: the
            # estimate reset below expects a drone sitting still (ADR-0038).
            self._log_blocks.start_state_block()
            drone_status = self._wait_for_drone_status()
            if self._take_over_flight:
                self._take_over_the_flight()
            else:
                self._raise_if_flying(drone_status)
                self._is_drone_state_unknown = False  # on the floor: a normal link close is safe from here
                self._reset_the_estimate_and_the_telemetry_buffer()
            self._link.write_drone_profile()
            self._log_blocks.start_remaining_blocks(has_multiranger=self._link.is_deck_attached("deck.bcMultiranger"))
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
        """Disconnecting with the link up: land the drone if take-off and landing counts it as airborne, with the
        last-resort landing if that fails (ADR-0084); silence the buzzer and keep the link open after it; then, after a
        motor stop with no take-off or emergency stop since, wait for not flying (ADR-0058)."""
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
                tuning = self._take_off_and_landing_tuning
                land_as_a_last_resort(
                    lambda: self._link.crazyflie,
                    tuning.height_if_unknown / tuning.last_resort_landing_speed,
                    self._clock,
                    self._link.close_radio_link_only,
                )
            raise
        self._silence_and_keep_the_link_open()
        if self._take_off_and_landing.has_stopped_motors:
            # cflib's zero-thrust setpoint at close_link() also locks a drone that still reports flying (ADR-0058).
            self._wait_for_not_flying()

    def _land_at_disconnect(self) -> None:
        """The landing at disconnect, the backup for a tick loop that ended with the drone airborne (ADR-0083): it
        lands, or keeps a landing under way going, cutting short any take-off. It blocks until the motors are stopped,
        so only `disconnect()` may run it.

        Each pass stands in for a tick, and starts a tick period after the previous one did (ADR-0104, ADR-0105).
        """
        start = self._clock.now()
        self._take_off_and_landing.update(self.take_snapshot(self._compute_time_since_the_latest_update(start)))
        if self._take_off_and_landing.is_airborne:  # unless that update stopped the motors
            # In an initial climb, the update may just have sent one more climb setpoint: the final descent replaces
            # it at once.
            self._take_off_and_landing.land()
        while self._take_off_and_landing.is_landing:
            self._clock.sleep_until(start + LANDING_AT_DISCONNECT_PASS_PERIOD)
            previous_start = start
            start = self._clock.now()
            self._take_off_and_landing.update(self.take_snapshot(start - previous_start))
        # No tick step reads the landing at disconnect's events, so they're dropped (ADR-0121).
        self._take_off_and_landing.drain_events()

    def _compute_time_since_the_latest_update(self, start: float) -> float:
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
        snapshot = self._take_off_and_landing.get_snapshot_for_commands()
        status = snapshot.drone_status
        if status is not None:
            # The drone answers an arm request with only "refused", never why (ADR-0058).
            level = logging.WARNING if status.value.is_locked else logging.INFO
            logger.log(
                level,
                "Arm requested. The drone status, %.2f s old: armed %s, can arm %s, locked %s.",
                status.compute_age(snapshot.time),
                format_yes_or_no(status.value.is_armed),
                format_yes_or_no(status.value.can_arm),
                format_yes_or_no(status.value.is_locked),
            )
        self._commands.arm()

    @after_first_snapshot
    def disarm(self) -> None:
        """Stop the motors through take-off and landing, so it no longer counts the drone as airborne, then disarm."""
        self._take_off_and_landing.stop_motors()
        self._commands.disarm()

    @after_first_snapshot
    def take_off(self, height: float) -> None:
        """Raises for a height at or below the final descent height, where the initial climb ends: a take-off's
        target must be above it (ADR-0056, ADR-0077)."""
        final_descent_height = self._take_off_and_landing_tuning.final_descent_height
        if height <= final_descent_height:
            raise ValueError(
                f"Take-off height must be above the final descent height, {final_descent_height:g} m: {height}"
            )
        if self._take_off_and_landing.log_if_ignored_while_crossing_the_bad_flow_zone("Take-off"):
            return
        snapshot = self._take_off_and_landing.get_snapshot_for_commands()
        if not self._take_off_and_landing.is_possibly_flying(snapshot):
            # Before the first command, so a send that hangs can't lose them.
            self._log_take_off_warnings(snapshot)
            # A new flight from the floor: a hover, move or reset ignored after it is a new streak. A take-off while
            # already flying ends neither streak.
            self._ignored_on_the_floor_streak.end()
            self._ignored_estimate_reset_streak.end()
        self._take_off_and_landing.take_off(height)
        # After the take-off's own commands (ADR-0065).
        self._log_blocks.start_take_off_block(snapshot)

    @after_first_snapshot
    def land(self) -> None:
        self._take_off_and_landing.land()

    @after_first_snapshot
    def set_velocity(self, velocity: Vector3, yaw_rate_rad_per_s: float = 0.0) -> None:
        if self._take_off_and_landing.log_if_ignored_while_crossing_the_bad_flow_zone("Set-velocity"):
            return
        self._take_off_and_landing.cancel_phase()
        setpoint = VelocitySetpoint(velocity, yaw_rate_rad_per_s)
        self._take_off_and_landing.send(setpoint)

    @after_first_snapshot
    def move_to(self, position: Vector3, duration: float) -> None:
        if duration <= 0.0:
            raise ValueError(f"Move duration must be positive: {duration}")
        if self._take_off_and_landing.log_if_ignored_while_crossing_the_bad_flow_zone("Move-to"):
            return
        if self._log_if_ignored_on_the_floor("Move-to"):
            return
        self._take_off_and_landing.cancel_phase()
        move = HighLevelMove(position, max(duration, self._take_off_and_landing_tuning.min_move_duration))
        self._take_off_and_landing.send(move)

    @after_first_snapshot
    def hover(self) -> None:
        if self._take_off_and_landing.log_if_ignored_while_crossing_the_bad_flow_zone("Hover"):
            return
        if self._log_if_ignored_on_the_floor("Hover"):
            return
        self._take_off_and_landing.cancel_phase()
        # The drone holds at the high-level commander's own setpoint, or at its own position estimate after a
        # setpoint stream: both are on board, so no telemetry delay goes into it. It keeps the yaw (ADR-0103).
        hover = RelativeHighLevelMove(Vector3.ZERO, self._take_off_and_landing_tuning.hover_settle_duration)
        self._take_off_and_landing.send(hover)

    def emergency_stop(self) -> None:
        """Needs no snapshot, so it can go out at any time (ADR-0104). Not safe from another thread: the tick that's
        running can undo its change to the flight state."""
        self._take_off_and_landing.emergency_stop()

    @after_first_snapshot
    def reset_estimate(self) -> None:
        snapshot = self._take_off_and_landing.get_snapshot_for_commands()
        # Judged on the flight state as it is now, so a take-off sent earlier in this tick counts. The snapshot is from
        # before it (ADR-0104).
        if self._take_off_and_landing.is_possibly_flying(snapshot):
            # Just after a take-off, the drone status still says not flying and the down
            # range still reads the floor, so the estimate reset's rules let it through (ADR-0039).
            if self._ignored_estimate_reset_streak.start():
                logger.warning("Estimate reset ignored: the drone is possibly flying. Warned once per streak.")
            return
        self._ignored_estimate_reset_streak.end()  # this reset goes through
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
        return self._log_blocks.telemetry_buffer.make_snapshot(dt)

    def get_flight_state(self) -> FlightState:
        return self._take_off_and_landing.flight_state

    def update_take_off_and_landing(self, snapshot: Snapshot) -> None:
        """Moves a take-off or landing under way on by one tick, and keeps `snapshot` for the tick's commands
        (ADR-0055, ADR-0104). Also runs the take-off block's part of the tick (ADR-0065)."""
        self._take_off_and_landing.update(snapshot)
        self._log_blocks.update_take_off_block(snapshot)

    def drain_events(self) -> tuple[TakeOffAndLandingEvent, ...]:
        return self._take_off_and_landing.drain_events()

    # --- Internals ----------------------------------------------------------

    def _log_if_ignored_on_the_floor(self, command: str) -> bool:
        """Whether a hover or a move is ignored: it is unless the drone is possibly flying. Each is a high-level move,
        and on the floor one would spin up an armed drone's motors (ADR-0039).

        Logs an ignored command once per streak, so it updates the streak.
        """
        snapshot = self._take_off_and_landing.get_snapshot_for_commands()
        if self._take_off_and_landing.is_possibly_flying(snapshot):
            self._ignored_on_the_floor_streak.end()  # this command goes through
            return False
        if self._ignored_on_the_floor_streak.start():
            logger.info("%s ignored: the drone isn't flying. Logged once per streak.", command)
        return True

    def _close_link(self) -> None:
        """Only the radio link while the drone is airborne or its state is unknown: cflib's close_link() would drop a
        flying drone (ADR-0038)."""
        self._link.close(radio_link_only=self._take_off_and_landing.is_airborne or self._is_drone_state_unknown)

    def _raise_if_lost_while_connecting(self) -> None:
        """After a lost link, raise its error, unless a wait already did. Called in the failed step's except block,
        so Python attaches the step's error as this error's context (ADR-0095)."""
        if not self._link.is_lost_link_raised:
            self._link.raise_if_lost()

    def _log_closing_after_the_lost_link(self) -> None:
        """Whether the drone is possibly flying is judged on the snapshot the latest update was given, from before the
        loss: a snapshot after it raises (ADR-0104). With none yet, a drone that's airborne is possibly flying."""
        if self._take_off_and_landing.is_possibly_flying(self._take_off_and_landing.snapshot):
            logger.error(
                "Closing without landing: the link is lost and the drone is possibly still flying. "
                "Run the rescue landing, or tools/emergency_stop.py with something soft under the drone."
            )
        else:
            logger.error("Closing without landing: the link is lost. The drone wasn't flying.")

    def _silence_and_keep_the_link_open(self) -> None:
        """Silence the buzzer, then keep the link open for `wait_after_silence` (ADR-0085). A write that fails gets
        a warning instead, and no wait."""
        if self._commands.silence_at_disconnect():
            self._clock.sleep_until(self._clock.now() + self._link_tuning.wait_after_silence)

    def _log_take_off_warnings(self, snapshot: Snapshot) -> None:
        """Just before an initial climb: the low-light, thrust base and velocity cap warnings. None of them refuses
        the take-off."""
        warnings = (
            self._get_low_light_warning(snapshot),
            self._get_thrust_base_warning(),
            self._get_velocity_cap_warning(),
        )
        for warning in warnings:
            if warning is not None:
                logger.warning("%s", warning)

    def _get_low_light_warning(self, snapshot: Snapshot) -> str | None:
        """The take-off may drift sideways when the Flow deck sees little (ADR-0054).

        Image quality isn't in the snapshot (ADR-0050): its age is taken at the snapshot's time (ADR-0104)."""
        quality = self._log_blocks.latest_image_quality
        low_light_image_quality = self._drone_profile.low_light_image_quality
        if quality is None or quality.is_stale(snapshot.time, self._reading_limits.stale_after):
            return "Taking off with the Flow deck's image quality unknown: it may be low light."
        if quality.value < low_light_image_quality:
            return (
                f"Low light: the Flow deck's image quality is {quality.value} (under {low_light_image_quality}). "
                "The take-off may drift sideways until flow arrives."
            )
        return None

    def _get_thrust_base_warning(self) -> str | None:
        """The climb may be slow unless the drone confirmed the thrust base (ADR-0061)."""
        if self._link.is_thrust_base_confirmed:
            return None
        return "Taking off without a confirmed thrust base: the climb may be slow."

    def _get_velocity_cap_warning(self) -> str | None:
        """Moves may be faster than planned unless the drone confirmed the velocity cap (ADR-0126)."""
        if self._link.is_velocity_cap_confirmed:
            return None
        return "Taking off without a confirmed velocity cap: moves may be faster than planned."

    def _shut_down_link(self) -> None:
        self._log_blocks.stop_log_blocks()
        self._close_link()

    # --- Connect's and disconnect's steps -----------------------------------

    def _wait_for_drone_status(self) -> DroneStatus:
        """Wait for a packet of the state block since connecting, then return the drone status of the latest one
        (ADR-0038).

        It arrived after the state block started, so it's fresh. A status that
        never arrives is a time-limit error: unknown fails safe.
        """
        time_limit = self._link_tuning.telemetry_wait_time_limit
        self._wait_until(
            lambda: self._log_blocks.latest_drone_status_flags is not None,
            time_limit,
            lambda: (
                f"Waiting for the drone's status took longer than {time_limit:g} s. "
                "Check the Crazyflie is in range, and that its firmware logs its status."
            ),
        )
        drone_status_flags = self._log_blocks.latest_drone_status_flags
        if drone_status_flags is None:
            raise RuntimeError("The drone's status vanished after it arrived")  # the callback never clears it
        return make_drone_status_from_flags(drone_status_flags)

    def _take_over_the_flight(self) -> None:
        """Take over the flight: count the drone as airborne, with no take-off grace, so whether it is possibly flying
        follows its status (ADR-0038, ADR-0039). `connect()` skips the estimate reset for it."""
        logger.warning("Taking over the flight: no estimate reset.")
        self._take_off_and_landing.take_over_flight(self.take_snapshot(0.0))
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
            missing_values = self._log_blocks.telemetry_buffer.find_missing_values()
            return not missing_values

        # The message uses the list from the check that timed out: a value arriving just after
        # it can't change what the message says.
        self._wait_until(
            has_every_value,
            self._link_tuning.telemetry_wait_time_limit,
            lambda: self._format_first_telemetry_time_limit_message(missing_values),
        )

    def _format_first_telemetry_time_limit_message(self, missing_values: list[str]) -> str:
        message = (
            f"Waiting for the first telemetry took longer than "
            f"{self._link_tuning.telemetry_wait_time_limit:g} s. Still missing: {', '.join(missing_values)}. "
        )
        if self._take_over_flight and ("position estimate" in missing_values or "velocity estimate" in missing_values):
            # The status wait already got a packet of the state block, which carries the estimates too, so
            # every packet received had a value that isn't finite for the missing estimate
            # (ADR-0045). A take-over's drone may be in the air or on the floor: in the air, it
            # can't follow our landings, which steer by the estimate.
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
            dt = self._compute_time_since_the_latest_update(start) if previous_start is None else start - previous_start
            previous_start = start
            snapshot = self.take_snapshot(dt)
            status = snapshot.drone_status
            if status is None or status.is_stale(snapshot.time, self._reading_limits.stale_after):
                return False
            return not status.value.is_flying

        time_limit = self._link_tuning.not_flying_time_limit
        try:
            self._wait_until(
                is_not_flying,
                time_limit,
                lambda: (
                    f"The drone still didn't report not flying after {time_limit:g} s of waiting. "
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
            logger.info(
                "The drone reports not flying and isn't locked. Can arm: %s.", format_yes_or_no(status.value.can_arm)
            )

    def _wait_until(
        self, is_done: Callable[[], bool], time_limit: float, time_limit_message: Callable[[], str]
    ) -> None:
        """Wait up to `time_limit` seconds for `is_done()`, or raise a TimeoutError.

        Checks every wait slice. Unlike cflib's waits (ADR-0029), a plain sleep
        ends at once on the interrupt signal, so this needs no helper thread.
        A lost link ends the wait at the next check, with its error (ADR-0084).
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
        drone_status_flags = self._log_blocks.latest_drone_status_flags
        if drone_status_flags is None:
            return  # can't happen once the first telemetry has arrived (ADR-0031)
        if (drone_status_flags >> BIT_IS_AUTO_ARMED) & 1:
            logger.info("The drone arms itself (auto-arming is on): a disarm won't last.")
        else:
            logger.info("The drone doesn't arm itself: it needs an arm request before it can fly.")

    def _log_whether_the_buzzer_deck_is_attached(self) -> None:
        """Log once whether the Buzzer deck is attached (ADR-0053). Flying doesn't need it."""
        if self._link.is_deck_attached("deck.bcBuzzer"):
            logger.info("Buzzer deck detected.")
        else:
            logger.info("No Buzzer deck: buzzer commands will make no sound.")
