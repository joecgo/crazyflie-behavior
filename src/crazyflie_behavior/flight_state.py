"""The flight state: what our code remembers about the current flight, beside the snapshot (glossary: Flight state).

It holds facts only. The functions here work out the next flight state, and judge one together with a snapshot and the
tuning: whether the drone is possibly flying, is taking off or landing, and why a phase is over. They send nothing and
keep nothing, so everyone who asks gets the same answer. The tick step holds the flight state.
"""

import math
from dataclasses import dataclass, replace
from enum import Enum

from crazyflie_behavior.drone_commands import (
    Arm,
    Chirp,
    DroneCommand,
    HighLevelDescent,
    HighLevelMove,
    LevelSetpoint,
    MovementCommand,
    RelativeHighLevelMove,
    ResetEstimate,
    Silence,
    StartTakeOff,
    StopMotors,
    Tone,
    VelocitySetpoint,
)
from crazyflie_behavior.reading_limits import ReadingLimits
from crazyflie_behavior.snapshot import RangeStatus, Snapshot, Stale, Stamped, get_unusable_reason, is_value_usable
from crazyflie_behavior.take_off_and_landing_tuning import TakeOffAndLandingTuning


@dataclass(frozen=True, slots=True)
class SentMovement:
    """The latest movement command, with when it was sent."""

    command: MovementCommand
    first_sent_at: float
    """The time of the snapshot it was first sent on. Repeating a setpoint keeps it."""
    last_sent_at: float
    highest_down_distance: float | None
    """Meters: how high the drone could be when the command was first sent, for the final descent's time limit. None if
    the down range couldn't tell."""


# --- The flight phase -----------------------------------------------------


@dataclass(frozen=True, slots=True)
class InitialClimb:
    """Level through the bad-flow zone at the start of a take-off."""


@dataclass(frozen=True, slots=True)
class HighLevelClimb:
    """One high-level move to the take-off height, after the initial climb."""

    ends_at: float
    """When the move's time is up, which starts the cruise. The drone trails the move, so it may still be a little
    short of the height."""


@dataclass(frozen=True, slots=True)
class Cruise:
    """Between the climb and the landing: hovering or moving."""


@dataclass(frozen=True, slots=True)
class LandingHover:
    """A hover at the start of a landing asked for in the middle of a move, so the drone doesn't slide sideways into
    the final descent."""

    ends_at: float


@dataclass(frozen=True, slots=True)
class LandingApproach:
    """A high-level move down, aimed just below the final descent height."""

    ends_at: float
    """When the landing approach's backup time ends it, if the down range hasn't ended it first."""


@dataclass(frozen=True, slots=True)
class FinalDescent:
    """Down through the bad-flow zone until touchdown. Its time limit comes from the latest movement."""

    is_level: bool
    """Down on level setpoints, with a fresh down range distance. False: one high-level move down, without one."""


type FlightPhase = InitialClimb | HighLevelClimb | Cruise | LandingHover | LandingApproach | FinalDescent | None
"""Where the current flight is (glossary: Flight phase). None: no flight is started, or a take-off's send raised. So
None never means the drone is safely on the floor: ask `is_possibly_flying`."""


class PhaseEndReason(Enum):
    """Why a flight phase is over (glossary: Phase end reason). A high-level climb and a cruise never have one.

    Each value is its text for a message. A recording names each one through its own table."""

    CLIMB_DONE = "climb done"
    """At the final descent height with flow: on to the take-off height."""
    CLIMB_TIME_LIMIT_UP = "climb time limit up"
    CLIMB_WITHOUT_FLOW = "climb without flow"
    CLIMB_STALE_VELOCITY_UNCERTAINTY = "climb with a stale velocity uncertainty"
    """At the final descent height, but the velocity uncertainty is too old to tell whether there's flow."""
    LANDING_HOVER_DONE = "landing hover done"
    APPROACH_DONE = "approach done"
    """The down range reached the final descent height."""
    APPROACH_BACKUP_TIME_UP = "approach backup time up"
    TOUCHDOWN_CONFIRMED = "touchdown confirmed"
    DESCENT_TIME_LIMIT_UP = "descent time limit up"


# --- The flight state -----------------------------------------------------


