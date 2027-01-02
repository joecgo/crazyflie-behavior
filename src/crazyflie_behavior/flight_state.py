"""The flight state: what our code remembers about the current flight, beside the snapshot (glossary: Flight state).

It holds facts only. The functions here work out the next flight state, and judge one together with a snapshot and the
tuning: whether the drone is possibly flying, is taking off or landing, and why a phase is over. They send nothing and
keep nothing, so everyone who asks gets the same answer. The tick step holds the flight state.
"""

import math
from dataclasses import dataclass, replace
from enum import Enum

from crazyflie_behavior.drone_commands import (
    LevelSetpoint,
    MovementCommand,
    StartTakeOff,
    VelocitySetpoint,
)
from crazyflie_behavior.reading_limits import ReadingLimits, compute_in_flight_velocity_uncertainty_limit
from crazyflie_behavior.snapshot import RangeStatus, Snapshot, Stale, Stamped, get_unusable_reason, is_value_usable
from crazyflie_behavior.take_off_and_landing_tuning import TakeOffAndLandingTuning

# --- The flight phase -----------------------------------------------------


@dataclass(frozen=True, slots=True)
class InitialClimb:
    """Level through the bad-flow zone at the start of a take-off."""


@dataclass(frozen=True, slots=True)
class SteadyClimb:
    """Straight up at a steady speed on velocity setpoints, from the end of the initial climb to just below the take-off
    height."""

    height: float
    """Meters: the take-off height."""
    ends_at: float
    """When its backup time is up, if it hasn't come near the height first. The drone then lands."""


@dataclass(frozen=True, slots=True)
class Cruise:
    """Between the climb and the landing: hovering or moving. It starts with the climb's last high-level move."""


@dataclass(frozen=True, slots=True)
class LandingApproach:
    """Straight down at a steady speed on velocity setpoints, to the final descent height."""

    ends_at: float
    """When its backup time is up, if nothing else has ended it first."""
    brakes_until: float
    """Until then it goes on without flow too, to stop any sideways movement first. The final descent can't stop one:
    it only holds the drone level."""


@dataclass(frozen=True, slots=True)
class FinalDescent:
    """Down through the bad-flow zone until touchdown. Its time limit comes from the latest movement."""

    is_level: bool
    """Down on level setpoints, for when there's a fresh down range distance at the start. It goes on if that's lost.
    False: a blind descent, one high-level move down, for when there's none."""


type FlightPhase = InitialClimb | SteadyClimb | Cruise | LandingApproach | FinalDescent | None
"""Where the current flight is (glossary: Flight phase). None: no flight is started, or a take-off's send raised. So
None never means the drone is safely on the floor: ask `is_possibly_flying`."""


class PhaseEndReason(Enum):
    """Why a flight phase is over (glossary: Phase end reason). A cruise never has one.

    Each value is its text for a message. A recording names each one through its own table."""

    CLIMB_DONE = "climb done"
    """The initial climb reached the final descent height with flow: on to the take-off height."""
    CLIMB_TIME_LIMIT_UP = "climb time limit up"
    """The initial climb took too long to reach the final descent height."""
    CLIMB_WITHOUT_FLOW = "climb without flow"
    """The initial climb reached the final descent height without flow."""
    CLIMB_STALE_VELOCITY_UNCERTAINTY = "climb with a stale velocity uncertainty"
    """The initial climb reached the final descent height, but the velocity uncertainty is too old to tell whether
    there's flow."""
    STEADY_CLIMB_DONE = "steady climb done"
    """Close enough to the take-off height for the climb's last high-level move."""
    STEADY_CLIMB_BACKUP_TIME_UP = "steady climb backup time up"
    APPROACH_DONE = "approach done"
    """The down range reached the final descent height."""
    APPROACH_WITHOUT_DOWN_RANGE_DISTANCE = "approach without a down range distance"
    APPROACH_BACKUP_TIME_UP = "approach backup time up"
    APPROACH_WITHOUT_FLOW = "approach without flow"
    TOUCHDOWN_CONFIRMED = "touchdown confirmed"
    DESCENT_TIME_LIMIT_UP = "descent time limit up"


# --- The flight state -----------------------------------------------------


@dataclass(frozen=True, slots=True)
class SentMovement:
    """The latest movement command, with the phase it belongs to and when it was sent."""

    command: MovementCommand
    phase: FlightPhase
    """The one the command belongs to. The flight state's own `phase` changes only once that send has returned."""
    first_sent_at: float
    """The time of the snapshot it was first sent on. Repeating a setpoint keeps it."""
    last_sent_at: float
    highest_down_distance: float | None
    """Meters: how high the drone could be when the command was first sent, for the final descent's time limit. None if
    the down range couldn't tell."""


