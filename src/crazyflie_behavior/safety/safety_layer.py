"""The safety layer (ADR-0030).

Each tick, the tick step calls it in this order (ADR-0025):

1. `pre_check`: the safety pre-check on the tick's snapshot. If it fails, it
   sets the flight end: the failsafe lands the drone and the flight is over.
2. `request`: behaviors' command requests, each judged at once. An approved
   request fills its command slot: movement or buzzer.
3. `send`: each slot's command goes to the drone.

The tick step also sets the flight end, for a stop request or a behavior done
while the drone may be flying (ADR-0083).

The pre-check and the judging are plain functions of the snapshot and the
limits. Only the SafetyLayer holds state: what it sends, the flight end, and which warnings it
has already given.
"""

import logging
import math
from dataclasses import dataclass
from enum import Enum
from typing import ClassVar, NamedTuple

from crazyflie_behavior.drone.interface import DroneInterface, ReadingLimits
from crazyflie_behavior.safety.requests import (
    Arm,
    BuzzerRequest,
    Chirp,
    CommandRequest,
    Hover,
    Land,
    MovementRequest,
    MoveTo,
    ResetEstimate,
    SetVelocity,
    Silence,
    TakeOff,
    Tone,
    Verdict,
)
from crazyflie_behavior.snapshot import RangeStatus, Snapshot, Stamped
from crazyflie_behavior.tuning import TuningGroup, make_overridable_field

logger = logging.getLogger(__name__)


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
    position estimate may be (ADR-0054). Its speed limit is the reading limits' `floor_max_speed` (ADR-0060)."""
    velocity_uncertainty_limit_per_meter: float = 0.1
    """Meters per second, per meter of height: the in-flight check's velocity uncertainty limit grows with
    height from the reading limits' `flow_velocity_uncertainty` up to a cap (ADR-0064)."""
    max_velocity_uncertainty_limit: float = 0.1
    """Meters per second: that cap."""
    # Move-to mode's pace and flight box (ADR-0123, ADR-0126). Not used yet: `MoveTo` is still refused (#30).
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
    """+y is to the drone's left at launch, so the default box is the square to the left of a corner launch."""
    flight_box_min_height: float = make_overridable_field(0.4, lowest=0.3, highest=0.5, unit="m")
    flight_box_max_height: float = make_overridable_field(1.0, lowest=0.6, highest=1.5, unit="m")

    @property
    def take_off_battery_voltage(self) -> float:
        """Volts. The take-off limit: a take-off is refused below this, so the sag doesn't fail the safety
        pre-check at once."""
        return self.low_battery_voltage + self.battery_sag_voltage


class _CheckedValue(NamedTuple):
    """A snapshot value whose freshness is checked, by the safety pre-check or by `judge` for a take-off."""

    name: str
    stamped: Stamped[object] | None
    stale_after: float
    """Seconds."""


def _make_checked_values(
    snapshot: Snapshot, safety: SafetyTuning, reading_limits: ReadingLimits
) -> list[_CheckedValue]:
    stale_after = reading_limits.stale_after
    return [
        _CheckedValue("position estimate", snapshot.position_estimate, stale_after),
        _CheckedValue("drone status", snapshot.drone_status, stale_after),
        _CheckedValue("down range", snapshot.range_readings.down, stale_after),
        _CheckedValue("battery voltage", snapshot.battery_voltage, safety.battery_stale_after),
    ]


def _was_previous_battery_reading_low(previous: Stamped[float] | None, safety: SafetyTuning) -> bool:
    """For the low-battery limit's two readings in a row (ADR-0069). Missing or not finite counts as low,
    so the latest reading decides alone."""
    return previous is None or not math.isfinite(previous.value) or previous.value < safety.low_battery_voltage


