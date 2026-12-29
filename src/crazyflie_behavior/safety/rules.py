"""The safety rules (ADR-0124, ADR-0130): whether a snapshot is safe to fly on, and whether a command request is
approved.

Everything here only decides, from the tick context it's given. Nothing sends a command, logs, waits or
keeps state: `safety_layer.py` acts on a failed pre-check, and the decision loop on each verdict.
"""

import math
from collections.abc import Callable

from crazyflie_behavior.flight_state import is_in_initial_climb, is_landing, is_taking_off
from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.reading_limits import ReadingLimits
from crazyflie_behavior.safety.limits import DecisionTuning, SafetyTuning
from crazyflie_behavior.safety.requests import (
    Approved,
    Arm,
    BrokenRule,
    Chirp,
    Clamped,
    CommandRequest,
    Hover,
    Land,
    MoveTo,
    Refused,
    ResetEstimate,
    SafetyRule,
    SetVelocity,
    Silence,
    TakeOff,
    Tone,
    Verdict,
)
from crazyflie_behavior.safety.tick_context import TickContext, is_possibly_flying_this_tick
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

MOVE_PEAK_SPEED_FACTOR = 2.5
"""A move's top speed may be up to this many times its average speed. From rest, the firmware's curve peaks at 2.19
times the average, so this leaves some room (ADR-0126)."""

# --- Safety rules (ADR-0124) ----------------------------------------------
# A rule is a small function: the tick context in; the broken rule with its message, or None, out. It stores nothing,
# and its answer doesn't depend on the rules before it.
#
# The pre-check and a refusal report every broken rule, each once. A rule that needs a value hands an unusable one to
# the rule that requires it, so the value is reported as unusable and not as something else too: a velocity estimate
# that isn't finite isn't also "moving". With no drone status, only `_require_drone_status` is broken, not
# `_require_no_crash` and `_require_no_tumble` too.
# A rule that still checks something without a usable value says so in its docstring.
# A request is judged only on a snapshot that passed the pre-check, so its rules don't check again that the drone
# status and the down range are fresh.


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
    """Two readings in a row below the low-battery limit break it (ADR-0069).

    Returns the broken rule with its message, or None if it isn't broken.
    """
    battery = tick.snapshot.battery_voltage
    limit = tick.tuning.safety.low_battery_voltage
    if (
        is_value_usable(battery, tick.snapshot.time, tick.tuning.safety.battery_stale_after)
        and battery.value < limit
        and _was_previous_battery_reading_low(tick.snapshot.previous_battery_voltage, tick.tuning.safety)
    ):
        return BrokenRule(SafetyRule.LOW_BATTERY, f"battery at {battery.value:.2f} V (land below {limit:.2f} V)")
    return None


def _was_previous_battery_reading_low(previous: Stamped[float] | None, safety: SafetyTuning) -> bool:
    """Missing or not finite counts as low, so the latest reading decides alone (ADR-0069). The previous reading's age
    isn't checked."""
    return previous is None or not math.isfinite(previous.value) or previous.value < safety.low_battery_voltage


def _require_no_crash(tick: TickContext) -> BrokenRule | None:
    """A stale status that says crashed still counts: a stale "yes" is no reason to think it's over.

    Returns the broken rule with its message, or None if it isn't broken.
    """
    status = tick.snapshot.drone_status
    if status is None or not status.value.is_crashed:
        return None
    return BrokenRule(SafetyRule.CRASHED, "the drone reports a crash")


def _require_no_tumble(tick: TickContext) -> BrokenRule | None:
    """A stale status that says tumbled still counts: a stale "yes" is no reason to think it's over.

    Returns the broken rule with its message, or None if it isn't broken.
    """
    status = tick.snapshot.drone_status
    if status is None or not status.value.is_tumbled:
        return None
    return BrokenRule(SafetyRule.TUMBLED, "the drone reports it has tumbled")


def _require_flow_in_flight(tick: TickContext) -> BrokenRule | None:
    """The velocity uncertainty must be under its limit at this height, or under the lowest limit if the height isn't
    known (ADR-0064).

    Returns the broken rule with its message, or None if it isn't broken.
    """
    uncertainty = tick.snapshot.velocity_uncertainty
    if not is_value_usable(uncertainty, tick.snapshot.time, tick.tuning.reading_limits.stale_after):
        return None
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
    """The drone status must say the drone isn't flying. This rule doesn't use "possibly flying", which is false
    before our code starts a flight, even if the drone is in the air.

    Returns the broken rule with its message, or None if it isn't broken.
    """
    status = tick.snapshot.drone_status
    if status is None:
        return _require_drone_status(tick)
    return BrokenRule(SafetyRule.ALREADY_FLYING, "the drone is already flying") if status.value.is_flying else None


