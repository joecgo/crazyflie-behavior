"""The safety rules (ADR-0124, ADR-0130): whether a snapshot is safe to fly on, and whether a command request is
approved.

Everything here only decides, from the tick context it's given. Nothing sends a command, logs, waits or
keeps state: the tick plan acts on a failed pre-check, and the decision loop on each verdict.
"""

import math
from collections.abc import Callable
from functools import partial

from crazyflie_behavior.drone_commands import HighLevelDescent, HighLevelMove, LevelSetpoint, RelativeHighLevelMove
from crazyflie_behavior.flight_state import (
    FinalDescent,
    PhaseEndReason,
    compute_final_descent_time_limit,
    get_highest_down_distance,
    is_in_initial_climb,
    is_landing,
    is_taking_off,
)
from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.reading_limits import ReadingLimits
from crazyflie_behavior.safety.approved_commands import Attempt, JudgedRequest, Verdict, make_approved_command
from crazyflie_behavior.safety.limits import SafetyTuning
from crazyflie_behavior.safety.requests import (
    ApproachFloorRequest,
    ArmRequest,
    BrokenRule,
    ChirpRequest,
    ClimbLevelRequest,
    ClimbToRequest,
    CommandRequest,
    DescendBlindRequest,
    DescendLevelRequest,
    FlightEndReason,
    HoverBeforeLandingRequest,
    HoverRequest,
    LandingRequest,
    MoveToRequest,
    Refused,
    ResetEstimateRequest,
    SafetyRule,
    SetVelocityRequest,
    SilenceRequest,
    StopMotorsRequest,
    TakeOffRequest,
    ToneRequest,
)
from crazyflie_behavior.safety.tick_context import (
    TickContext,
    get_phase_end_reason_this_tick,
    is_possibly_flying_this_tick,
)
from crazyflie_behavior.snapshot import (
    Missing,
    NotFinite,
    RangeReading,
    RangeStatus,
    Stale,
    Stamped,
    TelemetryValue,
    get_unusable_reason,
    is_value_usable,
)

# --- Safety rules (ADR-0124) ----------------------------------------------
# A rule is a small function: the tick context in; the broken rule with its message, or None, out. It stores nothing,
# and its answer doesn't depend on the rules before it. A rule on a value in the request, such as a height, takes that
# value too: `_get_rules_for` fills it in.
#
# All broken rules are reported, each one once.
#
# In short: if the drone status is missing, you see one error about that, instead of three errors with the same cause.
# When a value is unusable, every rule that needs it gives the answer of the rule that requires it, and
# `_get_broken_rules` keeps one of each.
# A rule that still checks something without a usable value says so in its docstring.
#
# What a rule can count on:
#   - For a behavior's request, the pre-check has passed, so the drone status and the down range are fresh.
#   - The failsafe landing may come after a failed pre-check, so the rules of a landing step and of the motor stop need
#     no usable value. The exception: an approach to a height needs a finite position estimate, which may be stale.
#     Without one, the approach goes down by a distance instead.


type _Rule = Callable[[TickContext], BrokenRule | None]


def _require_usable(
    rule: SafetyRule,
    name: str,
    stamped: Stamped[TelemetryValue] | None,
    time: float,
    stale_after: float,
    *,
    unit: str = "",
) -> BrokenRule | None:
    """`rule` is broken when nothing can be decided on this value: it's missing, stale or not finite (ADR-0110). `name`
    and `unit` are the value's, for the message."""
    reason = get_unusable_reason(stamped, time, stale_after)
    match reason:
        case None:
            return None
        case Missing():
            message = f"no {name} yet"
        case Stale():
            message = f"{name} is {reason.age:.2f} s old (stale after {stale_after:g} s)"
        case NotFinite(value=RangeReading(distance=distance)):
            message = f"{name} distance isn't finite: {distance} {unit}"
        case NotFinite(value=Vector3(x=x, y=y, z=z)):
            message = f"{name} isn't finite: ({x:.2f}, {y:.2f}, {z:.2f}) {unit}"
        case NotFinite():
            message = f"{name} isn't finite: {reason.value} {unit}"
    return BrokenRule(rule, message)


def _require_position_estimate(tick: TickContext) -> BrokenRule | None:
    """Returns the broken rule with its message, or None if it isn't broken."""
    return _require_usable(
        SafetyRule.UNUSABLE_POSITION_ESTIMATE,
        "position estimate",
        tick.snapshot.position_estimate,
        tick.snapshot.time,
        tick.tuning.reading_limits.stale_after,
        unit="m",
    )


def _require_velocity_estimate(tick: TickContext) -> BrokenRule | None:
    """For a take-off only: the safety pre-check doesn't check the velocity estimate, which can go stale while the
    position estimate stays fresh (ADR-0101).

    Returns the broken rule with its message, or None if it isn't broken.
    """
    return _require_usable(
        SafetyRule.UNUSABLE_VELOCITY_ESTIMATE,
        "velocity estimate",
        tick.snapshot.velocity_estimate,
        tick.snapshot.time,
        tick.tuning.reading_limits.stale_after,
        unit="m/s",
    )


