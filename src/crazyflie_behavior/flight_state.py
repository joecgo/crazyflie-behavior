"""The flight state: what our code remembers about the current flight, beside the snapshot (glossary: Flight state).

It holds facts only. The functions here work out the next flight state, and judge one together with a snapshot and the
tuning: whether the drone is possibly flying, is taking off or landing, or has touched down. They send nothing and keep
nothing, so everyone who asks gets the same answer.
"""

from dataclasses import dataclass, replace

from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.reading_limits import ReadingLimits
from crazyflie_behavior.snapshot import RangeStatus, Snapshot, Stamped, is_value_usable
from crazyflie_behavior.take_off_and_landing_tuning import TakeOffAndLandingTuning

# --- Movement commands, as they were sent ---------------------------------


@dataclass(frozen=True, slots=True)
class LevelSetpoint:
    """A level setpoint. The initial climb streams them up, and the level final descent down."""

    vertical_speed: float
    """Meters per second, up."""


@dataclass(frozen=True, slots=True)
class VelocitySetpoint:
    """A velocity setpoint, streamed in steering mode."""

    velocity: Vector3
    """World frame, meters per second."""
    yaw_rate_rad_per_s: float


@dataclass(frozen=True, slots=True)
class HighLevelMove:
    """A high-level move to a position."""

    position: Vector3
    """World frame, meters."""
    duration: float
    """Seconds."""


@dataclass(frozen=True, slots=True)
class RelativeHighLevelMove:
    """A high-level move by an offset from the high-level commander's own setpoint, or from the drone's position
    estimate after a setpoint stream: a hover, or a landing approach with no position estimate."""

    offset: Vector3
    """World frame, meters."""
    duration: float
    """Seconds."""


@dataclass(frozen=True, slots=True)
class HighLevelDescent:
    """The final descent without a fresh down range distance: one high-level move straight down, at a constant speed."""

    distance: float
    """Meters down."""
    duration: float
    """Seconds."""


type MovementCommand = LevelSetpoint | VelocitySetpoint | HighLevelMove | RelativeHighLevelMove | HighLevelDescent
"""A command that moves the drone, as it was sent."""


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


# --- The take-off and landing phase ---------------------------------------


@dataclass(frozen=True, slots=True)
class InitialClimb:
    """Level through the bad-flow zone at the start of a take-off."""

    take_off_height: float
    """Meters: the take-off's target, climbed to once the initial climb ends."""


@dataclass(frozen=True, slots=True)
class HighLevelClimb:
    """One high-level move to the take-off height: after the hand-over, or the whole of a take-off in flight."""

    ends_at: float
    """When the move's time is up, which ends the take-off. The drone trails the move, so it may still be a little
    short of the height."""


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


type TakeOffAndLandingPhase = InitialClimb | HighLevelClimb | LandingApproach | FinalDescent | None
"""Where take-off and landing is. None: no take-off or landing under way."""


# --- The flight state -----------------------------------------------------


@dataclass(frozen=True, slots=True)
class FlightState:
    """What our code remembers about the current flight. Every time in it is a snapshot's time or a value's arrival
    time."""

    flight_started_at: float | None = None
    """When the latest take-off was sent, or the flight was taken over. None with no flight: before the first, and once
    a motor stop or an emergency stop was sent."""
    was_taken_over: bool = False
    """The flight was taken over and our code has sent no take-off since, so there's no take-off grace to wait out."""
    motor_stop_sent_at: float | None = None
    """When the latest motor stop was sent. None once a flight starts after it, and after an emergency stop."""
    phase: TakeOffAndLandingPhase = None
    """A phase begins once its command's send has returned. The latest movement counts from before the send. So after a
    send that raised, the two can disagree, and the next update goes by the phase. With one under way, it sends the
    command again. With none, as at the start of a take-off, it sends nothing. A new command that cancels a phase ends
    it before its own send."""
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


def start_flight(
    previous: FlightState, snapshot: Snapshot, reading_limits: ReadingLimits, tuning: TakeOffAndLandingTuning
) -> FlightState:
    """The flight state once a take-off is sent. From the floor it's a new flight. If the drone may already be flying,
    the flight goes on: the take-off grace starts again, and the flight no longer counts as taken over."""
    if is_possibly_flying(previous, snapshot, reading_limits, tuning):
        return replace(previous, flight_started_at=snapshot.time, was_taken_over=False)
    return FlightState(flight_started_at=snapshot.time)


def take_over_flight(time: float) -> FlightState:
    """The flight state for a drone another program left flying."""
    return FlightState(flight_started_at=time, was_taken_over=True)


def end_flight_with_emergency_stop() -> FlightState:
    """The flight state after an emergency stop. It keeps no time for it, since an emergency stop needs no snapshot."""
    return FlightState()


def end_flight_with_motor_stop(time: float) -> FlightState:
    """The flight state once a motor stop was sent."""
    return FlightState(motor_stop_sent_at=time)


def add_movement(
    previous: FlightState, command: MovementCommand, time: float, tuning: TakeOffAndLandingTuning
) -> FlightState:
    """The flight state once a movement command is sent.

    A repeated setpoint is still the same movement. A high-level move sent again is a new one: the drone starts it over,
    so a final descent's time limit has to start over too.
    """
    latest = previous.latest_movement
    if latest is not None and latest.command == command and isinstance(command, LevelSetpoint | VelocitySetpoint):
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
        case LandingApproach() | FinalDescent() | None:
            return False


def is_landing(flight_state: FlightState) -> bool:
    """Whether a landing is under way. Pyright reports a phase without a case."""
    match flight_state.phase:
        case LandingApproach() | FinalDescent():
            return True
        case InitialClimb() | HighLevelClimb() | None:
            return False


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


def _get_final_descent(flight_state: FlightState) -> SentMovement | None:
    """The latest movement if it's a final descent, or None."""
    movement = flight_state.latest_movement
    return movement if movement is not None and _is_final_descent(movement.command) else None


def _is_final_descent(command: MovementCommand) -> bool:
    match command:
        case LevelSetpoint(vertical_speed=vertical_speed):
            return vertical_speed < 0.0
        case HighLevelDescent():
            return True
        case VelocitySetpoint() | HighLevelMove() | RelativeHighLevelMove():
            return False
