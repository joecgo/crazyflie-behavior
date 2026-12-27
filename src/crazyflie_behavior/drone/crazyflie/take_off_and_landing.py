"""Take-off and landing, for both adapters: the initial climb, the landing approach and the final descent.

What to do next is decided by pure functions: the phase, the flight state and the snapshot in, a `_PhaseStep` out.
`TakeOffAndLanding` does the rest. It keeps the phase and the flight state, logs each step's events and sends its
command through `FlightCommands`, so it never imports cflib. It reads no clock and no telemetry buffer, and never
blocks: it decides from the snapshots `update()` hands it.
"""

import logging
from dataclasses import dataclass, field, replace
from typing import Protocol

from crazyflie_behavior.drone.crazyflie.conversions import compute_move_duration
from crazyflie_behavior.drone.crazyflie.flow import has_fresh_flow
from crazyflie_behavior.drone.first_snapshot import NO_SNAPSHOT_MESSAGE
from crazyflie_behavior.flight_state import (
    FlightState,
    HighLevelDescent,
    HighLevelMove,
    LevelSetpoint,
    MovementCommand,
    RelativeHighLevelMove,
    VelocitySetpoint,
    add_down_range,
    add_movement,
    compute_final_descent_time_limit,
    end_flight_with_emergency_stop,
    end_flight_with_motor_stop,
    get_fresh_down_distance,
    get_highest_down_distance,
    has_touched_down,
    is_final_descent_time_limit_up,
    is_in_initial_climb,
    is_possibly_flying,
    start_flight,
    take_over_flight,
)
from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.log_helpers import Streak
from crazyflie_behavior.reading_limits import ReadingLimits
from crazyflie_behavior.snapshot import Snapshot, Stale, get_unusable_reason
from crazyflie_behavior.take_off_and_landing_events import TakeOffAndLandingEvent, TakeOffAndLandingEventKind
from crazyflie_behavior.take_off_and_landing_tuning import TakeOffAndLandingTuning

logger = logging.getLogger(__name__)

TOUCHDOWN_CONFIRMED_TEXT = "Touchdown confirmed; stopping the motors."
"""The log line for a confirmed touchdown. The log file check finds the landing by it."""
TOUCHDOWN_NEVER_CONFIRMED_TEXT = "Touchdown never confirmed by the down range"
"""How the log line for a final descent whose time limit is up begins. The log file check finds the landing by it."""

# --- The phases -----------------------------------------------------------


@dataclass(frozen=True, slots=True)
class _InitialClimb:
    """Level through the bad-flow zone at the start of a take-off."""

    take_off_height: float
    """Meters: the take-off's target, climbed to once the initial climb ends."""


@dataclass(frozen=True, slots=True)
class _LandingApproach:
    """A high-level move down, aimed just below the final descent height."""

    ends_at: float
    """When the landing approach's backup time ends it, if the down range hasn't ended it first."""


@dataclass(frozen=True, slots=True)
class _FinalDescent:
    """Down through the bad-flow zone until touchdown. Its time limit comes from the flight state."""

    is_level: bool
    """Down on level setpoints, with a fresh down range distance. False: one high-level move down, without one."""


type _Phase = _InitialClimb | _LandingApproach | _FinalDescent | None
"""The take-off and landing phase. None: no initial climb or landing under way."""


# --- What a decision takes and returns ------------------------------------


@dataclass(frozen=True, slots=True)
class _MotorStop:
    """Stop the motors."""


@dataclass(frozen=True, slots=True)
class _PhaseStep:
    """What take-off and landing does next."""

    phase: _Phase
    """The phase once the command is sent."""
    command: MovementCommand | _MotorStop | None
    """None: nothing to send, since the drone goes on with the high-level move it has."""
    events: tuple[TakeOffAndLandingEvent, ...] = ()