@dataclass(frozen=True, slots=True)
class FlightState:
    """What our code remembers about the current flight. Every time in it is a snapshot's time or a value's arrival
    time."""

    flight_started_at: float | None = None
    """When the latest take-off was sent, or the flight was taken over. None with no flight: before the first, and once
    a motor stop was sent."""
    was_taken_over: bool = False
    """The flight was taken over and our code has sent no take-off since, so there's no take-off grace to wait out."""
    motor_stop_sent_at: float | None = None
    """When the latest motor stop was sent. None once a flight starts after it."""
    phase: FlightPhase = None
    """A phase begins once its command's send has returned, but the latest movement counts from before the send. So
    after a send that raised, the two disagree on purpose: the next landing step then sends a descent again instead of
    waiting for it."""
    latest_movement: SentMovement | None = None
    """None until the first movement command after a flight starts or ends."""
    down_range_low_since: float | None = None
    """Since when every tick has had a low reading: a fresh down range distance at or below the reading limits'
    `touchdown_down_range`. None unless the latest tick had one. A final descent starts it over from the reading it was
    decided on, so readings from before it never confirm touchdown."""
    down_window_started_at: float | None = None
    """When the first distance of the current down window arrived (see `add_down_range`)."""
    current_highest_down_distance: float | None = None
    """Meters: the highest fresh down range distance of the current down window."""
    previous_highest_down_distance: float | None = None
    """Meters: the highest of the down window before it. None in a flight's first."""
    last_down_distance_at: float | None = None
    """When the latest fresh down range distance of this flight arrived."""
    battery_low_since: float | None = -math.inf
    """When the first low battery reading in a row arrived, or None after a good one. The battery is low when the latest
    reading is low and arrived after this. Minus infinity before any reading, so a first low one decides alone
    (ADR-0069)."""


def start_flight(previous: FlightState, time: float) -> FlightState:
    """The flight state once a take-off is sent: a new flight. Only the battery's part carries over, since a new flight
    has the same battery."""
    return FlightState(flight_started_at=time, battery_low_since=previous.battery_low_since)


def take_over_flight(time: float) -> FlightState:
    """The flight state for a drone another program left flying."""
    return FlightState(flight_started_at=time, was_taken_over=True, phase=Cruise())


def end_flight_with_motor_stop(previous: FlightState, time: float) -> FlightState:
    """The flight state once a motor stop was sent. Only the battery's part carries over."""
    return FlightState(motor_stop_sent_at=time, battery_low_since=previous.battery_low_since)


def count_before_send(
    previous: FlightState, command: DroneCommand, time: float, tuning: TakeOffAndLandingTuning
) -> FlightState:
    """The flight state right before a command is sent. A take-off and a movement count from here, since each may go out
    even if its send raises: a take-off that's forgotten would drop the drone when the link closes."""
    match command:
        case StartTakeOff():
            return add_movement(start_flight(previous, time), LevelSetpoint(command.vertical_speed), time, tuning)
        case LevelSetpoint() | VelocitySetpoint() | HighLevelMove() | RelativeHighLevelMove() | HighLevelDescent():
            return add_movement(previous, command, time, tuning)
        case Arm() | StopMotors() | ResetEstimate() | Chirp() | Tone() | Silence():
            return previous


def count_after_send(previous: FlightState, command: DroneCommand, phase: FlightPhase, time: float) -> FlightState:
    """The flight state once a command's send has returned: a motor stop ends the flight, and a movement starts `phase`.
    Don't merge it with `count_before_send`: a phase that a failed send started would only be waited for, and a flight
    that a failed motor stop ended would never be landed.

    A chirp or another command that moves nothing changes nothing, whatever `phase` it was approved in."""
    match command:
        case StopMotors():
            return end_flight_with_motor_stop(previous, time)
        case (
            StartTakeOff()
            | LevelSetpoint()
            | VelocitySetpoint()
            | HighLevelMove()
            | RelativeHighLevelMove()
            | HighLevelDescent()
        ):
            return replace(previous, phase=phase)
        case Arm() | ResetEstimate() | Chirp() | Tone() | Silence():
            return previous


def add_snapshot(
    previous: FlightState,
    snapshot: Snapshot,
    reading_limits: ReadingLimits,
    tuning: TakeOffAndLandingTuning,
    low_battery_voltage: float,
) -> FlightState:
    """The flight state with a tick's snapshot added: its down range, its battery reading, and the cruise once a
    high-level climb's time is up. `low_battery_voltage`: volts, the safety layer's limit."""
    flight_state = add_down_range(previous, snapshot, reading_limits, tuning)
    flight_state = add_battery_voltage(flight_state, snapshot, low_battery_voltage)
    phase = flight_state.phase
    if isinstance(phase, HighLevelClimb) and snapshot.time >= phase.ends_at:
        return replace(flight_state, phase=Cruise())
    return flight_state


