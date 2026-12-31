"""What an approved command request is sent as: the command with its numbers, and the flight phase it starts.

Only `judge` asks for one, after every rule passed, and only this module makes an `ApprovedCommand`. The tick step sends
nothing else, so nothing reaches the drone unjudged. It works out numbers and sends nothing. Its own module because the
numbers change with take-off and landing's tuning, and the rules with what's safe.
"""

import math
from dataclasses import dataclass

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
)
from crazyflie_behavior.flight_state import (
    Cruise,
    FinalDescent,
    FlightPhase,
    HighLevelClimb,
    InitialClimb,
    LandingApproach,
    LandingHover,
    compute_final_descent_time_limit,
    get_highest_down_distance,
)
from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.safety.requests import (
    ApproachFloor,
    ClimbLevel,
    ClimbTo,
    CommandRequest,
    DescendBlind,
    DescendLevel,
    Hover,
    HoverBeforeLanding,
    MoveTo,
    Refusal,
    Refused,
    SetVelocity,
    TakeOff,
)
from crazyflie_behavior.safety.tick_context import TickContext

MOVE_PEAK_SPEED_FACTOR = 2.5
"""A move's top speed may be up to this many times its average speed. From rest, the firmware's curve peaks at 2.19
times the average, so this leaves some room (ADR-0126)."""


@dataclass(frozen=True, slots=True)
class ApprovedCommand:
    """An approved request, as it's sent."""

    command: DroneCommand
    phase: FlightPhase
    """The flight phase once a movement command or a motor stop is sent. Any other command leaves the phase as it is."""


type Verdict = ApprovedCommand | Refused
"""The safety layer's answer to a command request (glossary: Verdict). Approved means the request may be sent, not that
the drone did it: what happens shows up in later snapshots (ADR-0025)."""


@dataclass(frozen=True, slots=True)
class JudgedRequest:
    """A command request with its verdict (glossary: Judged request)."""

    request: CommandRequest
    verdict: Verdict


@dataclass(frozen=True, slots=True)
class Attempt:
    """One pass of a behavior deciding and the safety rules judging (glossary: Attempt)."""

    judged_requests: tuple[JudgedRequest, ...]
    """In the order they'd be sent: movement, buzzer, estimate reset."""

    @property
    def refusals(self) -> tuple[Refusal, ...]:
        return tuple(
            Refusal(judged.request, judged.verdict.broken_rules)
            for judged in self.judged_requests
            if isinstance(judged.verdict, Refused)
        )


def make_approved_command(request: CommandRequest, tick: TickContext) -> ApprovedCommand:
    """What `request` is sent as, now that every rule has passed. Pyright reports a request without a case."""
    tuning = tick.tuning.take_off_and_landing
    phase = tick.flight_state.phase
    match request:
        case TakeOff():
            return ApprovedCommand(StartTakeOff(tuning.initial_climb_speed), InitialClimb())
        case ClimbLevel():
            return ApprovedCommand(LevelSetpoint(tuning.initial_climb_speed), InitialClimb())
        case ClimbTo():
            return _make_high_level_climb(request.height, tick)
        case HoverBeforeLanding():
            hover = _make_hover(tick)
            return ApprovedCommand(hover, LandingHover(ends_at=tick.snapshot.time + hover.duration))
        case ApproachFloor():
            return _make_landing_approach(tick)
        case DescendLevel():
            return ApprovedCommand(LevelSetpoint(-tuning.final_descent_speed), FinalDescent(is_level=True))
        case DescendBlind():
            return _make_blind_descent(tick)
        case StopMotors():
            return ApprovedCommand(request, None)
        case Hover():
            return ApprovedCommand(_make_hover(tick), Cruise())
        case MoveTo():
            return ApprovedCommand(HighLevelMove(request.position, _compute_move_to_duration(request, tick)), Cruise())
        case Arm() | ResetEstimate() | Chirp() | Tone() | Silence():
            return ApprovedCommand(request, phase)
        case SetVelocity():
            # judge() never approves it (backlog #211): a bug if it ever happens.
            raise RuntimeError(f"{request} was approved before the speed envelope")


