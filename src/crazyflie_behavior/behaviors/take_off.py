"""Taking off, one step at a time: how the climb is going, and which request it needs on this tick, with the command
it's sent as (ADR-0125).

Every behavior uses it. Ask for what `make_take_off_request` returns, then call `get_climb_progress` on every tick
until the drone is at the take-off height or the take-off has failed. The safety rules check each step and its numbers.
"""

from dataclasses import dataclass

from crazyflie_behavior.behaviors.high_level_moves import get_estimated_position, make_hover, make_vertical_move
from crazyflie_behavior.drone_commands import LevelSetpoint, StartTakeOff
from crazyflie_behavior.flight_state import Cruise, InitialClimb, PhaseEndReason
from crazyflie_behavior.safety.requests import ClimbLevelRequest, ClimbToRequest, TakeOffRequest
from crazyflie_behavior.safety.tick_context import (
    TickContext,
    get_phase_end_reason_this_tick,
    is_possibly_flying_this_tick,
)


def make_take_off_request(tick: TickContext, height: float) -> TakeOffRequest:
    """The first step of a take-off to `height` meters, for a drone on the floor."""
    return TakeOffRequest(height, StartTakeOff(tick.tuning.take_off_and_landing.initial_climb_speed))


@dataclass(frozen=True, slots=True)
class Climbing:
    """The drone is on its way to the take-off height."""

    request: ClimbLevelRequest | ClimbToRequest | None
    """The climb's next step, or None while the drone goes on with the move it has."""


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
                return Climbing(_make_climb_to_request(height, tick))
            return TakeOffFailed(reason.value)
        case None | Cruise() if not is_possibly_flying_this_tick(tick):
            # From the cruise too: a drone that came down by itself has no phase of its own for that.
            return TakeOffFailed("the drone came down by itself during the take-off")
        case _:
            position = get_estimated_position(tick)
            if position is not None and is_at_take_off_height(position.z, height, height_tolerance):
                return AtTakeOffHeight()
            return Climbing(None)


def is_at_take_off_height(height: float, take_off_height: float, height_tolerance: float) -> bool:
    """Whether `height` is within `height_tolerance` of `take_off_height` (meters)."""
    return abs(height - take_off_height) <= height_tolerance


def _make_climb_to_request(height: float, tick: TickContext) -> ClimbToRequest:
    """One high-level move straight up or down to `height`, over the estimated x and y."""
    position = get_estimated_position(tick)
    if position is None:
        return ClimbToRequest(make_hover(tick))  # no estimate, which the safety pre-check rules out: hold where it is
    return ClimbToRequest(
        make_vertical_move(position, height, tick.tuning.take_off_and_landing.take_off_height_speed, tick)
    )