def _require_velocity_uncertainty(tick: TickContext) -> BrokenRule | None:
    """Not finite counts as missing (ADR-0110). A take-off would otherwise read +inf as no flow, and -inf as flow.

    Returns the broken rule with its message, or None if it isn't broken.
    """
    return _require_usable(
        SafetyRule.UNUSABLE_VELOCITY_UNCERTAINTY,
        "velocity uncertainty",
        tick.snapshot.velocity_uncertainty,
        tick.snapshot.time,
        tick.tuning.reading_limits.stale_after,
        unit="m/s",
    )


def _require_down_range(tick: TickContext) -> BrokenRule | None:
    """The latest down range reading must have arrived and be fresh, and a distance in it must be finite. An
    out-of-range or invalid one passes: only `_require_on_the_floor` needs a distance.

    Returns the broken rule with its message, or None if it isn't broken.
    """
    return _require_usable(
        SafetyRule.UNUSABLE_DOWN_RANGE,
        "down range",
        tick.snapshot.range_readings.down,
        tick.snapshot.time,
        tick.tuning.reading_limits.stale_after,
        unit="m",
    )


def _require_drone_status(tick: TickContext) -> BrokenRule | None:
    """Returns the broken rule with its message, or None if it isn't broken."""
    return _require_usable(
        SafetyRule.UNUSABLE_DRONE_STATUS,
        "drone status",
        tick.snapshot.drone_status,
        tick.snapshot.time,
        tick.tuning.reading_limits.stale_after,
    )


def _require_battery_voltage(tick: TickContext) -> BrokenRule | None:
    """Returns the broken rule with its message, or None if it isn't broken."""
    return _require_usable(
        SafetyRule.UNUSABLE_BATTERY_VOLTAGE,
        "battery voltage",
        tick.snapshot.battery_voltage,
        tick.snapshot.time,
        tick.tuning.safety.battery_stale_after,
        unit="V",
    )


def _require_no_low_battery(tick: TickContext) -> BrokenRule | None:
    """Two readings in a row below the low-battery limit break it, or the first reading of all if it's low (ADR-0069).

    Returns the broken rule with its message, or None if it isn't broken.
    """
    battery = tick.snapshot.battery_voltage
    if not is_value_usable(battery, tick.snapshot.time, tick.tuning.safety.battery_stale_after):
        return _require_battery_voltage(tick)
    limit = tick.tuning.safety.low_battery_voltage
    low_since = tick.flight_state.battery_low_since
    if battery.value < limit and low_since is not None and battery.arrival_time > low_since:
        return BrokenRule(SafetyRule.LOW_BATTERY, f"battery at {battery.value:.2f} V (land below {limit:.2f} V)")
    return None


def _require_no_crash(tick: TickContext) -> BrokenRule | None:
    """A stale status that says crashed still counts: a stale "yes" is no reason to think it's over.

    Returns the broken rule with its message, or None if it isn't broken.
    """
    status = tick.snapshot.drone_status
    if status is None:
        return _require_drone_status(tick)
    if not status.value.is_crashed:
        return None
    return BrokenRule(SafetyRule.CRASHED, "the drone reports a crash")


def _require_no_tumble(tick: TickContext) -> BrokenRule | None:
    """A stale status that says tumbled still counts: a stale "yes" is no reason to think it's over.

    Returns the broken rule with its message, or None if it isn't broken.
    """
    status = tick.snapshot.drone_status
    if status is None:
        return _require_drone_status(tick)
    if not status.value.is_tumbled:
        return None
    return BrokenRule(SafetyRule.TUMBLED, "the drone reports it has tumbled")


def _require_flow_in_flight(tick: TickContext) -> BrokenRule | None:
    """The velocity uncertainty must be under its limit at this height, or under the lowest limit if the height isn't
    known (ADR-0064).

    Returns the broken rule with its message, or None if it isn't broken.
    """
    uncertainty = tick.snapshot.velocity_uncertainty
    if not is_value_usable(uncertainty, tick.snapshot.time, tick.tuning.reading_limits.stale_after):
        return _require_velocity_uncertainty(tick)
    height = _get_known_height(tick)
    limit = compute_in_flight_velocity_uncertainty_limit(height, tick.tuning.safety, tick.tuning.reading_limits)
    if uncertainty.value < limit:
        return None
    at_height = "an unknown height" if height is None else f"{height:.2f} m"
    return BrokenRule(
        SafetyRule.NO_FLOW,
        f"velocity uncertainty {uncertainty.value:.3f} m/s in flight, must be under {limit:g} at {at_height}: no flow",
    )


def compute_in_flight_velocity_uncertainty_limit(
    height: float | None, safety: SafetyTuning, reading_limits: ReadingLimits
) -> float:
    """Meters per second: in flight, the velocity uncertainty must be under this at `height` meters (ADR-0064).

    An unknown height (None, or not finite) gets the lowest limit.
    """
    if height is None or not math.isfinite(height):
        return reading_limits.flow_velocity_uncertainty
    limit_at_height = safety.velocity_uncertainty_limit_per_meter * height
    return min(safety.max_velocity_uncertainty_limit, max(reading_limits.flow_velocity_uncertainty, limit_at_height))


