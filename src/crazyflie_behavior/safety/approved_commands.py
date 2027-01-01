"""What an approved command request is sent as: its own command, unchanged, and the flight phase it's sent for, if any.

Only `judge` asks for one, after every rule passed, and only this module makes an `ApprovedCommand`. The tick step sends
nothing else, so nothing reaches the drone unjudged. `MoveToRequest` is the one request whose command is made here,
with the behavior's duration or the shortest one allowed (ADR-0126).
"""

import math
from dataclasses import dataclass

from crazyflie_behavior.drone_commands import (
    Arm,
    Chirp,
    HighLevelMove,
    MovementCommand,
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
)
from crazyflie_behavior.safety.requests import (
    ApproachFloorRequest,
    ArmRequest,
    ChirpRequest,
    ClimbLevelRequest,
    ClimbToRequest,
    CommandRequest,
    DescendBlindRequest,
    DescendLevelRequest,
    HoverBeforeLandingRequest,
    HoverRequest,
    MoveToRequest,
    Refusal,
    Refused,
    ResetEstimateRequest,
    SetVelocityRequest,
    SilenceRequest,
    StopMotorsRequest,
    TakeOffRequest,
    ToneRequest,
)
from crazyflie_behavior.safety.tick_context import TickContext

MOVE_PEAK_SPEED_FACTOR = 2.5
"""A move's top speed may be up to this many times its average speed. From rest, the firmware's curve peaks at 2.19
times the average, so this leaves some room (ADR-0126)."""


@dataclass(frozen=True, slots=True)
class ApprovedFlightCommand:
    """An approved command for a flight phase (glossary: Approved command). It may start the phase or go on with it."""

    command: StartTakeOff | MovementCommand
    phase: FlightPhase
    """The flight phase it's sent for."""


@dataclass(frozen=True, slots=True)
class ApprovedPlainCommand:
    """An approved command without a flight phase (glossary: Approved command)."""

    command: Arm | StopMotors | ResetEstimate | Chirp | Tone | Silence


type ApprovedCommand = ApprovedFlightCommand | ApprovedPlainCommand
"""What an approved request is sent as (glossary: Approved command)."""

type Verdict = ApprovedCommand | Refused
"""The safety layer's answer to a command request (glossary: Verdict). Approved means the request may be sent, not that
the drone did it: what happens shows up in later snapshots (ADR-0025)."""


@dataclass(frozen=True, slots=True)
class JudgedRequest:
    """A command request with its verdict (glossary: Judged request)."""

    request: CommandRequest
    verdict: Verdict


@dataclass(frozen=True, slots=True)
class ApprovedRequest:
    """A judged request that was approved, so it may be sent."""

    request: CommandRequest
    verdict: ApprovedCommand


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

    @property
    def approved_requests(self) -> tuple[ApprovedRequest, ...]:
        return tuple(
            ApprovedRequest(judged.request, judged.verdict)
            for judged in self.judged_requests
            if not isinstance(judged.verdict, Refused)
        )


def make_approved_command(request: CommandRequest, tick: TickContext) -> ApprovedCommand:
    """`request`'s own command, with the flight phase a movement starts, now that every rule has passed. Pyright reports
    a request without a case."""
    time = tick.snapshot.time
    match request:
        case TakeOffRequest() | ClimbLevelRequest():
            return ApprovedFlightCommand(request.command, InitialClimb())
        case ClimbToRequest():
            return ApprovedFlightCommand(request.command, HighLevelClimb(ends_at=time + request.command.duration))
        case HoverBeforeLandingRequest():
            return ApprovedFlightCommand(request.command, LandingHover(ends_at=time + request.command.duration))
        case ApproachFloorRequest():
            backup_time = tick.tuning.take_off_and_landing.landing_approach_backup_time
            ends_at = time + request.command.duration + backup_time
            return ApprovedFlightCommand(request.command, LandingApproach(ends_at))
        case DescendLevelRequest():
            return ApprovedFlightCommand(request.command, FinalDescent(is_level=True))
        case DescendBlindRequest():
            return ApprovedFlightCommand(request.command, FinalDescent(is_level=False))
        case HoverRequest():
            return ApprovedFlightCommand(request.command, Cruise())
        case MoveToRequest():
            return ApprovedFlightCommand(
                HighLevelMove(request.position, _compute_move_to_duration(request, tick)), Cruise()
            )
        case (
            ArmRequest()
            | StopMotorsRequest()
            | ResetEstimateRequest()
            | ChirpRequest()
            | ToneRequest()
            | SilenceRequest()
        ):
            return ApprovedPlainCommand(request.command)
        case SetVelocityRequest():
            # judge() never approves it (backlog #211): a bug if it ever happens.
            raise RuntimeError(f"{request} was approved before the speed envelope")


def _compute_move_to_duration(move: MoveToRequest, tick: TickContext) -> float:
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
