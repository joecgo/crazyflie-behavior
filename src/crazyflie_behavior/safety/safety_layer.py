"""The safety layer (ADR-0030).

Each tick, the tick step calls it in this order (ADR-0025):

1. `pre_check`: the safety pre-check on the tick's snapshot. If it fails, it
   sets the flight end: the failsafe lands the drone and the flight is over.
2. `send`: the approved command requests of the behavior's last attempt go to
   the drone. The decision loop has had each of them judged (ADR-0128).

The tick step also sets the flight end, for a stop request or a behavior done
while the drone is possibly flying (ADR-0083).

What's safe is decided in `rules.py`, by functions that only decide (ADR-0130).
The sends, the flight end and their log lines happen here, and only here. What
follows a refusal is up to the decision loop (ADR-0128).
"""

import logging
import math
from dataclasses import dataclass
from enum import Enum

from crazyflie_behavior.drone.interface import DroneInterface
from crazyflie_behavior.safety.requests import (
    Approved,
    Arm,
    BrokenRule,
    Chirp,
    Clamped,
    CommandRequest,
    Hover,
    JudgedRequest,
    Land,
    MoveTo,
    Refused,
    ResetEstimate,
    SetVelocity,
    Silence,
    TakeOff,
    Tone,
    format_broken_rules,
)
from crazyflie_behavior.safety.rules import get_safety_pre_check_failures
from crazyflie_behavior.safety.tick_context import TickContext

logger = logging.getLogger(__name__)


class FlightEndReason(Enum):
    """Why this run's flight is over (ADR-0083). Each value ends the sentence "The flight is over: ..."."""

    PRE_CHECK_FAILED = "the safety pre-check failed"
    STOP_REQUEST = "a stop request"
    BEHAVIOR_DONE_IN_FLIGHT = "the behavior was done while the drone was possibly flying"


@dataclass(frozen=True, slots=True)
class SafetyEvents:
    """The safety layer's events in one tick, for its recording (glossary: Recording event; ADR-0087, ADR-0088)."""

    pre_check_failures: tuple[BrokenRule, ...]
    """Why the safety pre-check failed. Empty when it passed or didn't run, as after the flight end."""