def _require_armed(tick: TickContext) -> BrokenRule | None:
    """Returns the broken rule with its message, or None if it isn't broken."""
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
    """The down range must read the floor (ADR-0054).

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
    """The drone must be possibly flying: on the floor, a move would spin up an armed drone's motors. This rule doesn't
    use the drone status alone, which goes on saying flying for 2 s after the motors stop.

    Returns the broken rule with its message, or None if it isn't broken.
    """
    if is_possibly_flying_this_tick(tick):
        return None
    return BrokenRule(SafetyRule.NOT_FLYING, "the drone isn't flying")


def _require_no_take_off(tick: TickContext) -> BrokenRule | None:
    """No take-off may be under way: a move would cut it short.

    Returns the broken rule with its message, or None if it isn't broken.
    """
    return BrokenRule(SafetyRule.TAKING_OFF, "the drone is taking off") if is_taking_off(tick.flight_state) else None


def _require_no_landing(tick: TickContext) -> BrokenRule | None:
    """No landing may be under way: a move would end it. This also covers the tick of the touchdown, when the motors
    stop before the behavior runs, but the tick context still says landing.

    Returns the broken rule with its message, or None if it isn't broken.
    """
    return BrokenRule(SafetyRule.LANDING, "the drone is landing") if is_landing(tick.flight_state) else None


def _require_target_in_flight_box(target: Vector3, safety: SafetyTuning) -> BrokenRule | None:
    """A move's target must be finite and inside the flight box (ADR-0123).

    Returns the broken rule with its message, or None if neither is broken.
    """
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
"""A move's target has its own rules, in `_require_target_in_flight_box`."""


def _get_broken_rules(rules: tuple[_Rule, ...], tick: TickContext) -> tuple[BrokenRule, ...]:
    """Every rule the tick breaks, each once, in the list's order."""
    broken_rules: dict[SafetyRule, BrokenRule] = {}
    for rule in rules:
        broken_rule = rule(tick)
        if broken_rule is not None:
            broken_rules.setdefault(broken_rule.rule, broken_rule)
    return tuple(broken_rules.values())


def get_safety_pre_check_failures(tick: TickContext) -> tuple[BrokenRule, ...]:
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


def judge(command_request: CommandRequest, tick: TickContext) -> Verdict:
    """Approve or refuse a behavior's command request by its rule list (ADR-0030, ADR-0124). Only for a tick
    that passed the safety pre-check: the rules here leave some stale values to it.

    Hover and land are always approved, and the adapter decides whether to act on them (ADR-0039). Buzzer requests
    are always approved. A move that isn't refused is clamped: it gets its duration here (ADR-0126).
    TODO: `SetVelocity` is refused until steering mode has a speed envelope (backlog #211).
    """
    match command_request:
        case Hover() | Land():
            # The drone status lags: it says "not flying" just after a take-off, and
            # "flying" for a while after the motors stop. So the adapter, which knows
            # what it sent, decides whether to act (ADR-0039).
            return Approved()
        case Chirp() | Tone() | Silence():
            # Nothing in the buzzer path moves the drone (ADR-0053).
            return Approved()
        case SetVelocity():
            # TODO: refused until steering mode has a speed envelope (backlog #211).
            message = "steering mode waits for its speed envelope (backlog #211)"
            return Refused((BrokenRule(SafetyRule.STEERING_MODE_UNAVAILABLE, message),))
        case MoveTo():
            return _judge_move(command_request, tick)
        case Arm():
            rules = _ARM_RULES
        case TakeOff():
            rules = _TAKE_OFF_RULES
        case ResetEstimate():
            rules = _RESET_ESTIMATE_RULES
    broken_rules = _get_broken_rules(rules, tick)
    return Refused(broken_rules) if broken_rules else Approved()


def _judge_move(move: MoveTo, tick: TickContext) -> Verdict:
    """Refuse a move, or give it the duration it's sent with."""
    broken_rules = _get_broken_rules(_MOVE_TO_RULES, tick)
    broken_target_rule = _require_target_in_flight_box(move.position, tick.tuning.safety)
    if broken_target_rule is not None:
        broken_rules = (*broken_rules, broken_target_rule)
    position = tick.snapshot.position_estimate
    if broken_rules or position is None:  # a missing estimate has broken a rule above
        return Refused(broken_rules)
    return Clamped(MoveTo(move.position, _compute_move_duration(move, position.value, tick.tuning)))


def _compute_move_duration(move: MoveTo, start: Vector3, tuning: DecisionTuning) -> float:
    """Seconds: how long a move from `start` takes (ADR-0126). It's the shortest duration allowed for the distance, or
    the longer one the behavior asks for. One that's too short is clamped to the shortest, and one that isn't finite is
    ignored.
    """
    offset = move.position - start
    distance = math.hypot(offset.x, offset.y, offset.z)
    shortest = max(
        tuning.take_off_and_landing.min_move_duration,
        MOVE_PEAK_SPEED_FACTOR * distance / tuning.safety.move_max_average_speed,
    )
    # Not finite is checked first: Python's `max` can return NaN.
    if move.duration is None or not math.isfinite(move.duration):
        return shortest
    return max(shortest, move.duration)
