# pyright: basic
# Basic mode because cflib has no type hints (ADR-0004). Everything this module
# exposes is fully typed; the looseness stays inside this file.
"""The Crazyflie adapter: provides the drone interface on a real Crazyflie.

Written from the installed cflib source and docs/cflib-primer.md (ADR-0010).
In this package, assumptions still to check in field tests are marked VERIFY.

It only sends and receives: what to send, and whether it's safe, was decided before. How the interface maps onto cflib:
- Telemetry: log blocks stream into the shared TelemetryBuffer, converted to
  SI units. Position, velocity and drone status share one block, so they come
  from the same moment (ADR-0021).
- Velocity setpoints (steering mode): low-level world-frame setpoints.
- Level setpoints, across the bad-flow zone: low-level altHold setpoints (ADR-0048).
- High-level moves: the high-level commander, which plans and flies trajectories on the drone.
"""

import logging
from collections.abc import Callable
from typing import assert_never, cast

from cflib.crazyflie.supervisor import BIT_IS_AUTO_ARMED

from crazyflie_behavior.drone.connection_helpers import (
    ALREADY_CONNECTED_MESSAGE,
    STILL_FLYING_MESSAGE,
    LinkClosure,
    choose_link_closure,
    make_lost_link_message,
)
from crazyflie_behavior.drone.crazyflie.adapter_tuning import (
    DroneProfile,
    LinkTuning,
    LogPeriods,
)
from crazyflie_behavior.drone.crazyflie.commands import CrazyflieCommands, land_as_a_last_resort
from crazyflie_behavior.drone.crazyflie.link import CrazyflieLink
from crazyflie_behavior.drone.crazyflie.log_blocks import LogBlocks, TakeOffBlock, make_drone_status_from_flags
from crazyflie_behavior.drone.crazyflie.time_limit import WAIT_SLICE
from crazyflie_behavior.drone.interface import DroneInterface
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
from crazyflie_behavior.flight_state import FlightState, take_over_flight
from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.log_helpers import format_yes_or_no
from crazyflie_behavior.reading_limits import ReadingLimits
from crazyflie_behavior.snapshot import DroneStatus, Snapshot, Stamped
from crazyflie_behavior.take_off_and_landing_tuning import TakeOffAndLandingTuning
from crazyflie_behavior.timing.clock import Clock

logger = logging.getLogger(__name__)

DEFAULT_URI = "radio://0/80/2M/E7E7E7E7E7"


