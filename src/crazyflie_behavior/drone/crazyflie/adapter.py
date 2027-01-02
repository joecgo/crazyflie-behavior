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
- Velocity setpoints: low-level world-frame setpoints.
- Level setpoints, across the bad-flow zone: low-level altHold setpoints (ADR-0048).
- High-level moves: the high-level commander, which plans and flies trajectories on the drone.
"""

import logging
from collections.abc import Iterator
from dataclasses import dataclass, replace
from typing import assert_never

from cflib.crazyflie.log import LogConfig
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
from crazyflie_behavior.drone.crazyflie.commands import (
    MovementCommands,
    land_as_a_last_resort,
    send_arm,
    send_chirp,
    send_estimate_reset,
    send_silence,
    send_tone,
    silence_at_disconnect,
)
from crazyflie_behavior.drone.crazyflie.link import CrazyflieLink
from crazyflie_behavior.drone.crazyflie.log_blocks import (
    PacketReceiver,
    TakeOffBlock,
    make_drone_status_from_flags,
    start_remaining_blocks,
    start_state_block,
    start_take_off_block,
)
from crazyflie_behavior.drone.crazyflie.time_limit import WAIT_SLICE
from crazyflie_behavior.drone.crazyflie.written_profile import WrittenProfile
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
from crazyflie_behavior.flight_state import FlightState, make_taken_over_flight
from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.log_helpers import format_yes_or_no
from crazyflie_behavior.reading_limits import ReadingLimits
from crazyflie_behavior.snapshot import DroneStatus, Snapshot
from crazyflie_behavior.take_off_and_landing_tuning import TakeOffAndLandingTuning
from crazyflie_behavior.timing.clock import Clock

logger = logging.getLogger(__name__)

DEFAULT_URI = "radio://0/80/2M/E7E7E7E7E7"


@dataclass(frozen=True, slots=True)
class CrazyflieSettings:
    """What a run sets once for the Crazyflie adapter. The tuning groups are the run's (ADR-0115)."""

    reading_limits: ReadingLimits
    """The same ones the safety rules read, from the tick context's tuning."""
    take_off_and_landing_tuning: TakeOffAndLandingTuning
    """The same one the safety rules read, from the tick context's tuning."""
    link_tuning: LinkTuning
    log_periods: LogPeriods
    drone_profile: DroneProfile
    uri: str = DEFAULT_URI
    cache_directory: str = "./cache"
    take_over_flight: bool = False
    """Only the rescue landing program sets this (ADR-0038). `connect()` then accepts a drone that is flying, skips the
    estimate reset and returns a flight that's already started. It also skips the diagnostic and controller blocks
    (ADR-0067)."""
    is_take_off_log_enabled: bool = False
    """Run the take-off block, from the end of connect until `take_off_block_duration` after the first tick, and from
    each take-off (ADR-0063, ADR-0065, ADR-0104)."""


@dataclass(frozen=True, slots=True)
class _Connection:
    """What the adapter keeps for one radio link, from just before it opens until it's closed. `connect()` starts a new
    one, so nothing carries over from an earlier link (ADR-0093)."""

    settings: CrazyflieSettings
    link: CrazyflieLink
    movement_commands: MovementCommands
    """The commands that move the drone or stop its motors. It remembers the running setpoint stream, which a high-level
    move or a motor stop has to end."""
    receiver: PacketReceiver
    written_profile: WrittenProfile
    has_seen_drone_on_floor: bool = False
    """Whether `connect()` has checked that the drone status says not flying. A take-over never checks. Until then a
    failed connect closes only the radio link, with no zero-thrust setpoint (ADR-0038)."""
    log_configs: tuple[LogConfig, ...] = ()
    """Every log block started, for `disconnect()` to stop. Empty until the end of `connect()`."""
    take_off_block: TakeOffBlock | None = None
    """None until the end of `connect()`, and without `--take-off-log` (ADR-0065)."""