def get_safety_pre_check_failures(snapshot: Snapshot, safety: SafetyTuning, reading_limits: ReadingLimits) -> list[str]:
    """The safety pre-check (ADR-0025): why it isn't safe to fly on this snapshot.

    An empty list means it passed. Ages count from the snapshot's time (ADR-0046).
    """
    now = snapshot.time
    failures = [
        failure
        for failure in [
            _get_missing_or_stale_failure(checked, now)
            for checked in _make_checked_values(snapshot, safety, reading_limits)
        ]
        if failure is not None
    ]
    # A value that isn't finite (NaN or infinite) counts as missing (ADR-0030).
    position = snapshot.position_estimate
    if position is not None and not position.value.is_finite():
        p = position.value
        failures.append(f"position estimate isn't finite: ({p.x:.2f}, {p.y:.2f}, {p.z:.2f}) m")
    down = snapshot.range_readings.down
    if down is not None and down.value.distance is not None and not math.isfinite(down.value.distance):
        failures.append(f"down range distance isn't finite: {down.value.distance} m")  # ADR-0110
    battery = snapshot.battery_voltage
    if battery is not None and not math.isfinite(battery.value):
        failures.append(f"battery voltage isn't finite: {battery.value} V")
    elif (
        battery is not None
        and battery.value < safety.low_battery_voltage
        and _was_previous_battery_reading_low(snapshot.previous_battery_voltage, safety)
    ):
        failures.append(f"battery at {battery.value:.2f} V (land below {safety.low_battery_voltage:.2f} V)")
    status = snapshot.drone_status
    if status is not None and status.value.is_crashed:
        failures.append("the drone reports a crash")
    if status is not None and status.value.is_tumbled:
        failures.append("the drone reports it has tumbled")
    # Only in flight: on the floor a failed pre-check would end every round at a dark hiding spot.
    # By "may be flying", not the drone status, which says flying for 2 s after the motors stop.
    # The initial climb checks the flow itself, at its end (ADR-0054, ADR-0060, ADR-0077).
    if snapshot.may_be_flying and not snapshot.is_in_initial_climb:
        failure = _get_velocity_uncertainty_failure(snapshot, safety, reading_limits)
        if failure is not None:
            failures.append(failure)
    return failures


def _get_velocity_uncertainty_failure(
    snapshot: Snapshot, safety: SafetyTuning, reading_limits: ReadingLimits
) -> str | None:
    uncertainty = snapshot.velocity_uncertainty
    staleness_failure = _get_missing_or_stale_failure(
        _CheckedValue("velocity uncertainty", uncertainty, reading_limits.stale_after), snapshot.time
    )
    if staleness_failure is not None or uncertainty is None:
        return staleness_failure
    # Not finite counts as missing (ADR-0110): -inf would pass the limit below.
    if not math.isfinite(uncertainty.value):
        return f"velocity uncertainty isn't finite: {uncertainty.value} m/s"
    height = _get_known_height(snapshot, reading_limits)
    limit = compute_in_flight_velocity_uncertainty_limit(height, safety, reading_limits)
    if not uncertainty.value < limit:
        at_height = "an unknown height" if height is None else f"{height:.2f} m"
        return (
            f"velocity uncertainty {uncertainty.value:.3f} m/s in flight, "
            f"must be under {limit:g} at {at_height}: no flow"
        )
    return None


def compute_in_flight_velocity_uncertainty_limit(
    height: float | None, safety: SafetyTuning, reading_limits: ReadingLimits
) -> float:
    """Meters per second: in flight, the velocity uncertainty must be under this at `height` meters (ADR-0064).

    An unknown height (None, or not finite) gets the strictest limit.
    """
    if height is None or not math.isfinite(height):
        return reading_limits.flow_velocity_uncertainty
    limit_at_height = safety.velocity_uncertainty_limit_per_meter * height
    return min(safety.max_velocity_uncertainty_limit, max(reading_limits.flow_velocity_uncertainty, limit_at_height))


def _get_known_height(snapshot: Snapshot, reading_limits: ReadingLimits) -> float | None:
    """Meters: the position estimate's height, or None if it's missing, stale or not finite."""
    position = snapshot.position_estimate
    staleness_failure = _get_missing_or_stale_failure(
        _CheckedValue("position estimate", position, reading_limits.stale_after), snapshot.time
    )
    if position is None or staleness_failure is not None or not math.isfinite(position.value.z):
        return None
    return position.value.z


