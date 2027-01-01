"""Taking off, one step at a time: how the climb is going, and which request it needs on this tick, with the command
it's sent as (ADR-0125).

Every behavior that takes off uses it. Ask for what `make_take_off_request` returns, then call `get_climb_progress` on
every tick until the drone is at the take-off height or the take-off has failed. The safety rules check each step and
its numbers.
"""

from dataclasses import dataclass

from crazyflie_behavior.drone_commands import HighLevelMove, LevelSetpoint, StartTakeOff, VelocitySetpoint
from crazyflie_behavior.flight_state import (
    Cruise,
    InitialClimb,
    PhaseEndReason,
    SteadyClimb,
    get_estimated_height,
)
from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.safety.requests import ClimbLevelRequest, ClimbSteadyRequest, ClimbToRequest, TakeOffRequest
from crazyflie_behavior.safety.tick_context import (
    TickContext,
    get_phase_end_reason_this_tick,
    get_steady_climb_end_reason_this_tick,
    is_possibly_flying_this_tick,
)
from crazyflie_behavior.snapshot import is_value_usable


def make_take_off_request(tick: TickContext, height: float) -> TakeOffRequest:
    """The first step of a take-off to `height` meters, for a drone on the floor."""
    return TakeOffRequest(height, StartTakeOff(tick.tuning.take_off_and_landing.initial_climb_speed))


@dataclass(frozen=True, slots=True)
class Climbing:
    """The drone is on its way to the take-off height. In a landing that's the answer too, without a request."""

    request: ClimbLevelRequest | ClimbSteadyRequest | ClimbToRequest | None
    """The climb's next step, or None while the drone goes on with the climb's last move."""


@dataclass(frozen=True, slots=True)
class AtTakeOffHeight:
    """The take-off is done."""


@dataclass(frozen=True, slots=True)
class TakeOffFailed:
    """The climb is over early. End the behavior failed (the flight end lands the drone) or go on with
    `get_next_landing_request`."""

    message: str
    """Why, for the log."""


type ClimbProgress = Climbing | AtTakeOffHeight | TakeOffFailed
"""How a climb is going."""


def get_climb_progress(tick: TickContext, height: float, height_tolerance: float) -> ClimbProgress:
    """How a take-off to `height` is going, on each tick after its `make_take_off_request`. Within `height_tolerance` of
    `height` counts as there. Both are in meters."""
    match tick.flight_state.phase:
        case InitialClimb():
            reason = get_phase_end_reason_this_tick(tick)
            if reason is None:
                return Climbing(ClimbLevelRequest(LevelSetpoint(tick.tuning.take_off_and_landing.initial_climb_speed)))
            if reason is PhaseEndReason.CLIMB_DONE:
                return _get_steady_climb_progress(tick, height)
            return TakeOffFailed(reason.value)
        case None | SteadyClimb() | Cruise() if not is_possibly_flying_this_tick(tick):
            # From the cruise too: a drone that came down by itself has no phase of its own for that.
            return TakeOffFailed("the drone came down by itself during the take-off")
        case SteadyClimb():
            return _get_steady_climb_progress(tick, height)
        case _:
            estimated_height = get_estimated_height(tick.snapshot, tick.tuning.reading_limits)
            if estimated_height is not None and is_at_take_off_height(estimated_height, height, height_tolerance):
                return AtTakeOffHeight()
            return Climbing(None)


def is_at_take_off_height(height: float, take_off_height: float, height_tolerance: float) -> bool:
    """Whether `height` is within `height_tolerance` of `take_off_height` (meters)."""
    return abs(height - take_off_height) <= height_tolerance


def _get_steady_climb_progress(tick: TickContext, height: float) -> Climbing | TakeOffFailed:
    """How the steady climb to `height` is going, whether it's under way or would start now: on up, then the climb's
    last move once it's close enough."""
    reason = get_steady_climb_end_reason_this_tick(tick, height)
    if reason is None:
        speed = tick.tuning.take_off_and_landing.take_off_height_speed
        return Climbing(ClimbSteadyRequest(height, VelocitySetpoint(Vector3(0.0, 0.0, speed), yaw_rate_rad_per_s=0.0)))
    if reason is PhaseEndReason.STEADY_CLIMB_DONE:
        return Climbing(_make_climb_to_request(tick, height))
    return TakeOffFailed(reason.value)


def _make_climb_to_request(tick: TickContext, height: float) -> ClimbToRequest:
    """The climb's last move: to `height`, over the estimated x and y. Without a duration, the firmware slows the drone
    down by itself as it comes closer, so the climb doesn't stop and start again on the way."""
    estimate = tick.snapshot.position_estimate
    if not is_value_usable(estimate, tick.snapshot.time, tick.tuning.reading_limits.stale_after):
        raise RuntimeError("The climb's last move needs a position estimate: the safety pre-check should rule this out")
    return ClimbToRequest(HighLevelMove(Vector3(estimate.value.x, estimate.value.y, height), duration=0.0))
