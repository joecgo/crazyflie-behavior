"""Taking off, one step at a time: which request a climb needs on this tick, with the command it's sent as (ADR-0125).

Every behavior uses it. Call `take_off` on every tick until it's done, and ask for what it returns. The safety rules
check each step and its numbers.
"""

from crazyflie_behavior.behaviors.high_level_moves import get_estimated_position, make_hover, make_vertical_move
from crazyflie_behavior.drone_commands import LevelSetpoint, StartTakeOff
from crazyflie_behavior.flight_state import Cruise, InitialClimb, PhaseEndReason
from crazyflie_behavior.safety.requests import ClimbLevelRequest, ClimbRequest, ClimbToRequest, TakeOffRequest
from crazyflie_behavior.safety.tick_context import (
    TickContext,
    get_phase_end_reason_this_tick,
    is_possibly_flying_this_tick,
)


def take_off(tick: TickContext, height: float) -> ClimbRequest | PhaseEndReason | None:
    """The next step of a take-off to `height` meters, None when there's nothing to ask for, or why the climb failed.

    None means the drone is on its way up, already there or landing: compare its height to see whether it's there. After
    a failed climb the drone needs a landing, so end the behavior failed (the flight end lands the drone) or go on with
    `land`.
    """
    match tick.flight_state.phase:
        case InitialClimb():
            reason = get_phase_end_reason_this_tick(tick)
            if reason is None:
                return ClimbLevelRequest(LevelSetpoint(tick.tuning.take_off_and_landing.initial_climb_speed))
            return _climb_to(height, tick) if reason is PhaseEndReason.CLIMB_DONE else reason
        case None | Cruise() if not is_possibly_flying_this_tick(tick):
            # From the cruise too: a drone that came down by itself has no phase of its own for that.
            return start_take_off(tick, height)
        case _:
            return None


def start_take_off(tick: TickContext, height: float) -> TakeOffRequest:
    """The first step of a take-off to `height` meters, for a drone on the floor."""
    return TakeOffRequest(height, StartTakeOff(tick.tuning.take_off_and_landing.initial_climb_speed))


def _climb_to(height: float, tick: TickContext) -> ClimbToRequest:
    """One high-level move straight up or down to `height`, over the estimated x and y."""
    position = get_estimated_position(tick)
    if position is None:
        return ClimbToRequest(make_hover(tick))  # no estimate, which the safety pre-check rules out: hold where it is
    return ClimbToRequest(
        make_vertical_move(position, height, tick.tuning.take_off_and_landing.take_off_height_speed, tick)
    )
