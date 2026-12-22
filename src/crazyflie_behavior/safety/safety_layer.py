"""The safety layer (ADR-0030).

Each tick, the tick step calls it in this order (ADR-0025):

1. `pre_check`: the safety pre-check on the tick's snapshot. If it fails, it
   sets the flight end: the failsafe lands the drone and the flight is over.
2. `request`: behaviors' command requests, each judged at once. An approved
   request fills its command slot: movement or buzzer.
3. `send`: each slot's command goes to the drone.

The tick step also sets the flight end, for a stop request or a behavior done
while the drone may be flying (ADR-0083).

What's safe is decided in `rules.py`, by functions that only decide (ADR-0130).
Acting on their answers happens here, and only here: the command slots, the
sends, the flight end and the log lines.
"""

import logging
from dataclasses import dataclass
from enum import Enum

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
from crazyflie_behavior.safety.rules import SafetyTuning, get_safety_pre_check_failures, judge
from crazyflie_behavior.snapshot import Snapshot

logger = logging.getLogger(__name__)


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

        After the flight end they may not, and the snapshot isn't checked again.
        The first failure sets the flight end, so the failsafe takes the movement
        slot: land, whatever the drone status says. The adapter decides whether
        the drone may be flying, which the status alone can't tell (ADR-0039).
        Every call keeps the snapshot to judge this tick's requests on, and
        starts the tick's events empty.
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
