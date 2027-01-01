"""Landing, one step at a time: which request a landing needs on this tick, with the command it's sent as (ADR-0125).

Every behavior that lands the drone itself uses it, and it's the failsafe landing too. Call `get_next_landing_request`
on every tick until the flight state has no flight started, and ask for what it returns. The safety rules check each
step and its numbers. A step they refuse during the failsafe landing is an error, so every step here has to pass them,
also without a usable snapshot value.
"""

from crazyflie_behavior.drone_commands import HighLevelDescent, LevelSetpoint, VelocitySetpoint
from crazyflie_behavior.flight_state import (
    Cruise,
    FinalDescent,
    InitialClimb,
    LandingApproach,
    SteadyClimb,
    compute_final_descent_time_limit,
    get_fresh_down_distance,
    get_highest_down_distance,
    is_streaming_setpoints,
)
from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.safety.requests import (
    ApproachFloorRequest,
    DescendBlindRequest,
    DescendLevelRequest,
    LandingRequest,
    StopMotorsRequest,
)
from crazyflie_behavior.safety.tick_context import (
    TickContext,
    get_landing_approach_end_reason_this_tick,
    get_phase_end_reason_this_tick,
    is_possibly_flying_this_tick,
)


def get_next_landing_request(tick: TickContext) -> LandingRequest | None:
    """The next step of a landing, or None when there's nothing to ask for: the drone goes on with the blind descent it
    has, or its motors are stopped already.

    It lands from any phase, so a landing can start or go on at any time. A drone that isn't possibly flying only gets a
    motor stop, since a move down would spin up an armed drone's motors.
    """
    flight_state = tick.flight_state
    if flight_state.flight_started_at is None:
        # One motor stop, not one a tick.
        return StopMotorsRequest() if flight_state.motor_stop_sent_at is None else None
    if not is_possibly_flying_this_tick(tick):
        return StopMotorsRequest()
    phase = flight_state.phase
    match phase:
        case None | SteadyClimb() | Cruise() | LandingApproach():
            # An approach that would be over at once never starts, such as one without a down range distance.
            is_approach_over = get_landing_approach_end_reason_this_tick(tick) is not None
            return _make_final_descent_request(tick) if is_approach_over else _make_approach_floor_request(tick)
        case InitialClimb():
            return _make_final_descent_request(tick)
        case FinalDescent() if get_phase_end_reason_this_tick(tick) is not None:
            return StopMotorsRequest()
        case FinalDescent():
            # A blind descent goes on by itself. But if a behavior asked for a level one and that send raised after it
            # went out, a setpoint stream is running, and one that isn't fed cuts the motors.
            return _make_descend_level_request(tick) if phase.is_level or is_streaming_setpoints(flight_state) else None


def _make_final_descent_request(tick: TickContext) -> LandingRequest:
    """The final descent: level, or blind without a fresh down range distance."""
    distance = get_fresh_down_distance(tick.snapshot, tick.tuning.reading_limits)
    return _make_descend_blind_request(tick) if distance is None else _make_descend_level_request(tick)


def _make_approach_floor_request(tick: TickContext) -> ApproachFloorRequest:
    """Straight down, holding the sideways speed at 0, so the drone doesn't slide on the way.

    Not the firmware's landing, which switches the motors off when it ends, even above the floor.
    """
    speed = tick.tuning.take_off_and_landing.landing_approach_speed
    return ApproachFloorRequest(VelocitySetpoint(Vector3(0.0, 0.0, -speed), yaw_rate_rad_per_s=0.0))


def _make_descend_level_request(tick: TickContext) -> DescendLevelRequest:
    return DescendLevelRequest(LevelSetpoint(-tick.tuning.take_off_and_landing.final_descent_speed))


def _make_descend_blind_request(tick: TickContext) -> DescendBlindRequest:
    """Straight down until the final descent's time limit, past the floor if need be. Unlike streamed setpoints, it
    keeps going if ticks stop."""
    tuning = tick.tuning.take_off_and_landing
    highest = get_highest_down_distance(tick.flight_state, tick.snapshot.time, tuning)
    duration = compute_final_descent_time_limit(highest, tuning)
    return DescendBlindRequest(HighLevelDescent(distance=tuning.final_descent_speed * duration, duration=duration))
