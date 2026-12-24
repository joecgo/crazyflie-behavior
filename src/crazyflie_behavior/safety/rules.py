"""The safety rules (ADR-0124, ADR-0130): whether a snapshot is safe to fly on, and whether a command request is
approved.

Everything here only decides, from the snapshot and the limits it's given. Nothing sends a command, logs, waits or
keeps state: `safety_layer.py` acts on the answers.
"""

import math
from collections.abc import Callable
from dataclasses import dataclass
from typing import ClassVar, NamedTuple

from crazyflie_behavior.drone.interface import ReadingLimits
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
from crazyflie_behavior.snapshot import (
    DroneStatus,
    RangeReading,
    RangeStatus,
    Snapshot,
    Stamped,
    TelemetryValue,
    is_value_usable,
)
from crazyflie_behavior.tuning import TuningGroup, make_overridable_field


@dataclass(frozen=True, slots=True)
class SafetyTuning(TuningGroup):
    """The safety layer's limits (ADR-0115). The ones it shares with the adapters are in `ReadingLimits`."""

    NAME: ClassVar[str] = "safety"

    battery_stale_after: float = 3.0
    """Seconds. The battery voltage streams once a second. Every other value's age limit is the reading
    limits' `stale_after` (ADR-0081)."""
    # Battery limits (ADR-0051).
    low_battery_voltage: float = 3.2
    """Volts. The low-battery limit: the safety pre-check fails when two readings in a row are below it (ADR-0069)."""
    battery_sag_voltage: float = 0.42
    """Volts. The sag value the take-off limit allows for."""
    take_off_max_distance_from_reset_point: float = 0.05
    """Meters: on a take-off request with flow arriving, how far from the reset point (0, 0) the horizontal
    position estimate may be (ADR-0054). How fast the estimate may be moving then is in the reading limits:
    `floor_max_speed` (ADR-0060)."""
    velocity_uncertainty_limit_per_meter: float = 0.1
    """Meters per second, per meter of height: in flight, the velocity uncertainty must be under this times the
    height, kept between the reading limits' `flow_velocity_uncertainty` and the cap below (ADR-0064)."""
    max_velocity_uncertainty_limit: float = 0.1
    """Meters per second: the cap on the in-flight velocity uncertainty limit (ADR-0064)."""
    # Move-to mode's pace and flight box (ADR-0123, ADR-0126). TODO: not used yet, `MoveTo` is still refused (#30).
    move_max_average_speed: float = make_overridable_field(0.5, lowest=0.1, highest=0.5, unit="m/s")
    """Meters per second: a move's distance divided by its duration never exceeds this, so a long move can't be
    planned over a short time. It says nothing about the speed at any moment inside the move; the firmware's
    velocity cap limits that, on each axis, and this is never above it (ADR-0126)."""
    flight_box_min_x: float = make_overridable_field(0.0, lowest=-3.0, highest=0.0, unit="m")
    """The flight box, in meters in the estimate's frame, whose origin is the launch point (ADR-0054). Each
    x and y range keeps the launch point inside the box; the height range starts above the floor it launches from."""
    flight_box_max_x: float = make_overridable_field(2.0, lowest=0.5, highest=3.0, unit="m")
    flight_box_min_y: float = make_overridable_field(0.0, lowest=-3.0, highest=0.0, unit="m")
    flight_box_max_y: float = make_overridable_field(2.0, lowest=0.5, highest=3.0, unit="m")
    """+y is to the drone's left at launch, so the default box is the square ahead and left of the launch point."""
    flight_box_min_height: float = make_overridable_field(0.4, lowest=0.3, highest=0.5, unit="m")
    flight_box_max_height: float = make_overridable_field(1.0, lowest=0.6, highest=1.5, unit="m")

    @property
    def take_off_battery_voltage(self) -> float:
        """Volts. The take-off limit: a take-off is refused below this, so the sag doesn't fail the safety
        pre-check at once."""
        return self.low_battery_voltage + self.battery_sag_voltage