class CrazyflieAdapter:
    """Provides the drone interface over the Crazyradio."""

    def __init__(self, clock: Clock) -> None:
        self._clock = clock
        self._connection: _Connection | None = None
        """None while there's no link to close: before `connect()`, and once the link is closed."""
        self._latest_snapshot: Snapshot | None = None
        """The last one taken since `connect()` started. The take-off block's run counts from its time, the low-light
        warning judges the image quality at it, and an estimate reset logs its estimate."""

    def _make_connection(self, settings: CrazyflieSettings) -> _Connection:
        link = CrazyflieLink(self._clock, settings.uri, settings.cache_directory, link_tuning=settings.link_tuning)
        return _Connection(
            settings,
            link,
            MovementCommands(link.crazyflie),
            PacketReceiver(self._clock),
            WrittenProfile(settings.drone_profile),
        )

    def _get_connection(self) -> _Connection:
        if self._connection is None:
            raise RuntimeError("Not connected: call connect() first.")
        return self._connection

    def make_interface(self, settings: CrazyflieSettings) -> DroneInterface:
        """This adapter as the drone interface, whose `connect` connects with `settings`."""
        return DroneInterface(
            connect=lambda: self.connect(settings),
            take_snapshot=self.take_snapshot,
            send=self.send,
            disconnect=self.disconnect,
            emergency_stop=self.emergency_stop,
        )

    # --- Connection ---------------------------------------------------------

    def connect(self, settings: CrazyflieSettings) -> FlightState:
        """Opens the link, refuses a flying drone unless it takes over the flight, resets the estimate of a drone on
        the floor, and waits for the drone's first telemetry (ADR-0031, ADR-0038). Raises if a link is already open,
        also after a lost link: `disconnect()` comes first (ADR-0102). Returns the flight state to start from.

        When a step fails and the link is lost, connect raises the lost link's error, and the traceback shows the step's
        error before it. If the step was a wait that raised the lost link's error itself, connect raises only that one
        (ADR-0095)."""
        if self._connection is not None:
            raise RuntimeError(ALREADY_CONNECTED_MESSAGE)  # a new connection would lose track of the open link
        # Tracked from before the link opens, so cleanup always finds it.
        self._connection = self._make_connection(settings)
        self._latest_snapshot = None
        link, receiver = self._connection.link, self._connection.receiver
        crazyflie = link.crazyflie
        try:
            link.open()
            if not link.is_deck_attached("deck.bcFlow2", "deck.bcFlow"):  # Flow deck v2 or v1
                raise RuntimeError("Flow deck not detected: autonomous flight needs it.")
            # Find out whether the drone is flying before anything else touches it: the
            # estimate reset below expects a drone sitting still (ADR-0038).
            state_block = start_state_block(crazyflie, receiver, settings.log_periods)
            drone_status = self._wait_for_drone_status()
            if settings.take_over_flight:
                flight_state = self._take_over_the_flight()
            else:
                _raise_if_flying(drone_status)
                # A normal link close is safe from here.
                self._connection = replace(self._get_connection(), has_seen_drone_on_floor=True)
                self._reset_the_estimate_and_the_telemetry_buffer()
                flight_state = FlightState()
            self._get_connection().written_profile.write(crazyflie, take_over_flight=settings.take_over_flight)
            remaining_blocks = start_remaining_blocks(
                crazyflie,
                receiver,
                settings.log_periods,
                has_multiranger=link.is_deck_attached("deck.bcMultiranger"),
                take_over_flight=settings.take_over_flight,
            )
            self._wait_for_first_telemetry()
            self._log_whether_the_drone_arms_itself()
            self._log_whether_the_buzzer_deck_is_attached()
            log_configs = (state_block, *remaining_blocks)
            take_off_block: TakeOffBlock | None = None
            if settings.is_take_off_log_enabled:
                # Last, so it starts just before the first tick: cflib starts a block once it's created, and its run
                # counts from the first tick (ADR-0065, ADR-0104).
                take_off_config = start_take_off_block(crazyflie, receiver, settings.log_periods)
                log_configs = (*log_configs, take_off_config)
                take_off_block = TakeOffBlock(take_off_config, settings.log_periods.take_off_block_duration)
            self._connection = replace(self._get_connection(), log_configs=log_configs, take_off_block=take_off_block)
        except Exception:
            self._close_link(flight_state=None)
            # After a lost link, raise its error instead of the step's, unless a wait raised it already. Python keeps
            # the step's error as its context (ADR-0095).
            if not link.is_lost_link_raised:
                link.raise_if_lost()
            raise
        except BaseException:  # the interrupt signal among them: never replaced by the lost link's error (ADR-0095)
            self._close_link(flight_state=None)
            raise
        return flight_state

    def disconnect(self, flight_state: FlightState | None) -> None:
        """Blocks: it waits for what it sends to arrive, and for the drone to report not flying after a motor stop."""
        if self._connection is None:
            return
        link, log_configs = self._connection.link, self._connection.log_configs
        try:
            if flight_state is not None and not link.is_lost:
                self._send_last_commands(flight_state)
            if not link.is_lost_link_raised:
                # Lost since the last snapshot, or while disconnecting: the run must still end with an error.
                link.raise_if_lost()
        finally:
            # After a lost link, also one found while waiting here.
            if flight_state is not None and link.is_lost:
                logger.error("%s", make_lost_link_message(flight_state))
            for log_config in log_configs:
                log_config.stop()
            self._close_link(flight_state)

    def _send_last_commands(self, flight_state: FlightState) -> None:
        """Only with the link up. For a flight that's still started, the last-resort landing, which also closes the
        radio link (ADR-0084). Otherwise silence the buzzer and, after a motor stop, wait for not flying (ADR-0058)."""
        connection = self._get_connection()
        link_closure = choose_link_closure(flight_state)
        if link_closure is LinkClosure.LAST_RESORT_LANDING:
            # First of all, so nothing that raises can keep it from going out.
            tuning = connection.settings.take_off_and_landing_tuning
            land_as_a_last_resort(
                connection.link.crazyflie,
                tuning.height_if_unknown / tuning.last_resort_landing_speed,
                self._clock,
                connection.link.close_radio_link_only,
            )
            return
        # No tick takes a snapshot any more, so nothing else would stop the take-off block (ADR-0065).
        if connection.take_off_block is not None:
            connection.take_off_block.stop()
        self._silence_and_keep_the_link_open()
        if link_closure is LinkClosure.WAIT_FOR_NOT_FLYING:
            # cflib's zero-thrust setpoint at close_link() also locks a drone that still reports flying (ADR-0058).
            self._wait_for_not_flying()

    # --- The ticks ------------------------------------------------------------

    def take_snapshot(self, dt: float) -> Snapshot:
        """Raises after a lost link (ADR-0084). Every tick starts with a snapshot, so nothing else a tick calls
        needs its own check (ADR-0086). It also stops the take-off block once its run is over."""
        connection = self._get_connection()
        connection.link.raise_if_lost()
        snapshot = connection.receiver.telemetry_buffer.make_snapshot(dt)
        self._latest_snapshot = snapshot
        if connection.take_off_block is not None:
            connection.take_off_block.update(snapshot.time)
        return snapshot

    def send(self, command: DroneCommand) -> None:
        connection = self._get_connection()
        crazyflie, movement_commands = connection.link.crazyflie, connection.movement_commands
        snapshot = self._latest_snapshot
        match command:
            case Arm():
                send_arm(crazyflie)
            case StartTakeOff():
                self._log_take_off_warnings(connection)  # before the command, so a send that hangs can't lose them
                movement_commands.send_level_setpoint(command.vertical_speed)
                if connection.take_off_block is not None and snapshot is not None:
                    connection.take_off_block.start(snapshot.time)  # after the take-off's own command (ADR-0065)
            case LevelSetpoint():
                movement_commands.send_level_setpoint(command.vertical_speed)
            case VelocitySetpoint():
                movement_commands.send_velocity_setpoint(command.velocity, command.yaw_rate_rad_per_s)
            case HighLevelMove():
                movement_commands.go_to(command.position, command.duration)
            case RelativeHighLevelMove():
                movement_commands.go_to_relative(command.offset, command.duration)
            case HighLevelDescent():
                movement_commands.go_to_relative(Vector3(0.0, 0.0, -command.distance), command.duration, linear=True)
            case StopMotors():
                movement_commands.stop_motors()
            case ResetEstimate():
                send_estimate_reset(crazyflie, snapshot, connection.settings.reading_limits)
            case Chirp():
                send_chirp(crazyflie)
            case Tone():
                send_tone(crazyflie, command.pitch)
            case Silence():
                send_silence(crazyflie)
            case _:
                # Pyright's basic mode doesn't report a command without a case, so this does.
                assert_never(command)

    def emergency_stop(self) -> None:
        self._get_connection().movement_commands.emergency_stop()

    # --- Internals ----------------------------------------------------------

    def _close_link(self, flight_state: FlightState | None) -> None:
        """Only the radio link if the drone may be flying: cflib's close_link() would drop it (ADR-0038). `flight_state`
        is None when `connect()` never returned one.

        A close counts as done however it ends, also by the interrupt signal or its own error, so no link is closed
        twice (ADR-0114)."""
        connection = self._get_connection()
        may_be_flying = _may_be_flying(flight_state, has_seen_drone_on_floor=connection.has_seen_drone_on_floor)
        try:
            connection.link.close(radio_link_only=may_be_flying)
        finally:
            self._connection = None

    def _silence_and_keep_the_link_open(self) -> None:
        """Silence the buzzer, then keep the link open for `wait_after_silence` (ADR-0085). A write that fails gets
        a warning instead, and no wait."""
        connection = self._get_connection()
        if silence_at_disconnect(connection.link.crazyflie):
            self._clock.sleep_until(self._clock.now() + connection.settings.link_tuning.wait_after_silence)

    def _log_take_off_warnings(self, connection: _Connection) -> None:
        """Just before an initial climb: the low-light, thrust base and velocity cap warnings. None of them refuses
        the take-off."""
        settings, snapshot = connection.settings, self._latest_snapshot
        # Image quality isn't in the snapshot (ADR-0050).
        image_quality = (
            None
            if snapshot is None
            else connection.receiver.get_fresh_image_quality(snapshot.time, settings.reading_limits.stale_after)
        )
        warnings = (
            _get_low_light_warning(image_quality, settings.drone_profile.low_light_image_quality),
            _get_thrust_base_warning(connection.written_profile.is_thrust_base_confirmed),
            _get_velocity_cap_warning(connection.written_profile.is_velocity_cap_confirmed),
        )
        for warning in warnings:
            if warning is not None:
                logger.warning("%s", warning)

    # --- Connect's and disconnect's steps -----------------------------------

    def _wait_for_drone_status(self) -> DroneStatus:
        """Wait for a packet of the state block since connecting, then return the drone status of the latest one
        (ADR-0038).

        It arrived after the state block started, so it's fresh. A status that
        never arrives is a time-limit error: unknown fails safe.
        """
        connection = self._get_connection()
        receiver, time_limit = connection.receiver, connection.settings.link_tuning.telemetry_wait_time_limit
        for _ in self._repeat_for(time_limit):
            drone_status_flags = receiver.latest_drone_status_flags
            if drone_status_flags is not None:
                return make_drone_status_from_flags(drone_status_flags)
        raise TimeoutError(
            f"Waiting for the drone's status took longer than {time_limit:g} s. "
            "Check the Crazyflie is in range, and that its firmware logs its status."
        )

    def _take_over_the_flight(self) -> FlightState:
        """Take over the flight: count it as started, with no take-off grace, so whether the drone is possibly flying
        follows its status (ADR-0038, ADR-0039). `connect()` skips the estimate reset for it."""
        logger.warning("Taking over the flight: no estimate reset.")
        return make_taken_over_flight(self.take_snapshot(0.0).time)

    def _reset_the_estimate_and_the_telemetry_buffer(self) -> None:
        """Send the estimate reset, then clear the telemetry buffer, dropping every value from before it
        (ADR-0038, ADR-0054)."""
        # No wait for the estimate to settle: the safety layer judges it at each take-off request (ADR-0054).
        # The snapshot, taken just before, is only for the reset's log line (ADR-0104).
        snapshot = self.take_snapshot(0.0)
        connection = self._get_connection()
        send_estimate_reset(connection.link.crazyflie, snapshot, connection.settings.reading_limits)
        # The state block kept streaming, so drop what it wrote before the reset (ADR-0038).
        # Nothing waits for the reset, so values from before it can still arrive until it
        # reaches the drone, and a take-off judged on them may be refused (ADR-0054).
        connection.receiver.telemetry_buffer.clear()

    def _wait_for_first_telemetry(self) -> None:
        """Return once every telemetry value has arrived once (ADR-0031)."""
        connection = self._get_connection()
        settings, telemetry_buffer = connection.settings, connection.receiver.telemetry_buffer
        time_limit = settings.link_tuning.telemetry_wait_time_limit
        missing_values: list[str] = []
        for _ in self._repeat_for(time_limit):
            missing_values = telemetry_buffer.find_missing_values()
            if not missing_values:
                return
        # The message uses the list from the last check: a value arriving just after
        # it can't change what the message says.
        raise TimeoutError(
            _format_first_telemetry_time_limit_message(
                missing_values, time_limit, take_over_flight=settings.take_over_flight
            )
        )

    def _wait_for_not_flying(self) -> None:
        """Wait until a fresh drone status says not flying, so the link close can't lock the drone (ADR-0058).

        At the time limit, warns and returns: the link closes anyway. Each pass takes a snapshot (ADR-0104).
        """
        settings = self._get_connection().settings
        time_limit = settings.link_tuning.not_flying_time_limit
        for _ in self._repeat_for(time_limit):
            snapshot = self.take_snapshot(0.0)
            status = snapshot.drone_status
            if status is None or status.is_stale(snapshot.time, settings.reading_limits.stale_after):
                continue
            if status.value.is_flying:
                continue
            # Not flying: the link can close.
            if status.value.is_locked:
                logger.warning("The drone reports it's locked: it refuses to arm until it's power cycled.")
            else:
                can_arm = format_yes_or_no(status.value.can_arm)
                logger.info("The drone reports not flying and isn't locked. Can arm: %s.", can_arm)
            return
        logger.warning(
            "The drone still didn't report not flying after %g s of waiting. "
            "Closing the link anyway: if it still counts as flying, it may lock and need a power cycle.",
            time_limit,
        )

    def _repeat_for(self, time_limit: float) -> Iterator[None]:
        """Repeat a `for` loop's body every wait slice, for up to `time_limit` seconds, with one last pass at the time
        limit. The body returns once what it waits for is there, so the code after the loop is for a timeout.

        Unlike cflib's waits (ADR-0029), a plain sleep ends at once on the interrupt signal, so this needs no helper
        thread. A lost link ends the wait at the next pass, with its error (ADR-0084).
        """
        link = self._get_connection().link
        deadline = self._clock.now() + time_limit
        while True:
            yield
            link.raise_if_lost()
            now = self._clock.now()
            if now >= deadline:
                return
            self._clock.sleep_until(min(deadline, now + WAIT_SLICE))

    def _log_whether_the_drone_arms_itself(self) -> None:
        """Log once whether the firmware arms the drone by itself (ADR-0037)."""
        drone_status_flags = self._get_connection().receiver.latest_drone_status_flags
        if drone_status_flags is None:
            return  # can't happen once the first telemetry has arrived (ADR-0031)
        if (drone_status_flags >> BIT_IS_AUTO_ARMED) & 1:
            logger.info("The drone arms itself (auto-arming is on).")
        else:
            logger.info("The drone doesn't arm itself: it needs an arm request before it can fly.")

    def _log_whether_the_buzzer_deck_is_attached(self) -> None:
        """Log once whether the Buzzer deck is attached (ADR-0053). Flying doesn't need it."""
        if self._get_connection().link.is_deck_attached("deck.bcBuzzer"):
            logger.info("Buzzer deck detected.")
        else:
            logger.info("No Buzzer deck: buzzer commands will make no sound.")