def _get_known_height(tick: TickContext) -> float | None:
    """Meters: the position estimate's height, or None if the estimate isn't usable."""
    position = tick.snapshot.position_estimate
    return (
        position.value.z
        if is_value_usable(position, tick.snapshot.time, tick.tuning.reading_limits.stale_after)
        else None
    )


def _require_not_flying(tick: TickContext) -> BrokenRule | None:
    """Both the drone status and "possibly flying" must say no. The status alone still says no just after a take-off,
    and "possibly flying" is false before our code starts a flight, even if the drone is in the air.

    Returns the broken rule with its message, or None if it isn't broken.
    """
    status = tick.snapshot.drone_status
    if is_possibly_flying_this_tick(tick) or (status is not None and status.value.is_flying):
        return BrokenRule(SafetyRule.ALREADY_FLYING, "the drone is already flying")
    return _require_drone_status(tick) if status is None else None


def _require_armed(tick: TickContext) -> BrokenRule | None:
    """A stale status is still checked.

    Returns the broken rule with its message, or None if it isn't broken.
    """
    status = tick.snapshot.drone_status
    if status is None:
        return _require_drone_status(tick)
    return None if status.value.is_armed else BrokenRule(SafetyRule.NOT_ARMED, "the drone isn't armed")


def _require_take_off_battery(tick: TickContext) -> BrokenRule | None:
    """At or above the take-off limit (ADR-0051). Checked on a take-off request, before the motors cause any sag.

    Returns the broken rule with its message, or None if it isn't broken.
    """
    # The pre-check doesn't check this limit on the floor too: just after a take-off the drone status still says "not
    # flying" but the voltage already sags, so every flight would fail the pre-check and land.
    battery = tick.snapshot.battery_voltage
    if not is_value_usable(battery, tick.snapshot.time, tick.tuning.safety.battery_stale_after):
        return _require_battery_voltage(tick)
    limit = tick.tuning.safety.take_off_battery_voltage
    if battery.value >= limit:
        return None
    return BrokenRule(
        SafetyRule.BATTERY_BELOW_TAKE_OFF_LIMIT, f"battery at {battery.value:.2f} V (take off from {limit:.2f} V)"
    )


def _require_on_the_floor(tick: TickContext) -> BrokenRule | None:
    """The down range must read the floor (ADR-0054). This is the rule that requires a distance, so it has its own
    message for a missing one. A stale distance is still checked.

    Returns the broken rule with its message, or None if it isn't broken.
    """
    down = tick.snapshot.range_readings.down
    if down is None or down.value.status is not RangeStatus.DISTANCE or down.value.distance is None:
        return BrokenRule(SafetyRule.NO_FLOOR_READING, "the down range doesn't read the floor: no distance")
    # False for NaN too, so a distance that isn't finite doesn't read the floor (ADR-0110).
    limit = tick.tuning.reading_limits.touchdown_down_range
    if down.value.distance <= limit:
        return None
    return BrokenRule(
        SafetyRule.NO_FLOOR_READING,
        f"the down range doesn't read the floor: {down.value.distance:.3f} m (floor up to {limit:g})",
    )


def _is_without_flow(tick: TickContext) -> bool:
    """Whether a take-off starts without flow. The two rules below look for wrong flow, so then they don't apply. The
    take-off goes ahead, and the initial climb checks the flow at the final descent height (ADR-0054, ADR-0077).
    With a missing velocity uncertainty it's False, so the two rules still check the estimate."""
    uncertainty = tick.snapshot.velocity_uncertainty
    return uncertainty is not None and uncertainty.value >= tick.tuning.reading_limits.flow_velocity_uncertainty


def _require_still_estimate(tick: TickContext) -> BrokenRule | None:
    """With flow arriving, the estimated horizontal speed must be a still drone's: under `floor_max_speed` (ADR-0054,
    ADR-0060).

    Returns the broken rule with its message, or None if it isn't broken.
    """
    if _is_without_flow(tick):
        return None
    velocity = tick.snapshot.velocity_estimate
    if not is_value_usable(velocity, tick.snapshot.time, tick.tuning.reading_limits.stale_after):
        return _require_velocity_estimate(tick)
    speed = math.hypot(velocity.value.x, velocity.value.y)
    limit = tick.tuning.reading_limits.floor_max_speed
    if speed < limit:
        return None
    return BrokenRule(
        SafetyRule.ESTIMATE_MOVING, f"the estimate is moving on the floor: {speed:.3f} m/s, must be under {limit:g}"
    )


def _require_estimate_at_the_reset_point(tick: TickContext) -> BrokenRule | None:
    """With flow arriving, the position estimate must show the drone at the reset point (ADR-0054).

    Returns the broken rule with its message, or None if it isn't broken.
    """
    if _is_without_flow(tick):
        return None
    position = tick.snapshot.position_estimate
    if not is_value_usable(position, tick.snapshot.time, tick.tuning.reading_limits.stale_after):
        return _require_position_estimate(tick)
    distance = math.hypot(position.value.x, position.value.y)
    limit = tick.tuning.safety.take_off_max_distance_from_reset_point
    if distance <= limit:
        return None
    return BrokenRule(
        SafetyRule.ESTIMATE_OFF_RESET_POINT,
        f"the estimate is {distance:.3f} m from the reset point, must be within {limit:g}: request an estimate reset",
    )