class CrazyflieAdapter:
    """Provides the drone interface over the Crazyradio."""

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
        accepts a drone that is flying, skips the estimate reset and returns a flight that's already
        started. It also skips the diagnostic and controller blocks (ADR-0067).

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
        self._has_seen_drone_on_floor = False
        """Whether `connect()` has seen the drone on the floor. Until then nothing says so, so a failed connect closes
        only the radio link, with no zero-thrust setpoint (ADR-0038)."""
        self._build_parts()

    def _build_parts(self) -> None:
        """Build fresh parts, so nothing carries over from an earlier link (ADR-0093)."""
        self._commands = CrazyflieCommands(lambda: self._link.crazyflie, reading_limits=self._reading_limits)
        """The commands sent to the drone (ADR-0093). No setpoint stream has started yet."""
        self._log_blocks = LogBlocks(
            self._clock,
            lambda: self._link.crazyflie,
            take_over_flight=self._take_over_flight,
            log_periods=self._log_periods,
        )
        """The log blocks, which own the telemetry buffer (ADR-0093), with no values: the wait for the first telemetry
        can't pass on values from an earlier link (ADR-0031), and it keeps no drone timestamp from an earlier
        link, since the drone may have rebooted and restarted its clock."""
        self._take_off_block: TakeOffBlock | None = None
        """None until the end of `connect()`, and without `--take-off-log` (ADR-0065)."""
        self._link = CrazyflieLink(
            self._clock,
            self._uri,
            self._cache_directory,
            take_over_flight=self._take_over_flight,
            link_tuning=self._link_tuning,
            drone_profile=self._drone_profile,
        )
        """The radio link (ADR-0093), with no lost link, and no thrust base or velocity cap confirmed yet."""

    def make_interface(self) -> DroneInterface:
        """This adapter as the drone interface."""
        return DroneInterface(
            connect=self.connect,
            take_snapshot=self.take_snapshot,
            send=self.send,
            disconnect=self.disconnect,
            emergency_stop=self.emergency_stop,
        )

    # --- Connection ---------------------------------------------------------

    def connect(self) -> FlightState:
        """Opens the link, refuses a flying drone unless it takes over the flight, resets the estimate of a drone on
        the floor, and waits for the drone's first telemetry (ADR-0031, ADR-0038). Raises if a link is already open,
        also after a lost link: `disconnect()` comes first (ADR-0102). Returns the flight state to start from.

        After a lost link, a step of connect's that fails ends connect with the lost link's error, raised while
        handling the step's error so the traceback shows the step's error first. When the step was a wait that raised
        the lost link's error, that error passes through (ADR-0095)."""
        if self._link.has_link_to_close:
            # Before anything changes: new parts would lose track of the open link, and a check after them would
            # read the new, unopened one and never raise.
            raise RuntimeError(ALREADY_CONNECTED_MESSAGE)
        self._has_seen_drone_on_floor = False
        self._build_parts()
        try:
            self._link.open()
            if not self._link.is_deck_attached("deck.bcFlow2", "deck.bcFlow"):  # Flow deck v2 or v1
                raise RuntimeError("Flow deck not detected: autonomous flight needs it.")
            # Find out whether the drone is flying before anything else touches it: the
            # estimate reset below expects a drone sitting still (ADR-0038).
            self._log_blocks.start_state_block()
            drone_status = self._wait_for_drone_status()
            if self._take_over_flight:
                flight_state = self._take_over_the_flight()
            else:
                self._raise_if_flying(drone_status)
                self._has_seen_drone_on_floor = True  # a normal link close is safe from here
                self._reset_the_estimate_and_the_telemetry_buffer()
                flight_state = FlightState()
            self._link.write_drone_profile()
            self._log_blocks.start_remaining_blocks(has_multiranger=self._link.is_deck_attached("deck.bcMultiranger"))
            self._wait_for_first_telemetry()
            self._log_whether_the_drone_arms_itself()
            self._log_whether_the_buzzer_deck_is_attached()
            if self._is_take_off_log_enabled:
                # Last, so it starts just before the first tick: cflib starts a block once it's created, and its run
                # counts from the first tick (ADR-0065, ADR-0104).
                self._take_off_block = self._log_blocks.create_take_off_block()
        except Exception:
            self._close_link(flight_state=None)
            self._raise_if_lost_while_connecting()
            raise
        except BaseException:  # the interrupt signal among them: never replaced by the lost link's error (ADR-0095)
            self._close_link(flight_state=None)
            raise
        return flight_state

    def disconnect(self, flight_state: FlightState | None) -> None:
        """Blocks: it waits for what it sends to arrive, and for the drone to report not flying after a motor stop."""
        if not self._link.has_link_to_close:
            return
        try:
            if flight_state is not None and not self._link.is_lost:
                self._prepare_to_close_link(flight_state)
            if not self._link.is_lost_link_raised:
                # Lost since the last snapshot, or while disconnecting: the run must still end with an error.
                self._link.raise_if_lost()
        finally:
            # After a lost link, also one found while waiting here.
            if flight_state is not None and self._link.is_lost:
                logger.error("%s", make_lost_link_message(flight_state))
            self._log_blocks.stop_log_blocks()
            self._close_link(flight_state)

    def _prepare_to_close_link(self, flight_state: FlightState) -> None:
        """Disconnecting with the link up: the last-resort landing for a flight that's still started (ADR-0084).
        Otherwise silence the buzzer and, after a motor stop, wait for not flying (ADR-0058)."""
        link_closure = choose_link_closure(flight_state)
        if link_closure is LinkClosure.LAST_RESORT_LANDING:
            # First of all, so nothing that raises can keep it from going out.
            tuning = self._take_off_and_landing_tuning
            land_as_a_last_resort(
                lambda: self._link.crazyflie,
                tuning.height_if_unknown / tuning.last_resort_landing_speed,
                self._clock,
                self._link.close_radio_link_only,
            )
            return
        # No tick takes a snapshot any more, so nothing else would stop the take-off block (ADR-0065).
        if self._take_off_block is not None:
            self._take_off_block.stop()
        self._silence_and_keep_the_link_open()
        if link_closure is LinkClosure.WAIT_FOR_NOT_FLYING:
            # cflib's zero-thrust setpoint at close_link() also locks a drone that still reports flying (ADR-0058).
            self._wait_for_not_flying()

    # --- The ticks ------------------------------------------------------------

    def take_snapshot(self, dt: float) -> Snapshot:
        """Raises after a lost link (ADR-0084). Every tick starts with a snapshot, so nothing else a tick calls
        needs its own check (ADR-0086). It also stops the take-off block once its run is over."""
        self._link.raise_if_lost()
        snapshot = self._log_blocks.make_snapshot(dt)
        if self._take_off_block is not None:
            self._take_off_block.update(snapshot.time)
        return snapshot

    def send(self, command: DroneCommand) -> None:
        commands = self._commands
        match command:
            case Arm():
                commands.arm()
            case StartTakeOff():
                self._log_take_off_warnings()  # before the command, so a send that hangs can't lose them
                commands.send_level_setpoint(command.vertical_speed)
                snapshot = self._log_blocks.latest_snapshot
                if self._take_off_block is not None and snapshot is not None:
                    self._take_off_block.start(snapshot.time)  # after the take-off's own command (ADR-0065)
            case LevelSetpoint():
                commands.send_level_setpoint(command.vertical_speed)
            case VelocitySetpoint():
                commands.send_velocity_setpoint(command.velocity, command.yaw_rate_rad_per_s)
            case HighLevelMove():
                commands.go_to(command.position, command.duration)
            case RelativeHighLevelMove():
                commands.go_to_relative(command.offset, command.duration)
            case HighLevelDescent():
                commands.go_to_relative(Vector3(0.0, 0.0, -command.distance), command.duration, linear=True)
            case StopMotors():
                commands.stop_motors()
            case ResetEstimate():
                commands.send_estimate_reset(self._log_blocks.latest_snapshot)
            case Chirp():
                commands.chirp()
            case Tone():
                commands.play_tone(command.pitch)
            case Silence():
                commands.silence()
            case _:
                # Pyright's basic mode doesn't report a command without a case, so this does.
                assert_never(command)

    def emergency_stop(self) -> None:
        self._commands.emergency_stop()

    # --- Internals ----------------------------------------------------------

    def _close_link(self, flight_state: FlightState | None) -> None:
        """Only the radio link while a flight is started, or if `connect()` failed before it saw the drone on the floor:
        cflib's close_link() would drop a flying drone (ADR-0038). `flight_state` is None when `connect()` failed."""
        may_be_flying = (
            not self._has_seen_drone_on_floor if flight_state is None else flight_state.flight_started_at is not None
        )
        self._link.close(radio_link_only=may_be_flying)

    def _raise_if_lost_while_connecting(self) -> None:
        """After a lost link, raise its error, unless a wait already did. Called in the failed step's except block,
        so Python attaches the step's error as this error's context (ADR-0095)."""
        if not self._link.is_lost_link_raised:
            self._link.raise_if_lost()

    def _silence_and_keep_the_link_open(self) -> None:
        """Silence the buzzer, then keep the link open for `wait_after_silence` (ADR-0085). A write that fails gets
        a warning instead, and no wait."""
        if self._commands.silence_at_disconnect():
            self._clock.sleep_until(self._clock.now() + self._link_tuning.wait_after_silence)

    def _log_take_off_warnings(self) -> None:
        """Just before an initial climb: the low-light, thrust base and velocity cap warnings. None of them refuses
        the take-off."""
        warnings = (
            self._get_low_light_warning(),
            self._get_thrust_base_warning(),
            self._get_velocity_cap_warning(),
        )
        for warning in warnings:
            if warning is not None:
                logger.warning("%s", warning)

    def _get_low_light_warning(self) -> str | None:
        """The take-off may drift sideways when the Flow deck sees little (ADR-0054). Image quality isn't in the
        snapshot (ADR-0050)."""
        quality = self._log_blocks.get_fresh_image_quality(self._reading_limits.stale_after)
        low_light_image_quality = self._drone_profile.low_light_image_quality
        if quality is None:
            return "Taking off with the Flow deck's image quality unknown: it may be low light."
        if quality < low_light_image_quality:
            return (
                f"Low light: the Flow deck's image quality is {quality} (under {low_light_image_quality}). "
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

    def _take_over_the_flight(self) -> FlightState:
        """Take over the flight: count it as started, with no take-off grace, so whether the drone is possibly flying
        follows its status (ADR-0038, ADR-0039). `connect()` skips the estimate reset for it."""
        logger.warning("Taking over the flight: no estimate reset.")
        return take_over_flight(self.take_snapshot(0.0).time)

    def _raise_if_flying(self, drone_status: DroneStatus) -> None:
        """Refuse a drone whose status says flying, before the estimate reset (ADR-0038)."""
        if drone_status.is_flying:
            # A drone that just landed ends up here too: its status says flying for a while after the motors
            # stop (ADR-0032).
            raise RuntimeError(STILL_FLYING_MESSAGE)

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

        def is_not_flying() -> bool:
            nonlocal status
            snapshot = self.take_snapshot(0.0)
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
            logger.info("The drone arms itself (auto-arming is on).")
        else:
            logger.info("The drone doesn't arm itself: it needs an arm request before it can fly.")

    def _log_whether_the_buzzer_deck_is_attached(self) -> None:
        """Log once whether the Buzzer deck is attached (ADR-0053). Flying doesn't need it."""
        if self._link.is_deck_attached("deck.bcBuzzer"):
            logger.info("Buzzer deck detected.")
        else:
            logger.info("No Buzzer deck: buzzer commands will make no sound.")