@dataclass(frozen=True, slots=True)
class _Inputs:
    """What every decision takes. TODO: the tick context, once behaviors run the climb and the descent (backlog
    #216)."""

    snapshot: Snapshot
    flight_state: FlightState
    """With the snapshot's down range already added."""
    reading_limits: ReadingLimits
    tuning: TakeOffAndLandingTuning


# --- Deciding: pure functions ---------------------------------------------


def _start_climb(height: float, inputs: _Inputs) -> _PhaseStep:
    """Start climbing level through the bad-flow zone, or move straight to `height` if the drone may already be
    flying."""
    if is_possibly_flying(inputs.flight_state, inputs.snapshot, inputs.reading_limits, inputs.tuning):
        return _PhaseStep(None, _make_move_to_height(height, inputs))
    return _PhaseStep(
        _InitialClimb(take_off_height=height),
        LevelSetpoint(inputs.tuning.initial_climb_speed),
        (TakeOffAndLandingEvent(TakeOffAndLandingEventKind.INITIAL_CLIMB_STARTED),),
    )


def _continue_climb(climb: _InitialClimb, inputs: _Inputs) -> _PhaseStep:
    """Climb on until the final descent height. There, go on to the take-off height with flow, or land without it."""
    snapshot = inputs.snapshot
    tuning = inputs.tuning
    started_at = inputs.flight_state.flight_started_at
    if started_at is None or snapshot.time - started_at >= tuning.initial_climb_time_limit:
        event = TakeOffAndLandingEvent(TakeOffAndLandingEventKind.INITIAL_CLIMB_TIME_LIMIT_UP)
        return _land_from_the_climb(event, inputs)
    down_distance = get_fresh_down_distance(snapshot, inputs.reading_limits)
    if down_distance is None or down_distance.value < tuning.final_descent_height:
        return _PhaseStep(climb, LevelSetpoint(tuning.initial_climb_speed))
    if not has_fresh_flow(snapshot, inputs.reading_limits):
        return _land_from_the_climb(_make_no_flow_event(down_distance.value, inputs), inputs)
    event = TakeOffAndLandingEvent(
        TakeOffAndLandingEventKind.INITIAL_CLIMB_HANDED_OVER,
        down_distance=down_distance.value,
        height=climb.take_off_height,
    )
    return _PhaseStep(None, _make_move_to_height(climb.take_off_height, inputs), (event,))


def _make_no_flow_event(down_distance: float, inputs: _Inputs) -> TakeOffAndLandingEvent:
    """Why the climb ends in a landing: a stale velocity uncertainty may be a telemetry stall, anything else is no
    flow."""
    uncertainty = inputs.snapshot.velocity_uncertainty
    reason = get_unusable_reason(uncertainty, inputs.snapshot.time, inputs.reading_limits.stale_after)
    if isinstance(reason, Stale):
        return TakeOffAndLandingEvent(
            TakeOffAndLandingEventKind.INITIAL_CLIMB_STALE_VELOCITY_UNCERTAINTY, velocity_uncertainty_age=reason.age
        )
    return TakeOffAndLandingEvent(
        TakeOffAndLandingEventKind.INITIAL_CLIMB_NO_FLOW,
        down_distance=down_distance,
        velocity_uncertainty=None if uncertainty is None else uncertainty.value,
    )


def _land_from_the_climb(event: TakeOffAndLandingEvent, inputs: _Inputs) -> _PhaseStep:
    """End the climb in a landing, whose `event` says why. A drone that never left the floor only gets a motor stop."""
    if not is_possibly_flying(inputs.flight_state, inputs.snapshot, inputs.reading_limits, inputs.tuning):
        return _PhaseStep(None, _MotorStop(), (event,))
    descent = _start_final_descent(inputs)
    return replace(descent, events=(event, *descent.events))