# --- Safety rules (ADR-0124) ----------------------------------------------
# A rule is a small function: the snapshot and the limits in; why the snapshot breaks the rule, or None, out. It
# stores nothing, and its answer doesn't depend on the rules before it.
#
# The pre-check reports every broken rule. A missing value is reported once, by the rule that requires it: with no
# drone status, `_require_drone_status` returns a message, but `_require_no_crash` and `_require_no_tumble` don't.
# The one exception is a missing height: `_require_flow_in_flight` still checks the flow then, against the lowest
# limit (ADR-0064), and can return a message too.
# A request is judged only on a snapshot that passed the pre-check, so its rules don't check again that the drone
# status, the down range and the position estimate are fresh.


class _Limits(NamedTuple):
    """The limits every rule gets."""

    safety: SafetyTuning
    reading: ReadingLimits


type _Rule = Callable[[Snapshot, _Limits], str | None]


def _get_unusable_message(
    name: str, stamped: Stamped[TelemetryValue] | None, snapshot: Snapshot, stale_after: float, *, unit: str = ""
) -> str | None:
    """Why no rule can decide on this value: it's missing, stale or not finite (ADR-0110). None if it's usable."""
    if is_value_usable(stamped, snapshot.time, stale_after):
        return None
    # `is_value_usable` has decided: every path from here returns a message. A drone status is always finite, so it
    # never gets to the `match`; pyright wants its case.
    if stamped is None:
        return f"no {name} yet"
    if stamped.is_stale(snapshot.time, stale_after):
        return f"{name} is {stamped.compute_age(snapshot.time):.2f} s old (stale after {stale_after:g} s)"
    match stamped.value:
        case RangeReading(distance=distance):
            return f"{name} distance isn't finite: {distance} {unit}"
        case float() | int() | DroneStatus() as value:
            return f"{name} isn't finite: {value} {unit}"
        case vector:
            return f"{name} isn't finite: ({vector.x:.2f}, {vector.y:.2f}, {vector.z:.2f}) {unit}"


def _require_position_estimate(snapshot: Snapshot, limits: _Limits) -> str | None:
    """Returns a message saying why this rule is broken, or None if it isn't."""
    return _get_unusable_message(
        "position estimate", snapshot.position_estimate, snapshot, limits.reading.stale_after, unit="m"
    )


def _require_velocity_estimate(snapshot: Snapshot, limits: _Limits) -> str | None:
    """For a take-off only: the safety pre-check doesn't check the velocity estimate, which can go stale while the
    position estimate stays fresh (ADR-0101).

    Returns a message saying why this rule is broken, or None if it isn't.
    """
    return _get_unusable_message(
        "velocity estimate", snapshot.velocity_estimate, snapshot, limits.reading.stale_after, unit="m/s"
    )


def _require_velocity_uncertainty(snapshot: Snapshot, limits: _Limits) -> str | None:
    """Not finite counts as missing (ADR-0110). A take-off would otherwise read +inf as no flow, and -inf as flow.

    Returns a message saying why this rule is broken, or None if it isn't.
    """
    return _get_unusable_message(
        "velocity uncertainty", snapshot.velocity_uncertainty, snapshot, limits.reading.stale_after, unit="m/s"
    )


def _require_down_range(snapshot: Snapshot, limits: _Limits) -> str | None:
    """The latest down range reading must have arrived and be fresh. An out-of-range or invalid one passes: only
    `_require_on_the_floor` needs a distance.

    Returns a message saying why this rule is broken, or None if it isn't.
    """
    return _get_unusable_message(
        "down range", snapshot.range_readings.down, snapshot, limits.reading.stale_after, unit="m"
    )


def _require_drone_status(snapshot: Snapshot, limits: _Limits) -> str | None:
    """Returns a message saying why this rule is broken, or None if it isn't."""
    return _get_unusable_message("drone status", snapshot.drone_status, snapshot, limits.reading.stale_after)


def _require_battery_voltage(snapshot: Snapshot, limits: _Limits) -> str | None:
    """Returns a message saying why this rule is broken, or None if it isn't."""
    return _get_unusable_message(
        "battery voltage", snapshot.battery_voltage, snapshot, limits.safety.battery_stale_after, unit="V"
    )