def _get_missing_or_stale_failure(checked: _CheckedValue, now: float) -> str | None:
    if checked.stamped is None:
        return f"no {checked.name} yet"
    if checked.stamped.is_stale(now, checked.stale_after):
        age = checked.stamped.compute_age(now)
        return f"{checked.name} is {age:.2f} s old (stale after {checked.stale_after:g} s)"
    return None


def judge(
    command_request: CommandRequest, snapshot: Snapshot, safety: SafetyTuning, reading_limits: ReadingLimits
) -> Verdict:
    """Approve or refuse a behavior's command request (ADR-0030, ADR-0039, ADR-0051, ADR-0053).

    Arm is judged on the drone status, and take off on the drone status, the
    take-off limit, whether the drone is on the floor, and the estimate
    (ADR-0054). An estimate reset only on the floor. Hover and land are always
    approved, and the adapter decides whether to act on them. Buzzer requests
    are always approved. TODO: `SetVelocity` and `MoveTo` are refused until
    the speed envelope exists (backlog #30).
    """
    # The drone status lags: it says "not flying" just after a take-off, and
    # "flying" for a while after the motors stop. Only the adapter, which
    # knows what it sent, can tell whether the drone may be flying.
    if isinstance(command_request, Hover | Land):
        return Verdict.approved()
    # Nothing in the buzzer path moves the drone (ADR-0053).
    if isinstance(command_request, Chirp | Tone | Silence):
        return Verdict.approved()
    status = snapshot.drone_status
    if status is None:
        return Verdict.refused("no drone status yet")
    match command_request:
        case Arm():
            if status.value.is_flying:
                return Verdict.refused("the drone is already flying")
            return Verdict.approved()
        case TakeOff():
            if not status.value.is_armed:
                return Verdict.refused("the drone isn't armed")
            if status.value.is_flying:
                return Verdict.refused("the drone is already flying")
            battery_verdict = _judge_take_off_battery(snapshot, safety)
            if not battery_verdict.is_approved:
                return battery_verdict
            floor_refusal = _judge_on_the_floor(snapshot, reading_limits)
            if floor_refusal is not None:
                return floor_refusal
            return _judge_take_off_estimate(snapshot, safety, reading_limits)
        case ResetEstimate():
            if status.value.is_flying:
                return Verdict.refused("an estimate reset is never sent in flight")
            return _judge_on_the_floor(snapshot, reading_limits) or Verdict.approved()
        case SetVelocity() | MoveTo():
            # TODO: refused until the speed envelope exists (backlog #30).
            return Verdict.refused("steering mode and fast mode wait for the speed envelope (backlog #30)")


def _judge_take_off_battery(snapshot: Snapshot, safety: SafetyTuning) -> Verdict:
    # Judged here, on a reading from before the motors spin, and not in the
    # pre-check by drone status: the status still says "not flying" just after
    # a take-off, so the pre-check would hold the voltage, sag included, to the
    # take-off limit and land every flight (ADR-0051).
    battery = snapshot.battery_voltage
    if battery is None:
        return Verdict.refused("no battery voltage yet")
    # A value that isn't finite counts as missing (ADR-0030).
    if not math.isfinite(battery.value):
        return Verdict.refused(f"battery voltage isn't finite: {battery.value} V")
    take_off_battery_voltage = safety.take_off_battery_voltage
    if battery.value < take_off_battery_voltage:
        return Verdict.refused(f"battery at {battery.value:.2f} V (take off from {take_off_battery_voltage:.2f} V)")
    return Verdict.approved()


def _judge_on_the_floor(snapshot: Snapshot, reading_limits: ReadingLimits) -> Verdict | None:
    """A refusal unless the down range reads the floor, else None (ADR-0054)."""
    down = snapshot.range_readings.down
    if down is None or down.value.status is not RangeStatus.DISTANCE or down.value.distance is None:
        return Verdict.refused("the down range doesn't read the floor: no distance")
    # False for NaN too, so a distance that isn't finite doesn't read the floor (ADR-0110).
    touchdown_down_range = reading_limits.touchdown_down_range
    if not down.value.distance <= touchdown_down_range:
        return Verdict.refused(
            f"the down range doesn't read the floor: {down.value.distance:.3f} m (floor up to {touchdown_down_range:g})"
        )
    return None