def _require_flying(tick: TickContext) -> BrokenRule | None:
    """The drone must be possibly flying: on the floor, a hover, a move or a step of a landing would spin up an armed
    drone's motors. This rule doesn't use the drone status alone, which goes on saying flying for 2 s after the motors
    stop.

    Returns the broken rule with its message, or None if it isn't broken.
    """
    if is_possibly_flying_this_tick(tick):
        return None
    return BrokenRule(SafetyRule.NOT_FLYING, "the drone isn't flying")


def _require_no_take_off(tick: TickContext) -> BrokenRule | None:
    """No take-off may be under way: a hover or a move would cut it short.

    Returns the broken rule with its message, or None if it isn't broken.
    """
    return BrokenRule(SafetyRule.TAKING_OFF, "the drone is taking off") if is_taking_off(tick.flight_state) else None


def _require_no_landing(tick: TickContext) -> BrokenRule | None:
    """No landing may be under way: a hover or a move would end it.

    Returns the broken rule with its message, or None if it isn't broken.
    """
    return BrokenRule(SafetyRule.LANDING, "the drone is landing") if is_landing(tick.flight_state) else None


def _require_no_landing_but_a_finished_hover(tick: TickContext) -> BrokenRule | None:
    """For a landing approach: it may follow the landing's hover once that's done. A second approach could climb back
    up.

    Returns the broken rule with its message, or None if it isn't broken.
    """
    if get_phase_end_reason_this_tick(tick) is PhaseEndReason.LANDING_HOVER_DONE:
        return None
    return _require_no_landing(tick)


def _require_no_initial_climb(tick: TickContext) -> BrokenRule | None:
    """For a landing approach: in the bad-flow zone the drone goes down level, not by a high-level move.

    Returns the broken rule with its message, or None if it isn't broken.
    """
    if not is_in_initial_climb(tick.flight_state):
        return None
    return BrokenRule(SafetyRule.IN_INITIAL_CLIMB, "the drone is in the initial climb")


def _require_initial_climb(tick: TickContext) -> BrokenRule | None:
    """Returns the broken rule with its message, or None if it isn't broken."""
    if is_in_initial_climb(tick.flight_state):
        return None
    return BrokenRule(SafetyRule.NOT_IN_INITIAL_CLIMB, "the drone isn't in the initial climb")


def _require_climb_going_on(tick: TickContext) -> BrokenRule | None:
    """The initial climb must have no phase end reason: past one, going on up could leave the bad-flow zone without
    flow. Outside the initial climb, only `_require_initial_climb` is broken.

    Returns the broken rule with its message, or None if it isn't broken.
    """
    if not is_in_initial_climb(tick.flight_state) or get_phase_end_reason_this_tick(tick) is None:
        return None
    return BrokenRule(SafetyRule.CLIMB_OVER, "the initial climb is over")


def _require_climb_done(tick: TickContext) -> BrokenRule | None:
    """The initial climb must have ended at the final descent height with flow. Outside the initial climb, only
    `_require_initial_climb` is broken.

    Returns the broken rule with its message, or None if it isn't broken.
    """
    if not is_in_initial_climb(tick.flight_state):
        return None
    if get_phase_end_reason_this_tick(tick) is PhaseEndReason.CLIMB_DONE:
        return None
    return BrokenRule(SafetyRule.CLIMB_NOT_DONE, "the initial climb isn't done")


def _require_no_blind_descent(tick: TickContext) -> BrokenRule | None:
    """Another blind descent would start the final descent's time limit over, so the motors would stop later.

    Returns the broken rule with its message, or None if it isn't broken.
    """
    phase = tick.flight_state.phase
    if not isinstance(phase, FinalDescent) or phase.is_level:
        return None
    return BrokenRule(SafetyRule.ALREADY_DESCENDING, "the drone is already in a descent without the down range")


def _require_no_finished_descent(tick: TickContext) -> BrokenRule | None:
    """Once touchdown is confirmed or the time limit is up, the motors must stop. Another descent would keep them
    running on the floor.

    Returns the broken rule with its message, or None if it isn't broken.
    """
    if not isinstance(tick.flight_state.phase, FinalDescent) or get_phase_end_reason_this_tick(tick) is None:
        return None
    return BrokenRule(SafetyRule.DESCENT_OVER, "the final descent is over")


def _require_touchdown(tick: TickContext) -> BrokenRule | None:
    """The motors may stop only on a drone that isn't possibly flying, or in a final descent that's over: touchdown is
    confirmed, or the time limit is up. The phase counts, not the latest movement: a descent whose send raised may never
    have started.

    Returns the broken rule with its message, or None if it isn't broken.
    """
    if not is_possibly_flying_this_tick(tick):
        return None
    if isinstance(tick.flight_state.phase, FinalDescent) and get_phase_end_reason_this_tick(tick) is not None:
        return None
    return BrokenRule(SafetyRule.TOUCHDOWN_NOT_CONFIRMED, "the drone is possibly flying, and no touchdown is confirmed")