# --- Pure functions: each one only works out its answer -----------------------


def _raise_if_flying(drone_status: DroneStatus) -> None:
    """Refuse a drone whose status says flying, before the estimate reset (ADR-0038)."""
    if drone_status.is_flying:
        # A drone that just landed ends up here too: its status says flying for a while after the motors
        # stop (ADR-0032).
        raise RuntimeError(STILL_FLYING_MESSAGE)


def _may_be_flying(flight_state: FlightState | None, *, has_seen_drone_on_floor: bool) -> bool:
    """Whether the drone may be flying as its link closes: a flight is started, or `connect()` failed before it saw the
    drone on the floor. `flight_state` is None when `connect()` never returned one."""
    if flight_state is None:
        return not has_seen_drone_on_floor
    return flight_state.flight_started_at is not None


def _format_first_telemetry_time_limit_message(
    missing_values: list[str], time_limit: float, *, take_over_flight: bool
) -> str:
    message = (
        f"Waiting for the first telemetry took longer than {time_limit:g} s. "
        f"Still missing: {', '.join(missing_values)}. "
    )
    if take_over_flight and ("position estimate" in missing_values or "velocity estimate" in missing_values):
        # The status wait already got a packet of the state block, which carries the estimates too. One that
        # isn't finite is dropped, so an estimate that's still missing was never finite (ADR-0045). A
        # take-over's drone may be in the air or on the floor: in the air, it can't follow our landings, which
        # steer by the estimate.
        return message + (
            "If the drone is in the air, it can't land under control without its estimate: "
            "use tools/emergency_stop.py, with something soft under the drone first."
        )
    return message + "Check the Crazyflie is in range, and that its firmware logs these values."


def _get_low_light_warning(image_quality: int | None, low_light_image_quality: int) -> str | None:
    """The take-off may drift sideways when the Flow deck sees little (ADR-0054). `image_quality` is None when it's
    unknown."""
    if image_quality is None:
        return "Taking off with the Flow deck's image quality unknown: it may be low light."
    if image_quality < low_light_image_quality:
        return (
            f"Low light: the Flow deck's image quality is {image_quality} (under {low_light_image_quality}). "
            "The take-off may drift sideways until flow arrives."
        )
    return None


def _get_thrust_base_warning(is_thrust_base_confirmed: bool) -> str | None:
    """The climb may be slow unless the drone confirmed the thrust base (ADR-0061)."""
    if is_thrust_base_confirmed:
        return None
    return "Taking off without a confirmed thrust base: the climb may be slow."


def _get_velocity_cap_warning(is_velocity_cap_confirmed: bool) -> str | None:
    """Moves may be faster than planned unless the drone confirmed the velocity cap (ADR-0126)."""
    if is_velocity_cap_confirmed:
        return None
    return "Taking off without a confirmed velocity cap: moves may be faster than planned."