class SafetyLayer:
    """The only code outside the drone package that sends commands to the drone, apart from the kill switch
    (ADR-0013) and fault drones, which only pass them on (ADR-0112). The drone package's take-off and landing
    update sends setpoints of its own (ADR-0055).

    Once the flight end is set, the flight is over: it never resumes, and the
    behavior no longer runs (ADR-0083).
    """

    def __init__(self, drone: DroneInterface) -> None:
        self._drone = drone
        self._flight_end_reason: FlightEndReason | None = None
        self._is_landing_due = False
        """Whether the flight end's landing still has to be sent, by the next `send()`."""
        self._pre_check_failures: tuple[BrokenRule, ...] = ()
        """Set at most once in a run, since a failed pre-check ends the flight."""
        self._has_pre_check_failed_this_tick = False
        self._was_move_duration_finite = True
        """Whether the latest approved move asked for a finite duration, or for none. A streak of moves that didn't gets
        one warning."""

    @property
    def events_this_tick(self) -> SafetyEvents:
        """This tick's events, from its safety pre-check on: still there after `send()` (ADR-0088)."""
        failures_this_tick = self._pre_check_failures if self._has_pre_check_failed_this_tick else ()
        return SafetyEvents(failures_this_tick)

    @property
    def pre_check_failures(self) -> tuple[BrokenRule, ...]:
        """Why the safety pre-check failed, kept for the rest of the run. Empty if it hasn't: after a stop request or a
        behavior done in flight, it never does."""
        return self._pre_check_failures

    @property
    def flight_end_reason(self) -> FlightEndReason | None:
        """Why the flight is over, or None while it isn't (ADR-0083)."""
        return self._flight_end_reason

    def end_flight(self, flight_end_reason: FlightEndReason) -> None:
        """Set the flight end, for a stop request or a behavior done in flight: the next `send()` lands the drone.

        The first flight end stays for the rest of the run (ADR-0083).
        """
        if flight_end_reason is FlightEndReason.PRE_CHECK_FAILED:
            # So a stop request or a behavior done in flight never counts as a failed pre-check.
            raise ValueError("Only the safety pre-check sets the flight end for a failed pre-check")
        if self._flight_end_reason is not None:
            return
        self._set_flight_end(flight_end_reason)
        level = logging.INFO if flight_end_reason is FlightEndReason.STOP_REQUEST else logging.WARNING
        logger.log(level, "The flight is over: %s. Landing.", flight_end_reason.value)

    def pre_check(self, tick: TickContext) -> bool:
        """Run the safety pre-check on this tick's context. Returns whether behaviors may run.

        After the flight end they may not, and the snapshot isn't checked again.
        The first failure sets the flight end, so the next `send()` lands the drone,
        whatever the drone status says. The adapter decides whether the drone is
        possibly flying, which the status alone can't tell (ADR-0039). Every call
        starts the tick's events empty.
        """
        # Each tick starts here, so this tick's events start empty.
        self._has_pre_check_failed_this_tick = False
        if self._flight_end_reason is not None:
            return False
        failures = get_safety_pre_check_failures(tick)
        if not failures:
            return True
        self._pre_check_failures = failures
        self._has_pre_check_failed_this_tick = True
        self._set_flight_end(FlightEndReason.PRE_CHECK_FAILED)
        logger.warning("Safety pre-check failed: %s. Landing.", format_broken_rules(failures))
        return False

    def send(self, judged_requests: tuple[JudgedRequest, ...]) -> None:
        """Send this tick's commands: `judged_requests`, each approved or clamped, in the order given. The first call
        after the flight end puts its landing in the movement's place (ADR-0083).

        Raises on a refused request, before anything is sent: only a bug in the decision loop lets one through.
        TODO: the LED slot comes later (ADR-0025).
        """
        commands = [_get_command(judged) for judged in judged_requests]
        for judged in judged_requests:
            if isinstance(judged.request, MoveTo):
                self._warn_if_the_duration_is_not_finite(judged.request)
        if self._is_landing_due:
            self._is_landing_due = False
            commands = [Land(), *(command for command in commands if not _is_movement(command))]
        for command in commands:
            self._send_command(command)

    def _warn_if_the_duration_is_not_finite(self, move: MoveTo) -> None:
        """A NaN or infinite duration is a behavior's bug, but its move still goes ahead, with the safety layer's own.
        Warned once per streak of such moves (ADR-0020). TODO: the tick logger writes it with backlog #216."""
        is_finite = move.duration is None or math.isfinite(move.duration)
        if not is_finite and self._was_move_duration_finite:
            logger.warning(
                "A move's duration isn't finite (%s): using the safety layer's own. Warned once per streak.",
                move.duration,
            )
        self._was_move_duration_finite = is_finite

    def _set_flight_end(self, flight_end_reason: FlightEndReason) -> None:
        """Ends the flight for `flight_end_reason`: a failed safety pre-check, a stop request, or a behavior done
        while the drone is possibly flying (ADR-0030, ADR-0083)."""
        self._flight_end_reason = flight_end_reason
        self._is_landing_due = True

    def _send_command(self, command: CommandRequest) -> None:
        # Logged before the call, so the log shows which command a call that hangs was sending (ADR-0129).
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
            case MoveTo(position=position, duration=duration):
                if duration is None:
                    # judge() gives every move it doesn't refuse a duration: a bug if it ever happens.
                    raise RuntimeError(f"{command} reached the send without a duration")
                self._drone.move_to(position, duration)
            case SetVelocity():
                # judge() never approves it: a bug if it ever happens.
                raise RuntimeError(f"{command} reached the send before the speed envelope")
            case Chirp():
                self._drone.chirp()
            case Tone(pitch=pitch):
                self._drone.play_tone(pitch)
            case Silence():
                self._drone.silence()
            case ResetEstimate():
                self._drone.reset_estimate()


def _get_command(judged_request: JudgedRequest) -> CommandRequest:
    """The command an approved or clamped request is sent as. Raises for a refused one."""
    verdict = judged_request.verdict
    match verdict:
        case Refused():
            raise RuntimeError(
                f"{judged_request.request} was refused but reached the send: "
                f"{format_broken_rules(verdict.broken_rules)}"
            )
        case Clamped():
            return verdict.move
        case Approved():
            return judged_request.request


def _is_movement(command: CommandRequest) -> bool:
    return not isinstance(command, Chirp | Tone | Silence | ResetEstimate)