def _require_no_low_battery(snapshot: Snapshot, limits: _Limits) -> str | None:
    """Two readings in a row below the low-battery limit break it (ADR-0069).

    Returns a message saying why this rule is broken, or None if it isn't.
    """
    battery = snapshot.battery_voltage
    limit = limits.safety.low_battery_voltage
    if (
        is_value_usable(battery, snapshot.time, limits.safety.battery_stale_after)
        and battery.value < limit
        and _was_previous_battery_reading_low(snapshot.previous_battery_voltage, limits.safety)
    ):
        return f"battery at {battery.value:.2f} V (land below {limit:.2f} V)"
    return None


def _was_previous_battery_reading_low(previous: Stamped[float] | None, safety: SafetyTuning) -> bool:
    """Missing or not finite counts as low, so the latest reading decides alone (ADR-0069). The previous reading's age
    isn't checked."""
    return previous is None or not math.isfinite(previous.value) or previous.value < safety.low_battery_voltage


def _require_no_crash(snapshot: Snapshot, limits: _Limits) -> str | None:
    """Returns a message saying why this rule is broken, or None if it isn't."""
    status = snapshot.drone_status
    return "the drone reports a crash" if status is not None and status.value.is_crashed else None


def _require_no_tumble(snapshot: Snapshot, limits: _Limits) -> str | None:
    """Returns a message saying why this rule is broken, or None if it isn't."""
    status = snapshot.drone_status
    return "the drone reports it has tumbled" if status is not None and status.value.is_tumbled else None


def _require_flow_in_flight(snapshot: Snapshot, limits: _Limits) -> str | None:
    """The velocity uncertainty must be under its limit at this height, or under the lowest limit if the height isn't
    known (ADR-0064).

    Returns a message saying why this rule is broken, or None if it isn't.
    """
    uncertainty = snapshot.velocity_uncertainty
    if not is_value_usable(uncertainty, snapshot.time, limits.reading.stale_after):
        return None
    height = _get_known_height(snapshot, limits)
    limit = compute_in_flight_velocity_uncertainty_limit(height, limits.safety, limits.reading)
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


def _get_known_height(snapshot: Snapshot, limits: _Limits) -> float | None:
    """Meters: the position estimate's height, or None if the estimate isn't usable."""
    position = snapshot.position_estimate
    return position.value.z if is_value_usable(position, snapshot.time, limits.reading.stale_after) else None


def _require_not_flying(snapshot: Snapshot, limits: _Limits) -> str | None:
    """Returns a message saying why this rule is broken, or None if it isn't."""
    status = snapshot.drone_status
    if status is None:
        return _require_drone_status(snapshot, limits)
    return "the drone is already flying" if status.value.is_flying else None


def _require_no_reset_in_flight(snapshot: Snapshot, limits: _Limits) -> str | None:
    """Returns a message saying why this rule is broken, or None if it isn't."""
    status = snapshot.drone_status
    if status is None:
        return _require_drone_status(snapshot, limits)
    return "an estimate reset is never sent in flight" if status.value.is_flying else None


def _require_armed(snapshot: Snapshot, limits: _Limits) -> str | None:
    """Returns a message saying why this rule is broken, or None if it isn't."""
    status = snapshot.drone_status
    if status is None:
        return _require_drone_status(snapshot, limits)
    return None if status.value.is_armed else "the drone isn't armed"


def _require_take_off_battery(snapshot: Snapshot, limits: _Limits) -> str | None:
    """At or above the take-off limit (ADR-0051). Checked on a take-off request, before the motors cause any sag.

    Returns a message saying why this rule is broken, or None if it isn't.
    """
    # The pre-check doesn't check this limit on the floor too: just after a take-off the drone status still says "not
    # flying" but the voltage already sags, so every flight would fail the pre-check and land.
    battery = snapshot.battery_voltage
    if battery is None:
        return _require_battery_voltage(snapshot, limits)
    limit = limits.safety.take_off_battery_voltage
    if battery.value >= limit:
        return None
    return f"battery at {battery.value:.2f} V (take off from {limit:.2f} V)"


def _require_on_the_floor(snapshot: Snapshot, limits: _Limits) -> str | None:
    """The down range must read the floor (ADR-0054).

    Returns a message saying why this rule is broken, or None if it isn't.
    """
    down = snapshot.range_readings.down
    if down is None or down.value.status is not RangeStatus.DISTANCE or down.value.distance is None:
        return "the down range doesn't read the floor: no distance"
    # False for NaN too, so a distance that isn't finite doesn't read the floor (ADR-0110).
    limit = limits.reading.touchdown_down_range
    if down.value.distance <= limit:
        return None
    return f"the down range doesn't read the floor: {down.value.distance:.3f} m (floor up to {limit:g})"