def _make_move_to_height(height: float, inputs: _Inputs) -> MovementCommand:
    """A high-level move straight up or down to `height`, at the estimated x and y."""
    tuning = inputs.tuning
    position_estimate = inputs.snapshot.position_estimate
    if position_estimate is None:
        # No estimate yet, which connect() rules out: hold where it is.
        return RelativeHighLevelMove(Vector3.ZERO, tuning.hover_settle_duration)
    here = position_estimate.value
    duration = compute_move_duration(height - here.z, tuning.take_off_height_speed, tuning.min_move_duration)
    return HighLevelMove(Vector3(here.x, here.y, height), duration)


def _start_landing(phase: _Phase, inputs: _Inputs) -> _PhaseStep:
    """Start a landing, or only stop the motors of a drone that isn't flying."""
    if not is_possibly_flying(inputs.flight_state, inputs.snapshot, inputs.reading_limits, inputs.tuning):
        # On the floor, a move down would spin an armed drone's motors up, so just make sure they're stopped.
        event = TakeOffAndLandingEvent(TakeOffAndLandingEventKind.MOTOR_STOP_ENDED_PHASE)
        return _PhaseStep(None, _MotorStop(), () if phase is None else (event,))
    match phase:
        case None:
            return _start_landing_approach(inputs)
        case _InitialClimb():
            return _start_final_descent(inputs)
        case _LandingApproach() | _FinalDescent():
            return _PhaseStep(phase, None)  # already landing: a new landing approach could climb back up


def _start_landing_approach(inputs: _Inputs) -> _PhaseStep:
    """A high-level move aimed below the final descent height, or the final descent at once if already there."""
    if _is_at_final_descent_height(inputs):
        return _start_final_descent(inputs)
    # A go_to, not the firmware's landing, which switches the motors off when it ends, even above the floor.
    tuning = inputs.tuning
    position_estimate = inputs.snapshot.position_estimate
    height: float | None = None
    if position_estimate is None:
        # No estimate yet: straight down from the commander's own position, until the down range reaches the final
        # descent height.
        duration = compute_move_duration(
            tuning.height_if_unknown, tuning.landing_approach_speed, tuning.min_move_duration
        )
        move: MovementCommand = RelativeHighLevelMove(Vector3(0.0, 0.0, -tuning.height_if_unknown), duration)
    else:
        here = position_estimate.value
        height = min(here.z, tuning.final_descent_height - tuning.landing_approach_aim_below)
        duration = compute_move_duration(here.z - height, tuning.landing_approach_speed, tuning.min_move_duration)
        move = HighLevelMove(Vector3(here.x, here.y, height), duration)
    # The drone trails the `go_to`, so the down range, not the `go_to`'s end, should start the final descent.
    return _PhaseStep(
        _LandingApproach(ends_at=inputs.snapshot.time + duration + tuning.landing_approach_backup_time),
        move,
        (
            TakeOffAndLandingEvent(
                TakeOffAndLandingEventKind.LANDING_APPROACH_STARTED, height=height, duration=duration
            ),
        ),
    )


def _continue_landing_approach(approach: _LandingApproach, inputs: _Inputs) -> _PhaseStep:
    # Never a motor stop just because the landing approach's time is up: it may have used a stale height.
    if _is_at_final_descent_height(inputs):
        return _start_final_descent(inputs)
    if inputs.snapshot.time < approach.ends_at:
        return _PhaseStep(approach, None)
    event = TakeOffAndLandingEvent(TakeOffAndLandingEventKind.LANDING_APPROACH_BACKUP_TIME_UP)
    descent = _start_final_descent(inputs)
    return replace(descent, events=(event, *descent.events))


def _is_at_final_descent_height(inputs: _Inputs) -> bool:
    """At the final descent height or lower, by a fresh down range distance."""
    down_distance = get_fresh_down_distance(inputs.snapshot, inputs.reading_limits)
    return down_distance is not None and down_distance.value <= inputs.tuning.final_descent_height