def add_movement(
    previous: FlightState, command: MovementCommand, time: float, tuning: TakeOffAndLandingTuning
) -> FlightState:
    """The flight state once a movement command is sent.

    A repeated setpoint is still the same movement. A high-level move sent again is a new one: the drone starts it over,
    so a final descent's time limit has to start over too.
    """
    latest = previous.latest_movement
    if latest is not None and is_repeated_setpoint(previous, command):
        return replace(previous, latest_movement=replace(latest, last_sent_at=time))
    movement = SentMovement(command, time, time, get_highest_down_distance(previous, time, tuning))
    low_since = previous.down_range_low_since
    if _is_final_descent(command) and low_since is not None:
        low_since = previous.last_down_distance_at
    return replace(previous, latest_movement=movement, down_range_low_since=low_since)


def add_down_range(
    previous: FlightState, snapshot: Snapshot, reading_limits: ReadingLimits, tuning: TakeOffAndLandingTuning
) -> FlightState:
    """The flight state with the snapshot's down range added."""
    distance = get_fresh_down_distance(snapshot, reading_limits)
    if distance is None:
        return replace(previous, down_range_low_since=None)
    low_since = None
    if distance.value <= reading_limits.touchdown_down_range:
        is_run_new = previous.down_range_low_since is None
        low_since = distance.arrival_time if is_run_new else previous.down_range_low_since
    # The final descent's time limit needs the highest distance of the last `recent_down_range_window` (1 s). Instead of
    # a list of readings, we keep two numbers: the highest of the current down window, which lasts 1 s, and of the one
    # before it. The larger of the two always covers at least the last 1 s, and at most about 2 s while readings keep
    # arriving. So one false low reading among correct ones can't make the time limit too short, even as the first of a
    # new down window, and one false high reading is soon forgotten. The limit can still be too short if every recent
    # reading is falsely low: the first one after a climb with no distances, or all of them in the first second after a
    # take-over (see `get_highest_down_distance`).
    started_at = previous.down_window_started_at
    highest = previous.current_highest_down_distance
    previous_highest = previous.previous_highest_down_distance
    if started_at is None or highest is None:
        started_at, highest = distance.arrival_time, distance.value
    elif distance.arrival_time - started_at >= tuning.recent_down_range_window:
        started_at, highest, previous_highest = distance.arrival_time, distance.value, highest
    else:
        highest = max(highest, distance.value)
    return replace(
        previous,
        down_range_low_since=low_since,
        down_window_started_at=started_at,
        current_highest_down_distance=highest,
        previous_highest_down_distance=previous_highest,
        last_down_distance_at=distance.arrival_time,
    )


def add_battery_voltage(previous: FlightState, snapshot: Snapshot, low_battery_voltage: float) -> FlightState:
    """The flight state with the snapshot's battery reading added. A reading that isn't finite counts as low. The same
    reading in a later snapshot changes nothing."""
    battery = snapshot.battery_voltage
    if battery is None:
        return previous
    if math.isfinite(battery.value) and battery.value >= low_battery_voltage:
        return replace(previous, battery_low_since=None)
    if previous.battery_low_since is None:
        return replace(previous, battery_low_since=battery.arrival_time)
    return previous


# --- Judging it -----------------------------------------------------------


def is_possibly_flying(
    flight_state: FlightState, snapshot: Snapshot, reading_limits: ReadingLimits, tuning: TakeOffAndLandingTuning
) -> bool:
    """Whether the drone could be in the air, so stopping it needs a landing (glossary: Possibly flying).

    - With no flight started, it isn't. The drone status can't be trusted here: it goes on saying flying for a while
      after the motors stop.
    - In a flight, it may be if the status is missing, stale or says flying. When unsure, say flying: landing a drone
      that's already down only runs its motors a little longer, while stopping one in the air drops it.
    - It also may be until the take-off grace is over, since the status shows a take-off only after a delay.
    """
    if flight_state.flight_started_at is None:
        return False
    status = snapshot.drone_status
    if not is_value_usable(status, snapshot.time, reading_limits.stale_after) or status.value.is_flying:
        return True
    if flight_state.was_taken_over:
        return False
    return snapshot.time - flight_state.flight_started_at < tuning.take_off_status_grace


def is_in_initial_climb(flight_state: FlightState) -> bool:
    """Whether the drone climbs level through the bad-flow zone, at the start of a take-off."""
    return isinstance(flight_state.phase, InitialClimb)


def is_taking_off(flight_state: FlightState) -> bool:
    """Whether a take-off is under way. Pyright reports a phase without a case."""
    match flight_state.phase:
        case InitialClimb() | HighLevelClimb():
            return True
        case Cruise() | LandingHover() | LandingApproach() | FinalDescent() | None:
            return False