def _require_target_in_flight_box(target: Vector3, tick: TickContext) -> BrokenRule | None:
    """A move's target must be finite and inside the flight box (ADR-0123).

    Returns the broken rule with its message, or None if neither is broken.
    """
    safety = tick.tuning.safety
    at = f"({target.x:.3f}, {target.y:.3f}, {target.z:.3f}) m"
    if not target.is_finite():
        return BrokenRule(SafetyRule.TARGET_NOT_FINITE, f"the move's target isn't finite: {at}")
    if safety.is_in_flight_box(target):
        return None
    return BrokenRule(
        SafetyRule.OUTSIDE_FLIGHT_BOX,
        f"the move's target is outside the flight box: {at}, must be within "
        f"x {safety.flight_box_min_x:g} to {safety.flight_box_max_x:g}, "
        f"y {safety.flight_box_min_y:g} to {safety.flight_box_max_y:g}, "
        f"height {safety.flight_box_min_height:g} to {safety.flight_box_max_height:g}",
    )


def _require_height_in_flight_box(height: float, tick: TickContext) -> BrokenRule | None:
    """A climb's height must be inside the flight box's height range. The x and y aren't checked: the climb goes up over
    the drone's own, and at the launch point the estimate may be a little outside the box.

    Returns the broken rule with its message, or None if it isn't broken.
    """
    safety = tick.tuning.safety
    if safety.is_in_flight_box_height_range(height):
        return None
    return BrokenRule(
        SafetyRule.OUTSIDE_FLIGHT_BOX,
        f"the height is outside the flight box: {height:.3f} m, must be within "
        f"{safety.flight_box_min_height:g} to {safety.flight_box_max_height:g}",
    )


def _require_steering_mode(_tick: TickContext) -> BrokenRule:
    """Steering mode must have a speed envelope. TODO: it has none yet (backlog #211).

    Always returns the broken rule with its message.
    """
    message = "steering mode waits for its speed envelope (backlog #211)"
    return BrokenRule(SafetyRule.STEERING_MODE_UNAVAILABLE, message)


# The rules for the command in a hover or in a climb's or a landing's step. `get_climb_progress` and
# `get_next_landing_request` make commands that pass them: a refused step of the failsafe landing is an error. Each
# comparison is written so that NaN breaks the rule.


def _require_climb_speed(speed: float, tick: TickContext) -> BrokenRule | None:
    """The initial climb must go up, no faster than its tuning value.

    Returns the broken rule with its message, or None if it isn't broken.
    """
    fastest = tick.tuning.take_off_and_landing.initial_climb_speed
    if 0.0 < speed <= fastest:
        return None
    return BrokenRule(
        SafetyRule.WRONG_CLIMB_SPEED, f"the climb goes up at {speed:g} m/s, must be above 0 and at most {fastest:g}"
    )


def _require_level_descent_speed(setpoint: LevelSetpoint, tick: TickContext) -> BrokenRule | None:
    """A level descent must go down at exactly `final_descent_speed`: the final descent's time limit counts on it.

    Returns the broken rule with its message, or None if it isn't broken.
    """
    speed = tick.tuning.take_off_and_landing.final_descent_speed
    if setpoint.vertical_speed == -speed:
        return None
    return BrokenRule(
        SafetyRule.WRONG_DESCENT_SPEED, f"the descent goes at {setpoint.vertical_speed:g} m/s, must be {-speed:g}"
    )


def _require_blind_descent_speed(descent: HighLevelDescent, tick: TickContext) -> BrokenRule | None:
    """As `_require_level_descent_speed`, for a descent given as a distance and a duration.

    Returns the broken rule with its message, or None if it isn't broken.
    """
    speed = tick.tuning.take_off_and_landing.final_descent_speed
    if math.isclose(descent.distance, speed * descent.duration):
        return None
    return BrokenRule(
        SafetyRule.WRONG_DESCENT_SPEED,
        f"the descent goes {descent.distance:.2f} m down in {descent.duration:.2f} s, must be at {speed:g} m/s",
    )


def _require_blind_descent_until_time_limit(descent: HighLevelDescent, tick: TickContext) -> BrokenRule | None:
    """A blind descent must last until the final descent's time limit stops the motors, or the drone could hang in the
    air until then.

    Returns the broken rule with its message, or None if it isn't broken.
    """
    tuning = tick.tuning.take_off_and_landing
    highest = get_highest_down_distance(tick.flight_state, tick.snapshot.time, tuning)
    time_limit = compute_final_descent_time_limit(highest, tuning)
    if time_limit <= descent.duration < math.inf:
        return None
    return BrokenRule(
        SafetyRule.BLIND_DESCENT_TOO_SHORT,
        f"the descent takes {descent.duration:.2f} s, must be at least the time limit, {time_limit:.2f} s, and finite",
    )


def _require_hover(move: RelativeHighLevelMove, tick: TickContext) -> BrokenRule | None:
    """A hover must go nowhere, and last at least as long as the drone takes to settle.

    Returns the broken rule with its message, or None if it isn't broken.
    """
    shortest = tick.tuning.take_off_and_landing.hover_settle_duration
    if move.offset == Vector3.ZERO and shortest <= move.duration < math.inf:
        return None
    offset = move.offset
    return BrokenRule(
        SafetyRule.NOT_A_HOVER,
        f"the hover moves by ({offset.x:.3f}, {offset.y:.3f}, {offset.z:.3f}) m in {move.duration:g} s, must stay in "
        f"place for at least {shortest:g} s",
    )


