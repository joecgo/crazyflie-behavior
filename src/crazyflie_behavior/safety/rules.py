"""The safety rules (ADR-0124, ADR-0130): whether a snapshot is safe to fly on, and whether a command request is
approved.

Everything here only decides, from the tick context it's given. Nothing sends a command, logs, waits or
keeps state: `safety_layer.py` acts on the answers.
"""

import math
from collections.abc import Callable

from crazyflie_behavior.flight_state import is_in_initial_climb
from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.reading_limits import ReadingLimits
from crazyflie_behavior.safety.limits import SafetyTuning
from crazyflie_behavior.safety.requests import (
    Arm,
    Chirp,
    CommandRequest,
    Hover,
    Land,
    MoveTo,
    ResetEstimate,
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

# --- Safety rules (ADR-0124) ----------------------------------------------
# A rule is a small function: the tick context in; why the tick breaks the rule, or None, out. It
# stores nothing, and its answer doesn't depend on the rules before it.
#
# The pre-check reports every broken rule. A missing value is reported once, by the rule that requires it: with no
# drone status, `_require_drone_status` returns a message, but `_require_no_crash` and `_require_no_tumble` don't.
# The one exception is a missing height: `_require_flow_in_flight` still checks the flow then, against the lowest
# limit (ADR-0064), and can return a message too.
# A request is judged only on a snapshot that passed the pre-check, so its rules don't check again that the drone
# status, the down range and the position estimate are fresh.


type _Rule = Callable[[TickContext], str | None]


def _get_unusable_message(
    name: str, stamped: Stamped[TelemetryValue] | None, time: float, stale_after: float, *, unit: str = ""
) -> str | None:
    """Why no rule can decide on this value: it's missing, stale or not finite (ADR-0110). None if it's usable."""
    match get_unusable_reason(stamped, time, stale_after):
        case None:
            return None
        case Missing():
            return f"no {name} yet"
        case Stale(age=age):
            return f"{name} is {age:.2f} s old (stale after {stale_after:g} s)"
        case NotFinite(value=RangeReading(distance=distance)):
            return f"{name} distance isn't finite: {distance} {unit}"
        case NotFinite(value=Vector3(x=x, y=y, z=z)):
            return f"{name} isn't finite: ({x:.2f}, {y:.2f}, {z:.2f}) {unit}"
        case NotFinite(value=value):
            return f"{name} isn't finite: {value} {unit}"


def _require_position_estimate(tick: TickContext) -> str | None:
    """Returns a message saying why this rule is broken, or None if it isn't."""
    return _get_unusable_message(
        "position estimate",
        tick.snapshot.position_estimate,
        tick.snapshot.time,
        tick.tuning.reading_limits.stale_after,
        unit="m",
    )


def _require_velocity_estimate(tick: TickContext) -> str | None:
    """For a take-off only: the safety pre-check doesn't check the velocity estimate, which can go stale while the
    position estimate stays fresh (ADR-0101).

    Returns a message saying why this rule is broken, or None if it isn't.
    """
    return _get_unusable_message(
        "velocity estimate",
        tick.snapshot.velocity_estimate,
        tick.snapshot.time,
        tick.tuning.reading_limits.stale_after,
        unit="m/s",
    )


def _require_velocity_uncertainty(tick: TickContext) -> str | None:
    """Not finite counts as missing (ADR-0110). A take-off would otherwise read +inf as no flow, and -inf as flow.

    Returns a message saying why this rule is broken, or None if it isn't.
    """
    return _get_unusable_message(
        "velocity uncertainty",
        tick.snapshot.velocity_uncertainty,
        tick.snapshot.time,
        tick.tuning.reading_limits.stale_after,
        unit="m/s",
    )


def _require_down_range(tick: TickContext) -> str | None:
    """The latest down range reading must have arrived and be fresh. An out-of-range or invalid one passes: only
    `_require_on_the_floor` needs a distance.

    Returns a message saying why this rule is broken, or None if it isn't.
    """
    return _get_unusable_message(
        "down range",
        tick.snapshot.range_readings.down,
        tick.snapshot.time,
        tick.tuning.reading_limits.stale_after,
        unit="m",
    )


def _require_drone_status(tick: TickContext) -> str | None:
    """Returns a message saying why this rule is broken, or None if it isn't."""
    return _get_unusable_message(
        "drone status", tick.snapshot.drone_status, tick.snapshot.time, tick.tuning.reading_limits.stale_after
    )


def _require_battery_voltage(tick: TickContext) -> str | None:
    """Returns a message saying why this rule is broken, or None if it isn't."""
    return _get_unusable_message(
        "battery voltage",
        tick.snapshot.battery_voltage,
        tick.snapshot.time,
        tick.tuning.safety.battery_stale_after,
        unit="V",
    )


def _require_no_low_battery(tick: TickContext) -> str | None:
    """Two readings in a row below the low-battery limit break it (ADR-0069).

    Returns a message saying why this rule is broken, or None if it isn't.
    """
    battery = tick.snapshot.battery_voltage
    limit = tick.tuning.safety.low_battery_voltage
    if (
        is_value_usable(battery, tick.snapshot.time, tick.tuning.safety.battery_stale_after)
        and battery.value < limit
        and _was_previous_battery_reading_low(tick.snapshot.previous_battery_voltage, tick.tuning.safety)
    ):
        return f"battery at {battery.value:.2f} V (land below {limit:.2f} V)"
    return None


def _was_previous_battery_reading_low(previous: Stamped[float] | None, safety: SafetyTuning) -> bool:
    """Missing or not finite counts as low, so the latest reading decides alone (ADR-0069). The previous reading's age
    isn't checked."""
    return previous is None or not math.isfinite(previous.value) or previous.value < safety.low_battery_voltage


def _require_no_crash(tick: TickContext) -> str | None:
    """Returns a message saying why this rule is broken, or None if it isn't."""
    status = tick.snapshot.drone_status
    return "the drone reports a crash" if status is not None and status.value.is_crashed else None


def _require_no_tumble(tick: TickContext) -> str | None:
    """Returns a message saying why this rule is broken, or None if it isn't."""
    status = tick.snapshot.drone_status
    return "the drone reports it has tumbled" if status is not None and status.value.is_tumbled else None


def _require_flow_in_flight(tick: TickContext) -> str | None:
    """The velocity uncertainty must be under its limit at this height, or under the lowest limit if the height isn't
    known (ADR-0064).

    Returns a message saying why this rule is broken, or None if it isn't.
    """
    uncertainty = tick.snapshot.velocity_uncertainty
    if not is_value_usable(uncertainty, tick.snapshot.time, tick.tuning.reading_limits.stale_after):
        return None
    height = _get_known_height(tick)
    limit = compute_in_flight_velocity_uncertainty_limit(height, tick.tuning.safety, tick.tuning.reading_limits)
    if uncertainty.value < limit:
        return None
    at_height = "an unknown height" if height is None else f"{height:.2f} m"
    return (
        f"velocity uncertainty {uncertainty.value:.3f} m/s in flight, must be under {limit:g} at {at_height}: no flow"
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


def _require_not_flying(tick: TickContext) -> str | None:
    """The drone status must say the drone isn't flying. This rule doesn't use "possibly flying", which is false
    before our code starts a flight, even if the drone is in the air.

    Returns a message saying why this rule is broken, or None if it isn't.
    """
    status = tick.snapshot.drone_status
    if status is None:
        return _require_drone_status(tick)
    return "the drone is already flying" if status.value.is_flying else None


def _require_no_reset_in_flight(tick: TickContext) -> str | None:
    """The drone status must say the drone isn't flying. This rule doesn't use "possibly flying", which is false
    before our code starts a flight, even if the drone is in the air.

    Returns a message saying why this rule is broken, or None if it isn't.
    """
    status = tick.snapshot.drone_status
    if status is None:
        return _require_drone_status(tick)
    return "an estimate reset is never sent in flight" if status.value.is_flying else None


def _require_armed(tick: TickContext) -> str | None:
    """Returns a message saying why this rule is broken, or None if it isn't."""
    status = tick.snapshot.drone_status
    if status is None:
        return _require_drone_status(tick)
    return None if status.value.is_armed else "the drone isn't armed"


def _require_take_off_battery(tick: TickContext) -> str | None:
    """At or above the take-off limit (ADR-0051). Checked on a take-off request, before the motors cause any sag.

    Returns a message saying why this rule is broken, or None if it isn't.
    """
    # The pre-check doesn't check this limit on the floor too: just after a take-off the drone status still says "not
    # flying" but the voltage already sags, so every flight would fail the pre-check and land.
    battery = tick.snapshot.battery_voltage
    if battery is None:
        return _require_battery_voltage(tick)
    limit = tick.tuning.safety.take_off_battery_voltage
    if battery.value >= limit:
        return None
    return f"battery at {battery.value:.2f} V (take off from {limit:.2f} V)"


def _require_on_the_floor(tick: TickContext) -> str | None:
    """The down range must read the floor (ADR-0054).

    Returns a message saying why this rule is broken, or None if it isn't.
    """
    down = tick.snapshot.range_readings.down
    if down is None or down.value.status is not RangeStatus.DISTANCE or down.value.distance is None:
        return "the down range doesn't read the floor: no distance"
    # False for NaN too, so a distance that isn't finite doesn't read the floor (ADR-0110).
    limit = tick.tuning.reading_limits.touchdown_down_range
    if down.value.distance <= limit:
        return None
    return f"the down range doesn't read the floor: {down.value.distance:.3f} m (floor up to {limit:g})"


def _is_without_flow(tick: TickContext) -> bool:
    """Whether a take-off starts without flow. The two rules below look for wrong flow, so then they don't apply. The
    take-off goes ahead, and the initial climb checks the flow at the final descent height (ADR-0054, ADR-0077)."""
    uncertainty = tick.snapshot.velocity_uncertainty
    return uncertainty is not None and uncertainty.value >= tick.tuning.reading_limits.flow_velocity_uncertainty


def _require_still_estimate(tick: TickContext) -> str | None:
    """With flow arriving, the estimated horizontal speed must be a still drone's: under `floor_max_speed` (ADR-0054,
    ADR-0060).

    Returns a message saying why this rule is broken, or None if it isn't.
    """
    if _is_without_flow(tick):
        return None
    velocity = tick.snapshot.velocity_estimate
    if velocity is None:
        return _require_velocity_estimate(tick)
    speed = math.hypot(velocity.value.x, velocity.value.y)
    limit = tick.tuning.reading_limits.floor_max_speed
    if speed < limit:  # false for NaN too
        return None
    return f"the estimate is moving on the floor: {speed:.3f} m/s, must be under {limit:g}"


def _require_estimate_at_the_reset_point(tick: TickContext) -> str | None:
    """With flow arriving, the position estimate must show the drone at the reset point (ADR-0054).

    Returns a message saying why this rule is broken, or None if it isn't.
    """
    if _is_without_flow(tick):
        return None
    position = tick.snapshot.position_estimate
    if position is None:
        return _require_position_estimate(tick)
    distance = math.hypot(position.value.x, position.value.y)
    limit = tick.tuning.safety.take_off_max_distance_from_reset_point
    if distance <= limit:  # false for NaN too
        return None
    return f"the estimate is {distance:.3f} m from the reset point, must be within {limit:g}: request an estimate reset"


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

# A request is refused with the first rule the snapshot breaks, so the order here decides the message, never whether
# it's refused.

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
    _require_no_reset_in_flight,
    _require_on_the_floor,
)


def _get_broken_rule_messages(rules: tuple[_Rule, ...], tick: TickContext) -> list[str]:
    """Why each broken rule is broken, in the list's order."""
    messages = [rule(tick) for rule in rules]
    return [message for message in messages if message is not None]


def get_safety_pre_check_failures(tick: TickContext) -> list[str]:
    """The safety pre-check (ADR-0025): why it isn't safe to fly on this tick's snapshot.

    An empty list means it passed. Ages count from the snapshot's time (ADR-0046).
    """
    rules = _PRE_CHECK_RULES
    # Only in flight: a drone that landed in the dark has no flow, and a failed pre-check ends the flight for good.
    # By "possibly flying", not the drone status, which says flying for 2 s after the motors stop.
    # The initial climb checks the flow itself, at its end (ADR-0054, ADR-0060, ADR-0077).
    if is_possibly_flying_this_tick(tick) and not is_in_initial_climb(tick.flight_state):
        rules = _PRE_CHECK_RULES + _IN_FLIGHT_PRE_CHECK_RULES
    return _get_broken_rule_messages(rules, tick)


def judge(command_request: CommandRequest, tick: TickContext) -> Verdict:
    """Approve or refuse a behavior's command request by its rule list (ADR-0030, ADR-0124). Only for a tick
    that passed the safety pre-check: the rules here leave some stale values to it.

    Hover and land are always approved, and the adapter decides whether to act on them (ADR-0039). Buzzer requests
    are always approved. TODO: `SetVelocity` and `MoveTo` are refused until their control modes have a speed
    envelope (backlog #211 and #30).
    """
    match command_request:
        case Hover() | Land():
            # The drone status lags: it says "not flying" just after a take-off, and
            # "flying" for a while after the motors stop. So the adapter, which knows
            # what it sent, decides whether to act (ADR-0039).
            return Verdict.approved()
        case Chirp() | Tone() | Silence():
            # Nothing in the buzzer path moves the drone (ADR-0053).
            return Verdict.approved()
        case SetVelocity():
            # TODO: refused until steering mode has a speed envelope (backlog #211).
            return Verdict.refused("steering mode waits for its speed envelope (backlog #211)")
        case MoveTo():
            # TODO: refused until move-to mode has a speed envelope (backlog #30).
            return Verdict.refused("move-to mode waits for its speed envelope (backlog #30)")
        case Arm():
            rules = _ARM_RULES
        case TakeOff():
            rules = _TAKE_OFF_RULES
        case ResetEstimate():
            rules = _RESET_ESTIMATE_RULES
    messages = _get_broken_rule_messages(rules, tick)
    return Verdict.refused(messages[0]) if messages else Verdict.approved()