def is_landing(flight_state: FlightState) -> bool:
    """Whether a landing is under way, its hover included. Pyright reports a phase without a case."""
    match flight_state.phase:
        case LandingHover() | LandingApproach() | FinalDescent():
            return True
        case InitialClimb() | HighLevelClimb() | Cruise() | None:
            return False


def get_phase_end_reason(
    flight_state: FlightState, snapshot: Snapshot, reading_limits: ReadingLimits, tuning: TakeOffAndLandingTuning
) -> PhaseEndReason | None:
    """Why the flight phase under way is over, or None while it goes on (glossary: Phase end reason).

    `flight_state` already has `snapshot` added. The first case that matches wins, so moving one can change what the
    drone does: the order is part of the decision.
    """
    phase = flight_state.phase
    match phase:
        case InitialClimb() if _is_climb_time_limit_up(flight_state, snapshot, tuning):
            return PhaseEndReason.CLIMB_TIME_LIMIT_UP
        case InitialClimb() if not _has_climbed_to_final_descent_height(snapshot, reading_limits, tuning):
            return None
        case InitialClimb() if has_fresh_flow(snapshot, reading_limits):
            return PhaseEndReason.CLIMB_DONE
        case InitialClimb() if _is_velocity_uncertainty_stale(snapshot, reading_limits):
            return PhaseEndReason.CLIMB_STALE_VELOCITY_UNCERTAINTY
        case InitialClimb():
            return PhaseEndReason.CLIMB_WITHOUT_FLOW
        case LandingHover() if snapshot.time >= phase.ends_at:
            return PhaseEndReason.LANDING_HOVER_DONE
        case LandingApproach() if is_at_final_descent_height(snapshot, reading_limits, tuning):
            return PhaseEndReason.APPROACH_DONE
        case LandingApproach() if snapshot.time >= phase.ends_at:
            return PhaseEndReason.APPROACH_BACKUP_TIME_UP
        case FinalDescent() if has_touched_down(flight_state, snapshot, tuning):
            return PhaseEndReason.TOUCHDOWN_CONFIRMED
        case FinalDescent() if is_final_descent_time_limit_up(flight_state, snapshot, tuning):
            return PhaseEndReason.DESCENT_TIME_LIMIT_UP
        case LandingHover() | LandingApproach() | FinalDescent() | HighLevelClimb() | Cruise() | None:
            return None


def is_command_needed(phase: FlightPhase, phase_end_reason: PhaseEndReason | None) -> bool:
    """Whether the drone needs a movement command on this tick. A level setpoint stream is fed on every tick, and a
    phase that's over needs what comes next. A high-level climb and a cruise go on by themselves."""
    match phase:
        case InitialClimb():
            return True
        case FinalDescent():
            return phase.is_level or phase_end_reason is not None
        case LandingHover() | LandingApproach():
            return phase_end_reason is not None
        case HighLevelClimb() | Cruise() | None:
            return False


def is_streaming(flight_state: FlightState) -> bool:
    """Whether the latest movement is a setpoint, which the firmware drops unless it's fed. In a phase that only waits,
    that's a setpoint whose send raised after it went out."""
    movement = flight_state.latest_movement
    return movement is not None and isinstance(movement.command, LevelSetpoint | VelocitySetpoint)


def is_repeated_setpoint(flight_state: FlightState, command: DroneCommand) -> bool:
    """Whether `command` is the setpoint the drone already follows, sent again to keep the stream going."""
    latest = flight_state.latest_movement
    return isinstance(command, LevelSetpoint | VelocitySetpoint) and latest is not None and latest.command == command


def is_move_under_way(flight_state: FlightState, time: float) -> bool:
    """Whether a behavior's move is still on its way. Only in the cruise: a climb and a landing approach are the same
    kind of move."""
    movement = flight_state.latest_movement
    return (
        isinstance(flight_state.phase, Cruise)
        and movement is not None
        and isinstance(movement.command, HighLevelMove)
        and time < movement.first_sent_at + movement.command.duration
    )


def is_at_final_descent_height(
    snapshot: Snapshot, reading_limits: ReadingLimits, tuning: TakeOffAndLandingTuning
) -> bool:
    """At the final descent height or lower, by a fresh down range distance."""
    distance = get_fresh_down_distance(snapshot, reading_limits)
    return distance is not None and distance.value <= tuning.final_descent_height


def has_fresh_flow(snapshot: Snapshot, reading_limits: ReadingLimits) -> bool:
    """A velocity uncertainty fresh at the snapshot's time, from 0 to under `flow_velocity_uncertainty` (ADR-0060,
    ADR-0077). Missing, stale, negative or not finite is no flow."""
    uncertainty = snapshot.velocity_uncertainty
    return (
        is_value_usable(uncertainty, snapshot.time, reading_limits.stale_after)
        and 0.0 <= uncertainty.value < reading_limits.flow_velocity_uncertainty
    )


