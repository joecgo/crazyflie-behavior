"""Taking off and landing, one step at a time: which request a climb or a landing needs on this tick (ADR-0125).

Every behavior uses them, and the failsafe landing is `land` too. Call one on every tick until it's done, and ask for
what it returns. They only pick the step: how far and how fast is worked out in `safety/approved_commands.py`, and every
limit is a safety rule.
"""

from crazyflie_behavior.drone_commands import StopMotors
from crazyflie_behavior.flight_state import (
    Cruise,
    FinalDescent,
    HighLevelClimb,
    InitialClimb,
    LandingApproach,
    LandingHover,
    PhaseEndReason,
    get_fresh_down_distance,
    is_at_final_descent_height,
    is_move_under_way,
    is_streaming,
)
from crazyflie_behavior.safety.requests import (
    ApproachFloor,
    ClimbLevel,
    ClimbRequest,
    ClimbTo,
    DescendBlind,
    DescendLevel,
    HoverBeforeLanding,
    LandingRequest,
    TakeOff,
)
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
                return ClimbLevel()
            return ClimbTo(height) if reason is PhaseEndReason.CLIMB_DONE else reason
        case None | Cruise() if not is_possibly_flying_this_tick(tick):
            # From the cruise too: a drone that came down by itself has no phase of its own for that.
            return TakeOff(height)
        case _:
            return None


def land(tick: TickContext) -> LandingRequest | None:
    """The next step of a landing, or None when there's nothing to ask for: the drone goes on with the move it has, or
    its motors are stopped already.

    It lands from any phase, so a landing can start or go on at any time. A drone that isn't possibly flying only gets a
    motor stop, since a move down would spin up an armed drone's motors.
    """
    flight_state = tick.flight_state
    if flight_state.flight_started_at is None:
        return StopMotors() if flight_state.motor_stop_sent_at is None else None  # one motor stop, not one a tick
    if not is_possibly_flying_this_tick(tick):
        return StopMotors()
    reason = get_phase_end_reason_this_tick(tick)
    phase = flight_state.phase
    match phase:
        case LandingHover() | LandingApproach() if reason is None:
            # Waiting for the move to end. But a setpoint stream may be running, if a descent's send raised after it
            # went out, and one that isn't fed cuts the motors.
            return _descend(tick) if is_streaming(flight_state) else None
        case Cruise() if is_move_under_way(flight_state, tick.snapshot.time) and not _is_low(tick):
            return HoverBeforeLanding()
        case None | HighLevelClimb() | Cruise() | LandingHover():
            return _descend(tick) if _is_low(tick) else ApproachFloor()
        case InitialClimb() | LandingApproach():
            return _descend(tick)
        case FinalDescent() if reason is not None:
            return StopMotors()
        case FinalDescent():
            return DescendLevel() if phase.is_level or is_streaming(flight_state) else None


def _is_low(tick: TickContext) -> bool:
    """Whether the drone is already where the final descent starts."""
    return is_at_final_descent_height(tick.snapshot, tick.tuning.reading_limits, tick.tuning.take_off_and_landing)


def _descend(tick: TickContext) -> LandingRequest:
    """The final descent: level, or blind without a fresh down range distance."""
    distance = get_fresh_down_distance(tick.snapshot, tick.tuning.reading_limits)
    return DescendBlind() if distance is None else DescendLevel()