def _is_without_flow(snapshot: Snapshot, limits: _Limits) -> bool:
    """Whether a take-off starts without flow. The two rules below look for wrong flow, so then they don't apply. The
    take-off goes ahead, and the initial climb checks the flow at the final descent height (ADR-0054, ADR-0077)."""
    uncertainty = snapshot.velocity_uncertainty
    return uncertainty is not None and uncertainty.value >= limits.reading.flow_velocity_uncertainty


def _require_still_estimate(snapshot: Snapshot, limits: _Limits) -> str | None:
    """With flow arriving, the estimated horizontal speed must be a still drone's: under `floor_max_speed` (ADR-0054,
    ADR-0060).

    Returns a message saying why this rule is broken, or None if it isn't.
    """
    if _is_without_flow(snapshot, limits):
        return None
    velocity = snapshot.velocity_estimate
    if velocity is None:
        return _require_velocity_estimate(snapshot, limits)
    speed = math.hypot(velocity.value.x, velocity.value.y)
    limit = limits.reading.floor_max_speed
    if speed < limit:  # false for NaN too
        return None
    return f"the estimate is moving on the floor: {speed:.3f} m/s, must be under {limit:g}"


def _require_estimate_at_the_reset_point(snapshot: Snapshot, limits: _Limits) -> str | None:
    """With flow arriving, the position estimate must show the drone at the reset point (ADR-0054).

    Returns a message saying why this rule is broken, or None if it isn't.
    """
    if _is_without_flow(snapshot, limits):
        return None
    position = snapshot.position_estimate
    if position is None:
        return _require_position_estimate(snapshot, limits)
    distance = math.hypot(position.value.x, position.value.y)
    limit = limits.safety.take_off_max_distance_from_reset_point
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


def _get_broken_rule_messages(rules: tuple[_Rule, ...], snapshot: Snapshot, limits: _Limits) -> list[str]:
    """Why each broken rule is broken, in the list's order."""
    messages = [rule(snapshot, limits) for rule in rules]
    return [message for message in messages if message is not None]


def get_safety_pre_check_failures(snapshot: Snapshot, safety: SafetyTuning, reading_limits: ReadingLimits) -> list[str]:
    """The safety pre-check (ADR-0025): why it isn't safe to fly on this snapshot.

    An empty list means it passed. Ages count from the snapshot's time (ADR-0046).
    """
    rules = _PRE_CHECK_RULES
    # Only in flight: a drone that landed in the dark has no flow, and a failed pre-check ends the flight for good.
    # By "may be flying", not the drone status, which says flying for 2 s after the motors stop.
    # The initial climb checks the flow itself, at its end (ADR-0054, ADR-0060, ADR-0077).
    if snapshot.may_be_flying and not snapshot.is_in_initial_climb:
        rules = _PRE_CHECK_RULES + _IN_FLIGHT_PRE_CHECK_RULES
    return _get_broken_rule_messages(rules, snapshot, _Limits(safety, reading_limits))


def judge(
    command_request: CommandRequest, snapshot: Snapshot, safety: SafetyTuning, reading_limits: ReadingLimits
) -> Verdict:
    """Approve or refuse a behavior's command request by its rule list (ADR-0030, ADR-0124). Only for a snapshot
    that passed the safety pre-check: the rules here leave some stale values to it.

    Hover and land are always approved, and the adapter decides whether to act on them (ADR-0039). Buzzer requests
    are always approved. TODO: `SetVelocity` and `MoveTo` are refused until their control modes have a speed
    envelope (backlog #211 and #30).
    """
    match command_request:
        case Hover() | Land():
            # The drone status lags: it says "not flying" just after a take-off, and
            # "flying" for a while after the motors stop. Only the adapter, which
            # knows what it sent, can tell whether the drone may be flying.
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
    messages = _get_broken_rule_messages(rules, snapshot, _Limits(safety, reading_limits))
    return Verdict.refused(messages[0]) if messages else Verdict.approved()