@dataclass(frozen=True, slots=True)
class FlightState:
    """What our code remembers about the current flight. Every time in it is a snapshot's time or a value's arrival
    time, except a phase's end times, which are planned from one."""

    flight_started_at: float | None = None
    """When the latest take-off was sent, or the flight was taken over. None with no flight: before the first, and once
    a motor stop was sent."""
    was_taken_over: bool = False
    """The flight was taken over and our code has sent no take-off since, so there's no take-off grace to wait out."""
    motor_stop_sent_at: float | None = None
    """When the latest motor stop was sent. None once a flight starts after it."""
    phase: FlightPhase = None
    """A phase begins once its command's send has returned, but the latest movement is added before the send. So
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
    """The flight state for a take-off that's about to be sent: a new flight. Only the battery's part carries
    over, since a new flight has the same battery."""
    return FlightState(flight_started_at=time, battery_low_since=previous.battery_low_since)


def make_taken_over_flight(time: float) -> FlightState:
    """The flight state for a drone another program left flying."""
    return FlightState(flight_started_at=time, was_taken_over=True, phase=Cruise())


def end_flight_with_motor_stop(previous: FlightState, time: float) -> FlightState:
    """The flight state once a motor stop's send has returned. Not before: a flight that a failed motor stop ended would
    never be landed. Only the battery's part carries over."""
    return FlightState(motor_stop_sent_at=time, battery_low_since=previous.battery_low_since)


def start_phase(previous: FlightState, phase: FlightPhase) -> FlightState:
    """Set the flight phase the drone is in now. Call this only after the phase's command was sent without an error.

    After a failed send, the drone may not have the command. If the phase were set anyway, a landing would wait for a
    move that never started, instead of sending a new command.
    """
    return replace(previous, phase=phase)


def add_snapshot(
    previous: FlightState,
    snapshot: Snapshot,
    reading_limits: ReadingLimits,
    tuning: TakeOffAndLandingTuning,
    low_battery_voltage: float,
) -> FlightState:
    """The flight state with a tick's snapshot added: its down range and its battery reading. `low_battery_voltage`:
    volts, the safety layer's limit."""
    flight_state = add_down_range(previous, snapshot, reading_limits, tuning)
    return add_battery_voltage(flight_state, snapshot, low_battery_voltage)


def add_movement(
    previous: FlightState,
    command: StartTakeOff | MovementCommand,
    phase: FlightPhase,
    time: float,
    tuning: TakeOffAndLandingTuning,
) -> FlightState:
    """Add a take-off or a movement to the flight state, as the latest movement. A take-off also starts a new flight.

    `phase`: the flight phase the command belongs to, such as the final descent.

    Sending the same setpoint again in the same phase continues the same movement. Sending the same high-level move
    again is a new movement, because the drone starts it over.
    """
    if isinstance(command, StartTakeOff):
        previous = start_flight(previous, time)
        command = LevelSetpoint(command.vertical_speed)
    latest = previous.latest_movement
    if latest is not None and is_repeated_setpoint(previous, command, phase):
        return replace(previous, latest_movement=replace(latest, last_sent_at=time))
    # A new movement's first send is now, so a final descent sent again gets its full time limit again.
    movement = SentMovement(command, phase, time, time, get_highest_down_distance(previous, time, tuning))
    low_since = previous.down_range_low_since
    if isinstance(phase, FinalDescent) and low_since is not None:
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
        case InitialClimb() | SteadyClimb():
            return True
        case Cruise() | LandingApproach() | FinalDescent() | None:
            return False


def is_landing(flight_state: FlightState) -> bool:
    """Whether a landing is under way. Pyright reports a phase without a case."""
    match flight_state.phase:
        case LandingApproach() | FinalDescent():
            return True
        case InitialClimb() | SteadyClimb() | Cruise() | None:
            return False


def get_or_make_steady_climb(
    flight_state: FlightState,
    snapshot: Snapshot,
    height: float,
    reading_limits: ReadingLimits,
    tuning: TakeOffAndLandingTuning,
) -> SteadyClimb:
    """The steady climb under way, or the one to `height` meters that would start now.

    The one under way keeps its end time. A new end time on every tick would never come.
    """
    phase = flight_state.phase
    return phase if isinstance(phase, SteadyClimb) else _make_steady_climb(snapshot, height, reading_limits, tuning)


def _make_steady_climb(
    snapshot: Snapshot, height: float, reading_limits: ReadingLimits, tuning: TakeOffAndLandingTuning
) -> SteadyClimb:
    estimated_height = get_estimated_height(snapshot, reading_limits)
    if estimated_height is None:
        raise RuntimeError("A steady climb needs a position estimate: the safety pre-check should rule this out")
    distance = height - tuning.climb_braking_distance - estimated_height
    duration = _compute_duration(distance, tuning.steady_climb_speed)
    return SteadyClimb(height, snapshot.time + duration + tuning.steady_climb_backup_time)