def _require_short_landing_hover(move: RelativeHighLevelMove, tick: TickContext) -> BrokenRule | None:
    """The hover before a landing must not last longer than the drone takes to settle: the failsafe landing waits for
    it. An infinite one breaks `_require_hover` instead.

    Returns the broken rule with its message, or None if it isn't broken.
    """
    longest = tick.tuning.take_off_and_landing.hover_settle_duration
    if not math.isfinite(move.duration) or move.duration <= longest or math.isclose(move.duration, longest):
        return None
    return BrokenRule(
        SafetyRule.LANDING_STEP_TOO_LONG,
        f"the hover before the landing takes {move.duration:g} s, must take at most {longest:g} s",
    )


def _require_short_landing_approach(
    move: HighLevelMove | RelativeHighLevelMove, tick: TickContext
) -> BrokenRule | None:
    """A landing approach must average at least its tuning value, or take the shortest duration: the failsafe landing
    waits for it. An infinite one breaks `_require_landing_approach_speed` instead.

    Returns the broken rule with its message, or None if it isn't broken.
    """
    offset = _compute_move_offset(move, tick)
    if isinstance(offset, BrokenRule):
        return offset
    if not math.isfinite(move.duration):
        return None
    tuning = tick.tuning.take_off_and_landing
    speed, shortest = tuning.landing_approach_speed, tuning.min_move_duration
    distance, shortest_distance = abs(offset.z), speed * move.duration
    is_fast_enough = distance >= shortest_distance or math.isclose(distance, shortest_distance)
    if is_fast_enough or move.duration <= shortest:
        return None
    return BrokenRule(
        SafetyRule.LANDING_STEP_TOO_LONG,
        f"the landing approach goes {distance:.2f} m in {move.duration:g} s, must be at least {speed:g} m/s or take at "
        f"most {shortest:g} s",
    )


def _compute_move_offset(move: HighLevelMove | RelativeHighLevelMove, tick: TickContext) -> Vector3 | BrokenRule:
    """How far the move goes from where the drone is, or the broken rule when that isn't known or isn't finite. A stale
    estimate counts, since the failsafe landing goes straight down from one."""
    if isinstance(move, RelativeHighLevelMove):
        offset = move.offset
    else:
        estimate = tick.snapshot.position_estimate
        if estimate is None:
            return BrokenRule(SafetyRule.UNUSABLE_POSITION_ESTIMATE, "no position estimate yet")
        if not estimate.value.is_finite():
            return BrokenRule(SafetyRule.UNUSABLE_POSITION_ESTIMATE, "the position estimate isn't finite")
        offset = move.position - estimate.value
    if not offset.is_finite():
        return BrokenRule(SafetyRule.TARGET_NOT_FINITE, "the move's target isn't finite")
    return offset


def _require_known_move_offset(move: HighLevelMove | RelativeHighLevelMove, tick: TickContext) -> BrokenRule | None:
    """A move to a point needs a finite point and a known position. A move by an offset needs only a finite offset.
    Without them, every rule that needs the offset gives this same answer.

    Returns the broken rule with its message, or None if it isn't broken.
    """
    offset = _compute_move_offset(move, tick)
    return offset if isinstance(offset, BrokenRule) else None


def _require_no_sideways_move(move: HighLevelMove | RelativeHighLevelMove, tick: TickContext) -> BrokenRule | None:
    """A climb's or a landing's move must go straight up or down.

    Returns the broken rule with its message, or None if it isn't broken.
    """
    offset = _compute_move_offset(move, tick)
    if isinstance(offset, BrokenRule):
        return offset
    if offset.x == 0.0 and offset.y == 0.0:
        return None
    return BrokenRule(SafetyRule.MOVES_SIDEWAYS, f"the move goes ({offset.x:.3f}, {offset.y:.3f}) m sideways")


def _require_no_move_up(move: HighLevelMove | RelativeHighLevelMove, tick: TickContext) -> BrokenRule | None:
    """A landing approach must never go up.

    Returns the broken rule with its message, or None if it isn't broken.
    """
    offset = _compute_move_offset(move, tick)
    if isinstance(offset, BrokenRule):
        return offset
    if offset.z <= 0.0:
        return None
    return BrokenRule(SafetyRule.LANDING_GOES_UP, f"the landing approach goes {offset.z:.3f} m up")


def _require_take_off_height_speed(move: HighLevelMove | RelativeHighLevelMove, tick: TickContext) -> BrokenRule | None:
    """The climb to the take-off height must be no faster than its tuning value.

    Returns the broken rule with its message, or None if it isn't broken.
    """
    return _require_move_speed(move, tick.tuning.take_off_and_landing.take_off_height_speed, tick)


def _require_landing_approach_speed(
    move: HighLevelMove | RelativeHighLevelMove, tick: TickContext
) -> BrokenRule | None:
    """The landing approach must be no faster than its tuning value.

    Returns the broken rule with its message, or None if it isn't broken.
    """
    return _require_move_speed(move, tick.tuning.take_off_and_landing.landing_approach_speed, tick)


