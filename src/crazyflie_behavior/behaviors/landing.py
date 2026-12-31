"""Landing, one step at a time: which request a landing needs on this tick, with the command it's sent as (ADR-0125).

Every behavior uses it, and it's the failsafe landing too. Call `get_next_landing_request` on every tick
until it's done, and ask for what it returns. The safety rules check each step and its numbers. A step they refuse
during the failsafe landing is an error, so every step here has to pass them, also without a usable snapshot value.
"""

from crazyflie_behavior.behaviors.high_level_moves import (
    compute_move_duration,
    get_estimated_position,
    make_hover,
    make_vertical_move,
)
from crazyflie_behavior.drone_commands import HighLevelDescent, LevelSetpoint, RelativeHighLevelMove
from crazyflie_behavior.flight_state import (
    Cruise,
    FinalDescent,
    HighLevelClimb,
    InitialClimb,
    LandingApproach,
    LandingHover,
    compute_final_descent_time_limit,
    get_fresh_down_distance,
    get_highest_down_distance,
    is_at_final_descent_height,
    is_move_under_way,
    is_streaming_setpoints,
)
from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.safety.requests import (
    ApproachFloorRequest,
    DescendBlindRequest,
    DescendLevelRequest,
    HoverBeforeLandingRequest,
    LandingRequest,
    StopMotorsRequest,
)
from crazyflie_behavior.safety.tick_context import (
    TickContext,
    get_phase_end_reason_this_tick,
    is_possibly_flying_this_tick,
)


def get_next_landing_request(tick: TickContext) -> LandingRequest | None:
    """The next step of a landing, or None when there's nothing to ask for: the drone goes on with the move it has, or
    its motors are stopped already.

    It lands from any phase, so a landing can start or go on at any time. A drone that isn't possibly flying only gets a
    motor stop, since a move down would spin up an armed drone's motors.
    """
    flight_state = tick.flight_state
    if flight_state.flight_started_at is None:
        # One motor stop, not one a tick.
        return StopMotorsRequest() if flight_state.motor_stop_sent_at is None else None
    if not is_possibly_flying_this_tick(tick):
        return StopMotorsRequest()
    reason = get_phase_end_reason_this_tick(tick)
    phase = flight_state.phase
    match phase:
        case LandingHover() | LandingApproach() if reason is None:
            # Waiting for the move to end. But a setpoint stream may be running, if a descent's send raised after it
            # went out, and one that isn't fed cuts the motors.
            return _make_final_descent_request(tick) if is_streaming_setpoints(flight_state) else None
        case Cruise() if is_move_under_way(
            flight_state, tick.snapshot.time
        ) and not _is_at_final_descent_height_this_tick(tick):
            return HoverBeforeLandingRequest(make_hover(tick))
        case None | HighLevelClimb() | Cruise() | LandingHover():
            return (
                _make_final_descent_request(tick)
                if _is_at_final_descent_height_this_tick(tick)
                else _make_approach_floor_request(tick)
            )
        case InitialClimb() | LandingApproach():
            return _make_final_descent_request(tick)
        case FinalDescent() if reason is not None:
            return StopMotorsRequest()
        case FinalDescent():
            return _make_descend_level_request(tick) if phase.is_level or is_streaming_setpoints(flight_state) else None


def _is_at_final_descent_height_this_tick(tick: TickContext) -> bool:
    """Whether the drone is already where the final descent starts."""
    return is_at_final_descent_height(tick.snapshot, tick.tuning.reading_limits, tick.tuning.take_off_and_landing)


def _make_final_descent_request(tick: TickContext) -> LandingRequest:
    """The final descent: level, or blind without a fresh down range distance."""
    distance = get_fresh_down_distance(tick.snapshot, tick.tuning.reading_limits)
    return _make_descend_blind_request(tick) if distance is None else _make_descend_level_request(tick)


def _make_approach_floor_request(tick: TickContext) -> ApproachFloorRequest:
    """A high-level move straight down, aimed below the final descent height. The drone trails it, so the down range
    ends the approach, not the move's end; the backup time ends it without a down range.

    A `go_to`, not the firmware's landing, which switches the motors off when it ends, even above the floor.
    """
    tuning = tick.tuning.take_off_and_landing
    speed = tuning.landing_approach_speed
    position = get_estimated_position(tick)
    if position is None:
        # No estimate: straight down from the commander's own position.
        drop = tuning.height_if_unknown
        move = RelativeHighLevelMove(Vector3(0.0, 0.0, -drop), compute_move_duration(drop, speed, tick))
        return ApproachFloorRequest(move)
    height = min(position.z, tuning.final_descent_height - tuning.landing_approach_aim_below)  # it never climbs
    return ApproachFloorRequest(make_vertical_move(position, height, speed, tick))


def _make_descend_level_request(tick: TickContext) -> DescendLevelRequest:
    return DescendLevelRequest(LevelSetpoint(-tick.tuning.take_off_and_landing.final_descent_speed))


def _make_descend_blind_request(tick: TickContext) -> DescendBlindRequest:
    """Straight down until the final descent's time limit, past the floor if need be. Unlike streamed setpoints, it
    keeps going if ticks stop."""
    tuning = tick.tuning.take_off_and_landing
    highest = get_highest_down_distance(tick.flight_state, tick.snapshot.time, tuning)
    duration = compute_final_descent_time_limit(highest, tuning)
    return DescendBlindRequest(HighLevelDescent(distance=tuning.final_descent_speed * duration, duration=duration))