def get_or_make_landing_approach(
    flight_state: FlightState, snapshot: Snapshot, tuning: TakeOffAndLandingTuning
) -> LandingApproach:
    """The landing approach under way, or the one that would start now.

    The one under way keeps its end times. New ones on every tick would never come.
    """
    phase = flight_state.phase
    return phase if isinstance(phase, LandingApproach) else _make_landing_approach(flight_state, snapshot, tuning)


def _make_landing_approach(
    flight_state: FlightState, snapshot: Snapshot, tuning: TakeOffAndLandingTuning
) -> LandingApproach:
    """Plans how long the way down takes from the highest the drone can be, or from `height_if_unknown` if that isn't
    known. Then adds the backup time, in case the drone comes down more slowly than planned.

    It always brakes first, whether or not the drone is moving sideways.
    """
    highest = get_highest_down_distance(flight_state, snapshot.time, tuning)
    height = tuning.height_if_unknown if highest is None else highest
    duration = _compute_duration(height - tuning.final_descent_height, tuning.landing_approach_speed)
    ends_at = snapshot.time + duration + tuning.landing_approach_backup_time
    return LandingApproach(ends_at, brakes_until=snapshot.time + tuning.landing_brake_time)


def _compute_duration(distance: float, speed: float) -> float:
    """Seconds to go `distance` meters at `speed`."""
    if speed <= 0.0:
        raise ValueError(f"Speed must be positive: {speed}")
    return distance / speed


def get_phase_end_reason(
    flight_state: FlightState, snapshot: Snapshot, reading_limits: ReadingLimits, tuning: TakeOffAndLandingTuning
) -> PhaseEndReason | None:
    """Why the flight phase under way is over, or None while it goes on (glossary: Phase end reason).

    `flight_state` already has `snapshot` added. Each phase's function returns the first reason that holds, so the
    order of its checks is part of the decision. A phase whose end time is NaN is over, since that time never comes.
    """
    phase = flight_state.phase
    match phase:
        case InitialClimb():
            return _get_initial_climb_end_reason(flight_state, snapshot, reading_limits, tuning)
        case SteadyClimb():
            return get_steady_climb_end_reason(phase, snapshot, reading_limits, tuning)
        case LandingApproach():
            return get_landing_approach_end_reason(phase, snapshot, reading_limits, tuning)
        case FinalDescent():
            return _get_final_descent_end_reason(flight_state, snapshot, tuning)
        case Cruise() | None:
            return None


def _get_initial_climb_end_reason(
    flight_state: FlightState, snapshot: Snapshot, reading_limits: ReadingLimits, tuning: TakeOffAndLandingTuning
) -> PhaseEndReason | None:
    if _is_climb_time_limit_up(flight_state, snapshot, tuning):
        return PhaseEndReason.CLIMB_TIME_LIMIT_UP
    if not _has_climbed_to_final_descent_height(snapshot, reading_limits, tuning):
        return None
    if has_fresh_flow(snapshot, reading_limits):
        return PhaseEndReason.CLIMB_DONE
    if _is_velocity_uncertainty_stale(snapshot, reading_limits):
        return PhaseEndReason.CLIMB_STALE_VELOCITY_UNCERTAINTY
    return PhaseEndReason.CLIMB_WITHOUT_FLOW


def get_steady_climb_end_reason(
    climb: SteadyClimb, snapshot: Snapshot, reading_limits: ReadingLimits, tuning: TakeOffAndLandingTuning
) -> PhaseEndReason | None:
    """Why `climb` is over, or None while it goes on. One that would only start now can be over already.

    Without a position estimate, only its time ends it. That's enough: the safety pre-check lands the drone on that
    same tick.
    """
    height = get_estimated_height(snapshot, reading_limits)
    if height is not None and climb.height - height <= tuning.climb_braking_distance:
        return PhaseEndReason.STEADY_CLIMB_DONE
    # Not `>=`: an end time that's NaN would then never come.
    if not snapshot.time < climb.ends_at:
        return PhaseEndReason.STEADY_CLIMB_BACKUP_TIME_UP
    return None


def get_landing_approach_end_reason(
    approach: LandingApproach, snapshot: Snapshot, reading_limits: ReadingLimits, tuning: TakeOffAndLandingTuning
) -> PhaseEndReason | None:
    """Why `approach` is over, or None while it goes on. One that would only start now can be over already."""
    distance = get_fresh_down_distance(snapshot, reading_limits)
    if distance is None:
        return PhaseEndReason.APPROACH_WITHOUT_DOWN_RANGE_DISTANCE
    if distance.value <= tuning.final_descent_height:
        return PhaseEndReason.APPROACH_DONE
    # Not `>=`: an end time that's NaN would then never come.
    if not snapshot.time < approach.ends_at:
        return PhaseEndReason.APPROACH_BACKUP_TIME_UP
    is_braking = snapshot.time < approach.brakes_until
    if not is_braking and not has_fresh_flow(snapshot, reading_limits, distance.value):
        return PhaseEndReason.APPROACH_WITHOUT_FLOW
    return None