def has_touched_down(flight_state: FlightState, snapshot: Snapshot, tuning: TakeOffAndLandingTuning) -> bool:
    """Whether the down range confirms touchdown: in a final descent, low for the whole touchdown hold.

    `flight_state` already has `snapshot`'s down range (`add_down_range`).
    """
    low_since = flight_state.down_range_low_since
    if low_since is None or _get_final_descent(flight_state) is None:
        return False
    return snapshot.time - low_since >= tuning.touchdown_hold


def is_final_descent_time_limit_up(
    flight_state: FlightState, snapshot: Snapshot, tuning: TakeOffAndLandingTuning
) -> bool:
    """Whether the final descent has gone on so long that the drone must be on the floor."""
    descent = _get_final_descent(flight_state)
    if descent is None:
        return False
    time_limit = compute_final_descent_time_limit(descent.highest_down_distance, tuning)
    return snapshot.time >= descent.first_sent_at + time_limit


def compute_final_descent_time_limit(highest_down_distance: float | None, tuning: TakeOffAndLandingTuning) -> float:
    """Seconds from the start of the final descent until the drone must be on the floor, even from
    `highest_down_distance` meters up. An unknown height counts as `height_if_unknown`."""
    height = tuning.height_if_unknown if highest_down_distance is None else highest_down_distance
    return height / tuning.final_descent_speed + tuning.final_descent_time_margin


def get_highest_down_distance(flight_state: FlightState, time: float, tuning: TakeOffAndLandingTuning) -> float | None:
    """Meters: the highest the drone can be, by the down range: the higher of the last two down windows' highest
    (see `add_down_range`). None if the latest distance is over `recent_down_range_window` old, since the drone may
    have climbed after it.

    In the first down window after a take-over, it's at least `height_if_unknown`. The drone can be at any height, and
    one falsely low distance may be all there is: a rescue landing asks to land on its first tick.
    """
    last_at = flight_state.last_down_distance_at
    if last_at is None or not time - last_at <= tuning.recent_down_range_window:
        return None
    highest = flight_state.current_highest_down_distance
    previous_highest = flight_state.previous_highest_down_distance
    if highest is None:
        return None
    if previous_highest is None:
        return max(highest, tuning.height_if_unknown) if flight_state.was_taken_over else highest
    return max(highest, previous_highest)


def get_fresh_down_distance(snapshot: Snapshot, reading_limits: ReadingLimits) -> Stamped[float] | None:
    """The down range's distance, if it's a finite distance reading fresh at the snapshot's time.

    Take-off and landing reads the down range only here, so a distance that isn't finite counts as missing everywhere.
    """
    down = snapshot.range_readings.down
    if (
        not is_value_usable(down, snapshot.time, reading_limits.stale_after)
        or down.value.status is not RangeStatus.DISTANCE
        or down.value.distance is None
    ):
        return None
    return Stamped(down.value.distance, down.arrival_time, down.drone_time)


def _is_climb_time_limit_up(flight_state: FlightState, snapshot: Snapshot, tuning: TakeOffAndLandingTuning) -> bool:
    """Whether the initial climb has gone on too long. With no start time it has: then nothing else would end it."""
    started_at = flight_state.flight_started_at
    return started_at is None or snapshot.time - started_at >= tuning.initial_climb_time_limit


def _has_climbed_to_final_descent_height(
    snapshot: Snapshot, reading_limits: ReadingLimits, tuning: TakeOffAndLandingTuning
) -> bool:
    distance = get_fresh_down_distance(snapshot, reading_limits)
    return distance is not None and distance.value >= tuning.final_descent_height


def _is_velocity_uncertainty_stale(snapshot: Snapshot, reading_limits: ReadingLimits) -> bool:
    """Whether it's only too old: that may be a telemetry stall, where anything else is no flow."""
    reason = get_unusable_reason(snapshot.velocity_uncertainty, snapshot.time, reading_limits.stale_after)
    return isinstance(reason, Stale)


def _get_final_descent(flight_state: FlightState) -> SentMovement | None:
    """The latest movement if it's a final descent, or None."""
    movement = flight_state.latest_movement
    return movement if movement is not None and _is_final_descent(movement.command) else None


def _is_final_descent(command: MovementCommand) -> bool:
    match command:
        case LevelSetpoint():
            return command.vertical_speed < 0.0
        case HighLevelDescent():
            return True
        case VelocitySetpoint() | HighLevelMove() | RelativeHighLevelMove():
            return False