def _start_final_descent(inputs: _Inputs) -> _PhaseStep:
    """Level with a fresh down range distance, else one high-level move down."""
    tuning = inputs.tuning
    down_distance = get_fresh_down_distance(inputs.snapshot, inputs.reading_limits)
    if down_distance is not None:
        event = TakeOffAndLandingEvent(
            TakeOffAndLandingEventKind.FINAL_DESCENT_STARTED_LEVEL, down_distance=down_distance.value
        )
        return _PhaseStep(_FinalDescent(is_level=True), LevelSetpoint(-tuning.final_descent_speed), (event,))
    # Straight down until the time limit, past the floor if need be. Unlike streamed setpoints, it keeps going if
    # ticks stop.
    highest = get_highest_down_distance(inputs.flight_state, inputs.snapshot.time, tuning)
    duration = compute_final_descent_time_limit(highest, tuning)
    event = TakeOffAndLandingEvent(TakeOffAndLandingEventKind.FINAL_DESCENT_STARTED_HIGH_LEVEL, duration=duration)
    descent = HighLevelDescent(distance=tuning.final_descent_speed * duration, duration=duration)
    return _PhaseStep(_FinalDescent(is_level=False), descent, (event,))


def _continue_final_descent(descent: _FinalDescent, inputs: _Inputs) -> _PhaseStep:
    """Stop the motors only once touchdown is confirmed, or at the final descent's time limit."""
    if has_touched_down(inputs.flight_state, inputs.snapshot, inputs.tuning):
        event = TakeOffAndLandingEvent(TakeOffAndLandingEventKind.TOUCHDOWN_CONFIRMED)
        return _PhaseStep(None, _MotorStop(), (event,))
    if is_final_descent_time_limit_up(inputs.flight_state, inputs.snapshot, inputs.tuning):
        event = TakeOffAndLandingEvent(TakeOffAndLandingEventKind.FINAL_DESCENT_TIME_LIMIT_UP)
        return _PhaseStep(None, _MotorStop(), (event,))
    return _PhaseStep(descent, LevelSetpoint(-inputs.tuning.final_descent_speed) if descent.is_level else None)


# --- Doing it -------------------------------------------------------------


class FlightCommands(Protocol):
    """The sends take-off and landing makes. The Crazyflie adapter's `CrazyflieCommands` and the mock's `FakeDrone`
    have them all."""

    def send_level_setpoint(self, vertical_speed: float) -> None: ...

    def send_velocity_setpoint(self, velocity: Vector3, yaw_rate_rad_per_s: float) -> None: ...

    def go_to(self, position: Vector3, duration: float) -> None: ...

    def go_to_relative(self, offset: Vector3, duration: float, *, linear: bool = False) -> None: ...

    def stop_motors(self) -> None: ...

    def emergency_stop(self) -> None: ...


@dataclass(frozen=True, slots=True)
class _State:
    """What take-off and landing keeps from one call to the next, besides the streak of ignored commands."""

    snapshot: Snapshot | None = None
    """The snapshot the latest `update()` handed over."""
    flight_state: FlightState = field(default_factory=FlightState)
    phase: _Phase = None
    events: tuple[TakeOffAndLandingEvent, ...] = ()
    """The take-off and landing events since the last `drain_events()`."""