def _require_move_speed(
    move: HighLevelMove | RelativeHighLevelMove, fastest: float, tick: TickContext
) -> BrokenRule | None:
    """A move must average at most `fastest` meters per second up or down, and never take less than the
    shortest duration.

    Returns the broken rule with its message, or None if it isn't broken.
    """
    offset = _compute_move_offset(move, tick)
    if isinstance(offset, BrokenRule):
        return offset
    distance, longest_distance = abs(offset.z), fastest * move.duration
    shortest = tick.tuning.take_off_and_landing.min_move_duration
    is_slow_enough = distance <= longest_distance or math.isclose(distance, longest_distance)
    if is_slow_enough and shortest <= move.duration < math.inf:
        return None
    return BrokenRule(
        SafetyRule.MOVE_TOO_FAST,
        f"the move goes {distance:.2f} m in {move.duration:g} s, must be at most {fastest:g} m/s and take at least "
        f"{shortest:g} s",
    )


def _require_landing_step_after_flight_end(
    request: CommandRequest, flight_end_reason: FlightEndReason | None
) -> BrokenRule | None:
    """After the flight end, only a step of a landing or the motor stop is approved. A new request is refused
    unless it's in `LandingRequest`.

    Returns the broken rule with its message, or None if it isn't broken.
    """
    if flight_end_reason is None or isinstance(request, LandingRequest):
        return None
    return BrokenRule(SafetyRule.FLIGHT_OVER, f"the flight is over: {flight_end_reason.value}")


# --- Rule lists (ADR-0124) ------------------------------------------------

_PRE_CHECK_RULES: tuple[_Rule, ...] = (
    _require_position_estimate,
    _require_drone_status,
    _require_down_range,
    _require_battery_voltage,
    _require_no_low_battery,
    _require_no_crash,
    _require_no_tumble,
)
"""The safety pre-check on every tick."""

_IN_FLIGHT_PRE_CHECK_RULES: tuple[_Rule, ...] = (
    _require_velocity_uncertainty,
    _require_flow_in_flight,
)
"""Added in flight, outside the initial climb."""

# A refusal gives every rule the tick breaks, so the order here decides only the order they're reported in.

_ARM_RULES: tuple[_Rule, ...] = (_require_not_flying,)

_TAKE_OFF_RULES: tuple[_Rule, ...] = (
    _require_armed,
    _require_not_flying,
    _require_battery_voltage,
    _require_take_off_battery,
    _require_on_the_floor,
    _require_velocity_uncertainty,
    _require_velocity_estimate,
    _require_still_estimate,
    _require_estimate_at_the_reset_point,
)

_RESET_ESTIMATE_RULES: tuple[_Rule, ...] = (
    _require_not_flying,
    _require_on_the_floor,
)

_MOVE_TO_RULES: tuple[_Rule, ...] = (
    _require_position_estimate,  # the move's duration comes from it
    _require_flying,
    _require_no_take_off,
    _require_no_landing,
)

_HOVER_RULES: tuple[_Rule, ...] = (_require_flying, _require_no_take_off, _require_no_landing)

_CLIMB_LEVEL_RULES: tuple[_Rule, ...] = (_require_initial_climb, _require_climb_going_on)

_CLIMB_TO_RULES: tuple[_Rule, ...] = (_require_initial_climb, _require_climb_done)

_HOVER_BEFORE_LANDING_RULES: tuple[_Rule, ...] = _HOVER_RULES
"""It starts a landing, so it's refused during one: a landing can't hover again and again."""

_APPROACH_FLOOR_RULES: tuple[_Rule, ...] = (
    _require_flying,
    _require_no_initial_climb,
    _require_no_landing_but_a_finished_hover,
)
"""Approved during the high-level climb: a landing may cut that short."""

_DESCEND_LEVEL_RULES: tuple[_Rule, ...] = (_require_flying, _require_no_finished_descent)

_DESCEND_BLIND_RULES: tuple[_Rule, ...] = (_require_flying, _require_no_blind_descent, _require_no_finished_descent)

_STOP_MOTORS_RULES: tuple[_Rule, ...] = (_require_touchdown,)


def _get_broken_rules(rules: tuple[_Rule, ...], tick: TickContext) -> tuple[BrokenRule, ...]:
    """Every rule the tick breaks, each once, in the list's order."""
    broken_rules: dict[SafetyRule, BrokenRule] = {}
    for rule in rules:
        broken_rule = rule(tick)
        if broken_rule is not None:
            broken_rules.setdefault(broken_rule.rule, broken_rule)
    return tuple(broken_rules.values())


def get_pre_check_failures(tick: TickContext) -> tuple[BrokenRule, ...]:
    """The safety pre-check (ADR-0025): the rules that say it isn't safe to fly on this tick's snapshot.

    None broken means it passed. Ages count from the snapshot's time (ADR-0046).
    """
    rules = _PRE_CHECK_RULES
    # Only in flight: a drone that landed in the dark has no flow, and a failed pre-check ends the flight for good.
    # By "possibly flying", not the drone status, which says flying for 2 s after the motors stop.
    # The initial climb checks the flow itself, at its end (ADR-0054, ADR-0060, ADR-0077).
    if is_possibly_flying_this_tick(tick) and not is_in_initial_climb(tick.flight_state):
        rules = _PRE_CHECK_RULES + _IN_FLIGHT_PRE_CHECK_RULES
    return _get_broken_rules(rules, tick)