def _judge_take_off_estimate(snapshot: Snapshot, safety: SafetyTuning, reading_limits: ReadingLimits) -> Verdict:
    """Approved only with a fresh, finite velocity uncertainty and velocity estimate (ADR-0101, ADR-0110).

    With flow arriving, the position and velocity estimates must also show the drone still, at the reset
    point (ADR-0054). Without flow, the take-off goes ahead: the initial climb checks the flow at the final
    descent height (ADR-0077).
    """
    uncertainty = snapshot.velocity_uncertainty
    if uncertainty is None:
        return Verdict.refused("no velocity uncertainty yet")
    stale_after = reading_limits.stale_after
    staleness_failure = _get_missing_or_stale_failure(
        _CheckedValue("velocity uncertainty", uncertainty, stale_after), snapshot.time
    )
    if staleness_failure is not None:
        return Verdict.refused(staleness_failure)
    # Not finite counts as missing (ADR-0110): +inf would pass as no flow, -inf as flow.
    if not math.isfinite(uncertainty.value):
        return Verdict.refused(f"velocity uncertainty isn't finite: {uncertainty.value} m/s")
    # The safety pre-check doesn't check the velocity estimate, which can go stale while the position
    # estimate stays fresh (ADR-0101).
    velocity = snapshot.velocity_estimate
    if velocity is None:
        return Verdict.refused("no velocity estimate yet")
    staleness_failure = _get_missing_or_stale_failure(
        _CheckedValue("velocity estimate", velocity, stale_after), snapshot.time
    )
    if staleness_failure is not None:
        return Verdict.refused(staleness_failure)
    if not velocity.value.is_finite():
        v = velocity.value
        return Verdict.refused(f"velocity estimate isn't finite: ({v.x:.2f}, {v.y:.2f}, {v.z:.2f}) m/s")
    if uncertainty.value >= reading_limits.flow_velocity_uncertainty:
        return Verdict.approved()  # no flow: nothing to check the estimate against
    position = snapshot.position_estimate
    if position is None:
        return Verdict.refused("no position estimate yet")
    speed = math.hypot(velocity.value.x, velocity.value.y)
    # The comparisons are false for NaN too.
    floor_max_speed = reading_limits.floor_max_speed
    if not speed < floor_max_speed:
        return Verdict.refused(
            f"the estimate is moving on the floor: {speed:.3f} m/s, must be under {floor_max_speed:g}"
        )
    distance = math.hypot(position.value.x, position.value.y)
    max_distance = safety.take_off_max_distance_from_reset_point
    if not distance <= max_distance:
        return Verdict.refused(
            f"the estimate is {distance:.3f} m from the reset point, "
            f"must be within {max_distance:g}: request an estimate reset"
        )
    return Verdict.approved()


class _CommandSlot[T: CommandRequest]:
    """One command slot (ADR-0025): the request to send at the end of this tick."""

    def __init__(self, name: str) -> None:
        self._name = name
        self._request: T | None = None
        self._replaced_this_tick = False
        self._replaced_last_tick = False

    @property
    def name(self) -> str:
        return self._name

    def fill(self, request: T) -> T | None:
        """Hold `request` for this tick. One already held is replaced, with a warning once per streak (ADR-0020).

        Returns the request it replaced, if any.
        """
        replaced = self._request
        self._request = request
        if replaced is None:
            return None
        logger.debug("%s replaces %s in the %s slot", request, replaced, self._name)
        if not (self._replaced_this_tick or self._replaced_last_tick):
            logger.warning(
                "Two %s requests in one tick: %s replaces %s. "
                "Warned once per streak; every replacement is logged at debug level.",
                self._name,
                request,
                replaced,
            )
        self._replaced_this_tick = True
        return replaced

    def take(self) -> T | None:
        """The request to send this tick, if any. Empties the slot for the next tick."""
        request = self._request
        self._request = None
        self._replaced_last_tick = self._replaced_this_tick
        self._replaced_this_tick = False
        return request