def _make_hover(tick: TickContext) -> RelativeHighLevelMove:
    """The drone holds at the high-level commander's own setpoint, or at its own position estimate after a setpoint
    stream: both are on board, so no telemetry delay goes into it. It keeps the yaw (ADR-0103)."""
    return RelativeHighLevelMove(Vector3.ZERO, tick.tuning.take_off_and_landing.hover_settle_duration)


def _make_high_level_climb(height: float, tick: TickContext) -> ApprovedCommand:
    """One high-level move straight up or down to `height`, over the estimated x and y."""
    tuning = tick.tuning.take_off_and_landing
    position = tick.snapshot.position_estimate
    if position is None:
        move = _make_hover(tick)  # no estimate yet, which connect() rules out: hold where it is
    else:
        estimated_position = position.value
        duration = _compute_move_duration(
            height - estimated_position.z, tuning.take_off_height_speed, tuning.min_move_duration
        )
        move = HighLevelMove(Vector3(estimated_position.x, estimated_position.y, height), duration)
    return ApprovedCommand(move, HighLevelClimb(ends_at=tick.snapshot.time + move.duration))


def _make_landing_approach(tick: TickContext) -> ApprovedCommand:
    """A high-level move straight down, aimed below the final descent height. The drone trails it, so the down range
    ends the approach, not the move's end; the backup time ends it without a down range.

    A `go_to`, not the firmware's landing, which switches the motors off when it ends, even above the floor.
    """
    tuning = tick.tuning.take_off_and_landing
    position = tick.snapshot.position_estimate
    speed = tuning.landing_approach_speed
    if position is None:
        # No estimate yet: straight down from the commander's own position.
        drop = tuning.height_if_unknown
        move = RelativeHighLevelMove(
            Vector3(0.0, 0.0, -drop), _compute_move_duration(drop, speed, tuning.min_move_duration)
        )
    else:
        estimated_position = position.value
        height = min(estimated_position.z, tuning.final_descent_height - tuning.landing_approach_aim_below)
        duration = _compute_move_duration(estimated_position.z - height, speed, tuning.min_move_duration)
        move = HighLevelMove(Vector3(estimated_position.x, estimated_position.y, height), duration)
    ends_at = tick.snapshot.time + move.duration + tuning.landing_approach_backup_time
    return ApprovedCommand(move, LandingApproach(ends_at))


def _make_blind_descent(tick: TickContext) -> ApprovedCommand:
    """Straight down until the final descent's time limit, past the floor if need be. Unlike streamed setpoints, it
    keeps going if ticks stop."""
    tuning = tick.tuning.take_off_and_landing
    highest = get_highest_down_distance(tick.flight_state, tick.snapshot.time, tuning)
    duration = compute_final_descent_time_limit(highest, tuning)
    descent = HighLevelDescent(distance=tuning.final_descent_speed * duration, duration=duration)
    return ApprovedCommand(descent, FinalDescent(is_level=False))


def _compute_move_duration(distance: float, speed: float, minimum: float) -> float:
    """Seconds. The high-level commander takes a duration, not a speed. The minimum stops a tiny distance from becoming
    a near-instant, violent move."""
    if speed <= 0.0:
        raise ValueError(f"Speed must be positive: {speed}")
    return max(abs(distance) / speed, minimum)


def _compute_move_to_duration(move: MoveTo, tick: TickContext) -> float:
    """Seconds: how long a behavior's move takes (ADR-0126). It's the shortest duration allowed for the distance, or the
    longer one the behavior asks for. One that's too short is clamped to the shortest, and one that isn't finite is
    ignored."""
    position = tick.snapshot.position_estimate
    if position is None:
        raise RuntimeError(f"{move} was approved without a position estimate")  # its rules require one
    offset = move.position - position.value
    distance = math.hypot(offset.x, offset.y, offset.z)
    shortest = max(
        tick.tuning.take_off_and_landing.min_move_duration,
        MOVE_PEAK_SPEED_FACTOR * distance / tick.tuning.safety.move_max_average_speed,
    )
    # Not finite is checked first: Python's `max` can return NaN.
    if move.duration is None or not math.isfinite(move.duration):
        return shortest
    return max(shortest, move.duration)