def judge(request: CommandRequest, tick: TickContext, flight_end_reason: FlightEndReason | None) -> Verdict:
    """Approve or refuse a command request (ADR-0030, ADR-0124): the command it asks for with the phase
    it belongs to, or every broken rule.

    `flight_end_reason`: why the flight is over, or None while it isn't. It isn't in the tick context because it can be
    set on this same tick. A behavior's request is judged only on a tick that passed the safety pre-check: the rules
    leave some stale values to it.
    """
    flight_over_rule = _require_landing_step_after_flight_end(request, flight_end_reason)
    broken_rules = _get_broken_rules(_get_rules_for(request), tick)
    if flight_over_rule is not None:
        broken_rules = (flight_over_rule, *broken_rules)
    return Refused(broken_rules) if broken_rules else make_approved_command(request, tick)


def judge_requests(requests: tuple[CommandRequest, ...], tick: TickContext) -> Attempt:
    """Judge everything a behavior asks for on one tick: each request alone, then beside the others. The flight isn't
    over yet, since a behavior only decides until then."""
    judged = tuple(JudgedRequest(request, judge(request, tick, flight_end_reason=None)) for request in requests)
    if any(isinstance(request, TakeOffRequest) for request in requests):
        judged = tuple(_refuse_estimate_reset_with_take_off(judged_request) for judged_request in judged)
    return Attempt(judged)


def _refuse_estimate_reset_with_take_off(judged: JudgedRequest) -> JudgedRequest:
    """Refuse an estimate reset that's asked for on the same tick as a take-off: the position estimate would jump while
    the drone lifts off (ADR-0132). Any other request keeps its verdict."""
    if not isinstance(judged.request, ResetEstimateRequest):
        return judged
    broken_rules = judged.verdict.broken_rules if isinstance(judged.verdict, Refused) else ()
    taking_off = BrokenRule(SafetyRule.TAKING_OFF, "a take-off is asked for on the same tick")
    return JudgedRequest(judged.request, Refused((*broken_rules, taking_off)))


def is_run_ending_in_a_take_off(requests: tuple[CommandRequest, ...], is_behavior_done: bool) -> bool:
    """Whether a behavior is done on the tick it asks for a take-off: the run would end with the drone in the air. It's
    the behavior's bug, not something to refuse, so the tick plan makes it an error."""
    return is_behavior_done and any(isinstance(request, TakeOffRequest) for request in requests)


def _get_climb_move_rules(move: HighLevelMove | RelativeHighLevelMove) -> tuple[_Rule, ...]:
    """The rules for the move of a climb to the take-off height. It goes down if the estimate reads above that height.
    Without a position estimate it's a hover."""
    if isinstance(move, RelativeHighLevelMove):
        return (partial(_require_hover, move),)
    return (
        partial(_require_height_in_flight_box, move.position.z),
        partial(_require_known_move_offset, move),
        partial(_require_no_sideways_move, move),
        partial(_require_take_off_height_speed, move),
    )


def _get_rules_for(request: CommandRequest) -> tuple[_Rule, ...]:
    """The rules a request is judged by. A value in the request itself is checked last. Pyright reports a request
    without a case."""
    match request:
        case ArmRequest():
            return _ARM_RULES
        case TakeOffRequest():
            return (
                *_TAKE_OFF_RULES,
                partial(_require_height_in_flight_box, request.height),
                partial(_require_climb_speed, request.command.vertical_speed),
            )
        case ClimbLevelRequest():
            return (*_CLIMB_LEVEL_RULES, partial(_require_climb_speed, request.command.vertical_speed))
        case ClimbToRequest():
            return (*_CLIMB_TO_RULES, *_get_climb_move_rules(request.command))
        case HoverBeforeLandingRequest():
            return (
                *_HOVER_BEFORE_LANDING_RULES,
                partial(_require_hover, request.command),
                partial(_require_short_landing_hover, request.command),
            )
        case ApproachFloorRequest():
            return (
                *_APPROACH_FLOOR_RULES,
                partial(_require_known_move_offset, request.command),
                partial(_require_no_sideways_move, request.command),
                partial(_require_landing_approach_speed, request.command),
                partial(_require_short_landing_approach, request.command),
                partial(_require_no_move_up, request.command),
            )
        case DescendLevelRequest():
            return (*_DESCEND_LEVEL_RULES, partial(_require_level_descent_speed, request.command))
        case DescendBlindRequest():
            return (
                *_DESCEND_BLIND_RULES,
                partial(_require_blind_descent_speed, request.command),
                partial(_require_blind_descent_until_time_limit, request.command),
            )
        case StopMotorsRequest():
            return _STOP_MOTORS_RULES
        case HoverRequest():
            return (*_HOVER_RULES, partial(_require_hover, request.command))
        case MoveToRequest():
            return (*_MOVE_TO_RULES, partial(_require_target_in_flight_box, request.position))
        case ResetEstimateRequest():
            return _RESET_ESTIMATE_RULES
        case SetVelocityRequest():
            return (_require_steering_mode,)
        case ChirpRequest() | ToneRequest() | SilenceRequest():
            return ()  # nothing in the buzzer path moves the drone (ADR-0053)