def _get_final_descent_end_reason(
    flight_state: FlightState, snapshot: Snapshot, tuning: TakeOffAndLandingTuning
) -> PhaseEndReason | None:
    if has_touched_down(flight_state, snapshot, tuning):
        return PhaseEndReason.TOUCHDOWN_CONFIRMED
    if is_final_descent_time_limit_up(flight_state, snapshot, tuning):
        return PhaseEndReason.DESCENT_TIME_LIMIT_UP
    return None


def is_flight_request_needed(phase: FlightPhase, phase_end_reason: PhaseEndReason | None) -> bool:
    """Whether the drone needs a flight request on this tick. A setpoint stream is fed on every tick, and a descent
    that's over needs the motor stop. A blind descent and a cruise go on by themselves."""
    match phase:
        case InitialClimb() | SteadyClimb() | LandingApproach():
            return True
        case FinalDescent():
            return phase.is_level or phase_end_reason is not None
        case Cruise() | None:
            return False


def is_streaming_setpoints(flight_state: FlightState) -> bool:
    """Whether the latest movement is a setpoint, which the firmware drops unless it's fed. It can be one in a blind
    descent too: a behavior asked for a level one, and that send raised after it went out."""
    movement = flight_state.latest_movement
    return movement is not None and isinstance(movement.command, LevelSetpoint | VelocitySetpoint)


def is_repeated_setpoint(
    flight_state: FlightState, command: StartTakeOff | MovementCommand, phase: FlightPhase
) -> bool:
    """Whether `command` is the setpoint the drone already follows in `phase`, sent again to keep the stream going. The
    same setpoint for a new phase is a new movement, so a final descent's time limit starts with the descent."""
    latest = flight_state.latest_movement
    return (
        isinstance(command, LevelSetpoint | VelocitySetpoint)
        and latest is not None
        and latest.command == command
        and latest.phase == phase
    )


def has_fresh_flow(snapshot: Snapshot, reading_limits: ReadingLimits, height: float | None = None) -> bool:
    """A velocity uncertainty fresh at the snapshot's time, from 0 to under its limit at `height` meters, or under the
    lowest limit without a height (ADR-0060, ADR-0064). Missing, stale, negative or not finite is no flow."""
    uncertainty = snapshot.velocity_uncertainty
    limit = compute_in_flight_velocity_uncertainty_limit(height, reading_limits)
    return is_value_usable(uncertainty, snapshot.time, reading_limits.stale_after) and 0.0 <= uncertainty.value < limit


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


def get_estimated_height(snapshot: Snapshot, reading_limits: ReadingLimits) -> float | None:
    """Meters: the position estimate's height, or None if the estimate isn't usable."""
    position = snapshot.position_estimate
    return position.value.z if is_value_usable(position, snapshot.time, reading_limits.stale_after) else None


def get_fresh_down_distance(snapshot: Snapshot, reading_limits: ReadingLimits) -> Stamped[float] | None:
    """The down range's distance, if it's a finite distance reading fresh at the snapshot's time.

    A climb and a landing go by this one, so to them a distance that isn't finite is a missing one.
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
    """Whether the initial climb has gone on too long. With no start time it has, or it would have no limit."""
    started_at = flight_state.flight_started_at
    return started_at is None or snapshot.time - started_at >= tuning.initial_climb_time_limit


def _has_climbed_to_final_descent_height(
    snapshot: Snapshot, reading_limits: ReadingLimits, tuning: TakeOffAndLandingTuning
) -> bool:
    distance = get_fresh_down_distance(snapshot, reading_limits)
    return distance is not None and distance.value >= tuning.final_descent_height


def _is_velocity_uncertainty_stale(snapshot: Snapshot, reading_limits: ReadingLimits) -> bool:
    """Whether it's only too old, so the telemetry may just have stopped for a moment. A missing or a high one means no
    flow."""
    reason = get_unusable_reason(snapshot.velocity_uncertainty, snapshot.time, reading_limits.stale_after)
    return isinstance(reason, Stale)


def _get_final_descent(flight_state: FlightState) -> SentMovement | None:
    """The latest movement if it belongs to a final descent, or None."""
    movement = flight_state.latest_movement
    return movement if movement is not None and isinstance(movement.phase, FinalDescent) else None