class FlightEndReason(Enum):
    """Why this run's flight is over (ADR-0083). Each value ends the sentence "The flight is over: ..."."""

    PRE_CHECK_FAILED = "the safety pre-check failed"
    STOP_REQUEST = "a stop request"
    BEHAVIOR_DONE_IN_FLIGHT = "the behavior was done while the drone may be flying"


@dataclass(frozen=True, slots=True)
class ReplacedRequest:
    """A command request that a later one replaced in its command slot, in the same tick (ADR-0025)."""

    slot: str
    """The command slot's name: movement or buzzer."""
    replaced: CommandRequest
    replaced_by: CommandRequest


@dataclass(frozen=True, slots=True)
class SafetyEvents:
    """The safety layer's events in one tick, for its recording (glossary: Recording event; ADR-0087, ADR-0088)."""

    pre_check_failures: tuple[str, ...]
    """Why the safety pre-check failed. Empty when it passed or didn't run, as after the flight end."""
    replaced_requests: tuple[ReplacedRequest, ...]


class SafetyLayer:
    """The only code outside the drone package that sends commands to the drone, apart from the kill switch
    (ADR-0013) and fault drones, which only pass them on (ADR-0112). The drone package's take-off and landing
    update sends setpoints of its own (ADR-0055).

    Once the flight end is set, the flight is over: it never resumes, and every
    later request is refused (ADR-0083).
    """

    def __init__(self, drone: DroneInterface, *, safety: SafetyTuning, reading_limits: ReadingLimits) -> None:
        """`reading_limits` is the same object the adapter has (ADR-0115)."""
        self._drone = drone
        self._safety = safety
        self._reading_limits = reading_limits
        self._snapshot: Snapshot | None = None
        """This tick's snapshot: requests are judged against it."""
        self._movement_slot = _CommandSlot[MovementRequest]("movement")
        self._buzzer_slot = _CommandSlot[BuzzerRequest]("buzzer")
        self._is_estimate_reset_requested = False
        """An approved estimate reset waits for the end of the tick. It has no slot (ADR-0054)."""
        self._pre_check_has_failed = False
        self._flight_end_reason: FlightEndReason | None = None
        self._pre_check_failures: tuple[str, ...] = ()
        self._replaced_requests: list[ReplacedRequest] = []

    @property
    def events_this_tick(self) -> SafetyEvents:
        """This tick's events, from its safety pre-check on: still there after `send()` (ADR-0088)."""
        return SafetyEvents(self._pre_check_failures, tuple(self._replaced_requests))

    @property
    def pre_check_has_failed(self) -> bool:
        """Whether the safety pre-check has failed. Only the pre-check sets it, so a stop request never counts."""
        return self._pre_check_has_failed

    @property
    def flight_end_reason(self) -> FlightEndReason | None:
        """Why the flight is over, or None while it isn't (ADR-0083)."""
        return self._flight_end_reason

    def end_flight(self, flight_end_reason: FlightEndReason) -> None:
        """Set the flight end, for a stop request or a behavior done in flight: land, then refuse every request.

        The first flight end stays for the rest of the run (ADR-0083).
        """
        if flight_end_reason is FlightEndReason.PRE_CHECK_FAILED:
            # So a failed pre-check is never recorded without `pre_check_has_failed`.
            raise ValueError("Only the safety pre-check sets the flight end for a failed pre-check")
        if self._flight_end_reason is not None:
            return
        self._set_flight_end(flight_end_reason)
        level = logging.INFO if flight_end_reason is FlightEndReason.STOP_REQUEST else logging.WARNING
        logger.log(level, "The flight is over: %s. Landing.", flight_end_reason.value)

    def pre_check(self, snapshot: Snapshot) -> bool:
        """Run the safety pre-check on this tick's snapshot. Returns whether behaviors may run.

        Never once the flight end is set. On the first failure it sets the
        flight end, so the failsafe takes the movement slot: land, whatever the
        drone status says. The adapter decides whether the drone may be flying,
        which the status alone can't tell (ADR-0039). It also keeps the snapshot
        to judge this tick's requests on, and starts the tick's events empty.
        """
        self._snapshot = snapshot
        # Each tick starts here, so this tick's events start empty.
        self._pre_check_failures = ()
        self._replaced_requests = []
        if self._flight_end_reason is not None:
            return False
        failures = get_safety_pre_check_failures(snapshot, self._safety, self._reading_limits)
        if not failures:
            return True
        self._pre_check_failures = tuple(failures)
        self._pre_check_has_failed = True
        self._set_flight_end(FlightEndReason.PRE_CHECK_FAILED)
        logger.warning("Safety pre-check failed: %s. Landing.", "; ".join(failures))
        return False

    def request(self, command_request: CommandRequest) -> Verdict:
        """Judge a behavior's command request at once (ADR-0025).

        An approved request fills its command slot, movement or buzzer. A later
        one in the same slot and tick replaces it, with a warning once per streak (ADR-0020).
        An approved estimate reset has no slot: it's sent after the slots' commands (ADR-0054).
        """
        if self._flight_end_reason is not None:
            verdict = Verdict.refused(f"the flight is over: {self._flight_end_reason.value}")
        elif self._snapshot is None:
            verdict = Verdict.refused("no safety pre-check yet")
        else:
            verdict = judge(command_request, self._snapshot, self._safety, self._reading_limits)
        if not verdict.is_approved:
            logger.debug("Refused %s: %s", command_request, verdict.reason)
        elif isinstance(command_request, ResetEstimate):
            self._is_estimate_reset_requested = True
        elif isinstance(command_request, Chirp | Tone | Silence):
            self._fill(self._buzzer_slot, command_request)
        else:
            self._fill(self._movement_slot, command_request)
        return verdict

    def send(self) -> None:
        """Send each command slot's command, if any, then empty the slots for the next tick.

        Movement first, then buzzer, then an approved estimate reset (ADR-0054).
        TODO: the LED slot comes later (ADR-0025).
        """
        movement = self._movement_slot.take()
        buzzer = self._buzzer_slot.take()
        is_estimate_reset_requested = self._is_estimate_reset_requested
        self._is_estimate_reset_requested = False
        if movement is not None:
            self._send_movement(movement)
        if buzzer is not None:
            self._send_buzzer(buzzer)
        if is_estimate_reset_requested:
            logger.info("Sending %s", ResetEstimate())
            self._drone.reset_estimate()

    def _set_flight_end(self, flight_end_reason: FlightEndReason) -> None:
        """Ends the flight for `flight_end_reason`: a failed safety pre-check, a stop request, or a behavior done
        while the drone may be flying. A land takes the movement slot (ADR-0030, ADR-0083)."""
        self._flight_end_reason = flight_end_reason
        self._fill(self._movement_slot, Land())

    def _fill[T: CommandRequest](self, slot: _CommandSlot[T], command_request: T) -> None:
        """Fill a command slot, keeping any request it replaces for this tick's events."""
        replaced = slot.fill(command_request)
        if replaced is not None:
            self._replaced_requests.append(ReplacedRequest(slot.name, replaced, command_request))

    def _send_movement(self, command: MovementRequest) -> None:
        logger.info("Sending %s", command)
        match command:
            case Arm():
                self._drone.arm()
            case TakeOff(height=height):
                self._drone.take_off(height)
            case Hover():
                self._drone.hover()
            case Land():
                self._drone.land()
            case SetVelocity() | MoveTo():
                # judge() never approves these: a bug if it ever happens.
                raise RuntimeError(f"{command} reached the movement slot before the speed envelope")

    def _send_buzzer(self, command: BuzzerRequest) -> None:
        logger.info("Sending %s", command)
        match command:
            case Chirp():
                self._drone.chirp()
            case Tone(pitch=pitch):
                self._drone.play_tone(pitch)
            case Silence():
                self._drone.silence()