class TakeOffAndLanding:
    """Take-off and landing, moved on by one tick at each `update`.

    Keeps the flight state too, so every movement command and motor stop goes through here. Every command but the
    emergency stop decides from the snapshot the latest `update` handed over.
    """

    def __init__(
        self, commands: FlightCommands, *, reading_limits: ReadingLimits, tuning: TakeOffAndLandingTuning
    ) -> None:
        self._commands = commands
        self._reading_limits = reading_limits
        self._tuning = tuning
        self._state = _State()
        self._ignored_command_streak = Streak()
        """Commands ignored while crossing the bad-flow zone: the log line comes once per streak."""

    # --- What the adapter reads ---------------------------------------------

    @property
    def flight_state(self) -> FlightState:
        """The flight state as of the latest update or command."""
        return self._state.flight_state

    @property
    def is_airborne(self) -> bool:
        """A take-off was sent (or the flight was taken over) and the motors haven't been stopped since. So it's
        true from the moment a take-off is sent, while the drone is still on the floor."""
        return self._state.flight_state.flight_started_at is not None

    @property
    def has_stopped_motors(self) -> bool:
        """A motor stop was sent, with no take-off or emergency stop since, so closing the link waits for not flying."""
        return self._state.flight_state.motor_stop_sent_at is not None

    @property
    def is_in_initial_climb(self) -> bool:
        """In the initial climb: level through the bad-flow zone, at the start of a take-off. Only tests read it."""
        return is_in_initial_climb(self._state.flight_state)

    @property
    def is_landing(self) -> bool:
        """A landing is under way: the landing approach or the final descent."""
        return isinstance(self._state.phase, _LandingApproach | _FinalDescent)

    @property
    def landing_approach_ends_at(self) -> float | None:
        """When the landing approach's backup time ends it, or None outside a landing approach. Only tests read it."""
        phase = self._state.phase
        return phase.ends_at if isinstance(phase, _LandingApproach) else None

    @property
    def snapshot(self) -> Snapshot | None:
        """The snapshot the latest `update()` handed over, or None before the first."""
        return self._state.snapshot

    def drain_events(self) -> tuple[TakeOffAndLandingEvent, ...]:
        """The take-off and landing events since the last call, oldest first, and empties that list. It sends nothing
        and changes no phase."""
        events = self._state.events
        self._state = replace(self._state, events=())
        return events

    def get_snapshot_for_commands(self) -> Snapshot:
        """The snapshot every command decides from: the one the latest `update()` handed over.

        Raises before the first, so no command is sent before the first tick.
        """
        if self._state.snapshot is None:
            raise RuntimeError(NO_SNAPSHOT_MESSAGE)
        return self._state.snapshot

    def is_possibly_flying(self, snapshot: Snapshot | None) -> bool:
        """Whether the drone could be in the air, judged on `snapshot` and on the flight state now, so a take-off sent
        earlier in the same tick counts. With no snapshot yet, a drone that's airborne is possibly flying."""
        if snapshot is None:
            return self.is_airborne
        return is_possibly_flying(self._state.flight_state, snapshot, self._reading_limits, self._tuning)

    # --- Commands -----------------------------------------------------------

    def take_off(self, height: float) -> None:
        """Take off to `height`, or move straight to it if the drone may already be flying. The adapter checks first
        that it isn't ignored (`log_if_ignored_while_crossing_the_bad_flow_zone`)."""
        inputs = self._make_inputs()
        # A landing approach may still be under way, with the drone in the air or already settled on the floor. The
        # take-off ends it.
        self.cancel_landing()
        step = _start_climb(height, inputs)
        # Before the send: a take-off that may have gone out counts, even if the send raises.
        self._set_flight_state(start_flight(inputs.flight_state, inputs.snapshot, self._reading_limits, self._tuning))
        self._execute_step(step)

    def land(self) -> None:
        """Start a landing, or only stop the motors of a drone that isn't flying."""
        self._execute_step(_start_landing(self._state.phase, self._make_inputs()))

    def update(self, snapshot: Snapshot) -> None:
        """Keep `snapshot` for the commands that follow it, then move a take-off or landing under way on by one tick."""
        flight_state = add_down_range(self._state.flight_state, snapshot, self._reading_limits, self._tuning)
        self._state = replace(self._state, snapshot=snapshot, flight_state=flight_state)
        match self._state.phase:
            case _InitialClimb() as climb:
                self._execute_step(_continue_climb(climb, self._make_inputs()))
            case _LandingApproach() as approach:
                self._execute_step(_continue_landing_approach(approach, self._make_inputs()))
            case _FinalDescent() as descent:
                self._execute_step(_continue_final_descent(descent, self._make_inputs()))
            case None:
                pass

    def send(self, command: MovementCommand) -> None:
        """Send a movement command, and count it in the flight state first: it may have gone out even if the send
        raises."""
        time = self.get_snapshot_for_commands().time
        self._set_flight_state(add_movement(self._state.flight_state, command, time, self._tuning))
        match command:
            case LevelSetpoint(vertical_speed=vertical_speed):
                self._commands.send_level_setpoint(vertical_speed)
            case VelocitySetpoint(velocity=velocity, yaw_rate_rad_per_s=yaw_rate_rad_per_s):
                self._commands.send_velocity_setpoint(velocity, yaw_rate_rad_per_s)
            case HighLevelMove(position=position, duration=duration):
                self._commands.go_to(position, duration)
            case RelativeHighLevelMove(offset=offset, duration=duration):
                self._commands.go_to_relative(offset, duration)
            case HighLevelDescent(distance=distance, duration=duration):
                self._commands.go_to_relative(Vector3(0.0, 0.0, -distance), duration, linear=True)

    def stop_motors(self) -> None:
        """Stop the motors, which ends the flight and any phase under way."""
        event = TakeOffAndLandingEvent(TakeOffAndLandingEventKind.MOTOR_STOP_ENDED_PHASE)
        self._execute_step(_PhaseStep(None, _MotorStop(), () if self._state.phase is None else (event,)))

    def emergency_stop(self) -> None:
        """Cut the motors at once, which ends the flight and any phase under way. It isn't a motor stop: disconnect
        waits for not flying only after one, and the emergency stop locks the drone on purpose. Needs no snapshot."""
        if self._state.phase is not None:
            self._add_event(TakeOffAndLandingEvent(TakeOffAndLandingEventKind.EMERGENCY_STOP_ENDED_PHASE))
        self._commands.emergency_stop()
        flight_state = end_flight_with_emergency_stop()
        self._state = replace(self._state, flight_state=flight_state, phase=None)

    def take_over_flight(self, snapshot: Snapshot) -> None:
        """Count the drone as airborne, as after a take-off, but with no take-off grace: the take-off wasn't ours, so
        its status can be trusted at once."""
        self._set_flight_state(take_over_flight(snapshot.time))

    def cancel_landing(self) -> None:
        """Forget any landing under way; it sends nothing. An initial climb stays."""
        if self.is_landing:
            self._add_event(TakeOffAndLandingEvent(TakeOffAndLandingEventKind.LANDING_CANCELLED))
            self._state = replace(self._state, phase=None)

    def log_if_ignored_while_crossing_the_bad_flow_zone(self, command: str) -> bool:
        """Whether a command is ignored: it is during the initial climb and the final descent.

        Logs an ignored command once per streak, so it updates the streak.
        """
        match self._state.phase:
            case _InitialClimb():
                part = "initial climb"
            case _FinalDescent():
                part = "final descent"
            case _:
                self._ignored_command_streak.end()  # not ignored for the bad-flow zone
                return False
        if self._ignored_command_streak.start():
            logger.info("%s ignored during the %s. Logged once per streak.", command, part)
        return True

    # --- Internals ----------------------------------------------------------

    def _make_inputs(self) -> _Inputs:
        return _Inputs(self.get_snapshot_for_commands(), self._state.flight_state, self._reading_limits, self._tuning)

    def _set_flight_state(self, flight_state: FlightState) -> None:
        self._state = replace(self._state, flight_state=flight_state)

    def _execute_step(self, step: _PhaseStep) -> None:
        """Log a step's events, send its command, then take on its phase.

        The phase changes only once the send has returned. If it raises, the next update or landing decides again, so a
        descent that may not have gone out is sent again instead of being waited for.
        """
        previous_phase = self._state.phase
        for event in step.events:
            self._add_event(event)
        match step.command:
            case None:
                pass
            case _MotorStop():
                # The flight ends only once its motor stop was sent.
                time = self.get_snapshot_for_commands().time
                self._commands.stop_motors()
                self._set_flight_state(end_flight_with_motor_stop(time))
            case command:
                self.send(command)
        self._state = replace(self._state, phase=step.phase)
        if isinstance(step.phase, _InitialClimb | _FinalDescent) and type(step.phase) is not type(previous_phase):
            self._ignored_command_streak.end()  # a new crossing: a new streak

    def _add_event(self, event: TakeOffAndLandingEvent) -> None:
        """Log a take-off and landing event and keep it for the next `drain_events()`."""
        self._log_event(event)
        self._state = replace(self._state, events=(*self._state.events, event))

    def _log_event(self, event: TakeOffAndLandingEvent) -> None:
        tuning = self._tuning
        kinds = TakeOffAndLandingEventKind
        is_final_descent_start = event.kind in (
            kinds.FINAL_DESCENT_STARTED_LEVEL,
            kinds.FINAL_DESCENT_STARTED_HIGH_LEVEL,
        )
        if is_final_descent_start and isinstance(self._state.phase, _InitialClimb):
            logger.info("Landing during the initial climb: no landing approach.")
        match event.kind:
            case kinds.INITIAL_CLIMB_STARTED:
                logger.info("Initial climb at %g m/s.", tuning.initial_climb_speed)
            case kinds.INITIAL_CLIMB_HANDED_OVER:
                logger.info(
                    "Initial climb done at %.3f m by the down range. Climbing to %.2f m.",
                    event.down_distance,
                    event.height,
                )
            case kinds.INITIAL_CLIMB_TIME_LIMIT_UP:
                logger.warning(
                    "The initial climb hasn't ended %g s after the take-off. Landing.", tuning.initial_climb_time_limit
                )
            case kinds.INITIAL_CLIMB_STALE_VELOCITY_UNCERTAINTY:
                logger.warning(
                    "The velocity uncertainty is %.2f s old at the end of the initial climb. Landing.",
                    event.velocity_uncertainty_age,
                )
            case kinds.INITIAL_CLIMB_NO_FLOW:
                uncertainty = event.velocity_uncertainty
                logger.warning(
                    "No flow at the end of the initial climb, %.3f m by the down range "
                    "(velocity uncertainty %s). Landing.",
                    event.down_distance,
                    "missing" if uncertainty is None else f"{uncertainty:.3f} m/s",
                )
            case kinds.LANDING_APPROACH_STARTED:
                if event.height is None:
                    logger.info(
                        "Landing approach with no position estimate: down %.3f m over %.2f s.",
                        tuning.height_if_unknown,
                        event.duration,
                    )
                else:
                    logger.info("Landing approach: down to %.3f m over %.2f s.", event.height, event.duration)
            case kinds.LANDING_APPROACH_BACKUP_TIME_UP:
                logger.warning(
                    "The down range hasn't reached the final descent height %g s after the "
                    "landing approach's go_to ended. Starting the final descent.",
                    tuning.landing_approach_backup_time,
                )
            case kinds.FINAL_DESCENT_STARTED_LEVEL:
                logger.info("Final descent: level, from %.3f m by the down range.", event.down_distance)
            case kinds.FINAL_DESCENT_STARTED_HIGH_LEVEL:
                logger.warning("Final descent without a fresh down range distance: one high-level move down.")
            case kinds.TOUCHDOWN_CONFIRMED:
                logger.info(TOUCHDOWN_CONFIRMED_TEXT)
            case kinds.FINAL_DESCENT_TIME_LIMIT_UP:
                logger.warning(
                    "%s; the final descent's time limit is up, so the drone must be on the floor. Stopping the motors.",
                    TOUCHDOWN_NEVER_CONFIRMED_TEXT,
                )
            case kinds.LANDING_CANCELLED:
                logger.info("Landing cancelled by a new movement command.")
            case kinds.MOTOR_STOP_ENDED_PHASE | kinds.EMERGENCY_STOP_ENDED_PHASE:
                pass  # the command that ended the phase has its own line
