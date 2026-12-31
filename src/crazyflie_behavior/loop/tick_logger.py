"""The tick logger (ADR-0129): writes a tick's log messages, just before the tick's commands go to the drone.

A command isn't logged here but right before the call that sends it, so its line survives a call that hangs.
"""

import logging
import math
from typing import NamedTuple

from crazyflie_behavior.behaviors.behavior import BehaviorStatus, LogLevel, LogMessage
from crazyflie_behavior.flight_state import PhaseEndReason
from crazyflie_behavior.loop.tick_plan import FlightEnd, TickPlan
from crazyflie_behavior.safety.requests import FlightEndReason, MoveToRequest, Refusal, SafetyRule, format_broken_rules
from crazyflie_behavior.safety.tick_context import TickContext

logger = logging.getLogger(__name__)

TOUCHDOWN_CONFIRMED_TEXT = "Touchdown confirmed; stopping the motors."
"""The log line for a confirmed touchdown. The log file check finds the landing by it."""
TOUCHDOWN_NEVER_CONFIRMED_TEXT = "Touchdown never confirmed by the down range"
"""How the log line for a final descent whose time limit is up begins. The log file check finds the landing by it."""

_LOGGING_LEVELS = {
    LogLevel.INFO: logging.INFO,
    LogLevel.WARNING: logging.WARNING,
    LogLevel.ERROR: logging.ERROR,
}

_ENDED_BY_THE_DECISION = (FlightEndReason.BEHAVIOR_DONE_IN_FLIGHT, FlightEndReason.NO_COMMAND)
"""The flight ends that the behavior's decision causes, so their line comes after the behavior's own messages."""


class _RefusalCondition(NamedTuple):
    """What makes two refusals the same: the same rule refused the same type of request. Not the message, since it
    holds live numbers such as the battery voltage."""

    request_type: type
    rule: SafetyRule


class TickLogger:
    """Writes how a phase ended, why the flight ended, each refusal once per streak and the behavior's log messages
    (glossary: Tick logger). It remembers only what the streaks need.

    It never raises, since an error here would stop the landing that's sent next.
    """

    def __init__(self) -> None:
        self._held_last_tick: frozenset[_RefusalCondition] = frozenset()
        self._was_move_duration_finite = True
        """Whether the latest move sent asked for a finite duration, or for none."""

    def write(self, plan: TickPlan[object]) -> None:
        """Write this tick's messages. Call it on every tick, also one whose plan holds an error: a streak ends on the
        first tick without its refusal."""
        try:
            flight_end = _get_new_flight_end(plan)
            is_flight_end_last = flight_end is not None and flight_end.reason in _ENDED_BY_THE_DECISION
            if flight_end is not None and not is_flight_end_last:
                _write_message(_make_flight_end_message(flight_end))
            if plan.phase_end_reason is not None:
                _write_message(_make_phase_end_message(plan.phase_end_reason, plan.tick))
            self._write_new_refusals(plan)
            for message in plan.log_messages:
                _write_message(message)
            if flight_end is not None and is_flight_end_last:
                _write_message(_make_flight_end_message(flight_end))
            if flight_end is not None and plan.next_state.behavior_status is BehaviorStatus.INTERRUPTED:
                # The behavior state too, so the log says where a stalled behavior was.
                state = plan.next_state.behavior_state
                _write_message(LogMessage.info(f"The behavior was interrupted in {state}: {flight_end.reason.value}"))
            self._warn_if_a_duration_is_not_finite(plan)
        except Exception:
            logger.exception("Couldn't write this tick's log messages. The flight goes on.")

    def _write_new_refusals(self, plan: TickPlan[object]) -> None:
        refusals = tuple(refusal for attempt in plan.attempts for refusal in attempt.refusals)
        new_refusals = _find_new_refusals(refusals, self._held_last_tick)
        self._held_last_tick = frozenset(
            condition for refusal in refusals for condition in _get_conditions_for(refusal)
        )
        for refusal in new_refusals:
            logger.info("Refused %s: %s", refusal.request, format_broken_rules(refusal.broken_rules))

    def _warn_if_a_duration_is_not_finite(self, plan: TickPlan[object]) -> None:
        """A NaN or infinite duration is a behavior's bug, but its move still goes ahead, with the safety layer's own.
        Warned once per streak of such moves (ADR-0020), and only for a move that's sent."""
        for approved in plan.requests_to_send:
            if not isinstance(approved.request, MoveToRequest):
                continue
            duration = approved.request.duration
            is_finite = duration is None or math.isfinite(duration)
            if not is_finite and self._was_move_duration_finite:
                logger.warning(
                    "A move's duration isn't finite (%s): using the safety layer's own. Warned once per streak.",
                    duration,
                )
            self._was_move_duration_finite = is_finite


def _write_message(message: LogMessage) -> None:
    logger.log(_LOGGING_LEVELS[message.level], "%s", message.text)


def _get_new_flight_end(plan: TickPlan[object]) -> FlightEnd | None:
    """The flight end, on the tick it was set only."""
    flight_end = plan.next_state.flight_end
    return flight_end if flight_end is not None and flight_end.ended_at == plan.tick.snapshot.time else None


def _make_flight_end_message(flight_end: FlightEnd) -> LogMessage:
    if flight_end.reason is FlightEndReason.PRE_CHECK_FAILED:
        broken_rules = format_broken_rules(flight_end.pre_check_failures)
        return LogMessage.warning(f"Safety pre-check failed: {broken_rules}. Landing.")
    text = f"The flight is over: {flight_end.reason.value}. Landing."
    return LogMessage.info(text) if flight_end.reason is FlightEndReason.STOP_REQUEST else LogMessage.warning(text)


def _make_phase_end_message(reason: PhaseEndReason, tick: TickContext) -> LogMessage:
    """How a flight phase ended. Pyright reports a reason without a case."""
    tuning = tick.tuning.take_off_and_landing
    match reason:
        case PhaseEndReason.CLIMB_DONE:
            return LogMessage.info(f"Initial climb done at {_format_down_distance(tick)} by the down range.")
        case PhaseEndReason.CLIMB_TIME_LIMIT_UP:
            return LogMessage.warning(
                f"The initial climb hasn't ended {tuning.initial_climb_time_limit:g} s after the take-off. Landing."
            )
        case PhaseEndReason.CLIMB_WITHOUT_FLOW:
            uncertainty = tick.snapshot.velocity_uncertainty
            uncertainty_text = "missing" if uncertainty is None else f"{uncertainty.value:.3f} m/s"
            return LogMessage.warning(
                f"No flow at the end of the initial climb, {_format_down_distance(tick)} by the down range "
                f"(velocity uncertainty {uncertainty_text}). Landing."
            )
        case PhaseEndReason.CLIMB_STALE_VELOCITY_UNCERTAINTY:
            uncertainty = tick.snapshot.velocity_uncertainty
            age = math.nan if uncertainty is None else uncertainty.compute_age(tick.snapshot.time)
            return LogMessage.warning(
                f"The velocity uncertainty is {age:.2f} s old at the end of the initial climb. Landing."
            )
        case PhaseEndReason.LANDING_HOVER_DONE:
            return LogMessage.info("The hover before the landing is done.")
        case PhaseEndReason.APPROACH_DONE:
            return LogMessage.info(f"Landing approach done at {_format_down_distance(tick)} by the down range.")
        case PhaseEndReason.APPROACH_BACKUP_TIME_UP:
            return LogMessage.warning(
                "The down range hasn't reached the final descent height "
                f"{tuning.landing_approach_backup_time:g} s after the landing approach's go_to ended. "
                "Starting the final descent."
            )
        case PhaseEndReason.TOUCHDOWN_CONFIRMED:
            return LogMessage.info(TOUCHDOWN_CONFIRMED_TEXT)
        case PhaseEndReason.DESCENT_TIME_LIMIT_UP:
            return LogMessage.warning(
                f"{TOUCHDOWN_NEVER_CONFIRMED_TEXT}; the final descent's time limit is up, so the drone must be on the "
                "floor. Stopping the motors."
            )


def _format_down_distance(tick: TickContext) -> str:
    down = tick.snapshot.range_readings.down
    distance = None if down is None else down.value.distance
    return "an unknown height" if distance is None else f"{distance:.3f} m"


def _get_conditions_for(refusal: Refusal) -> frozenset[_RefusalCondition]:
    return frozenset(_RefusalCondition(type(refusal.request), broken.rule) for broken in refusal.broken_rules)


def _find_new_refusals(
    refusals: tuple[Refusal, ...], held_last_tick: frozenset[_RefusalCondition]
) -> tuple[Refusal, ...]:
    """The refusals with a condition that didn't hold last tick, in the order they were asked for. The same one in
    several attempts counts once."""
    new_refusals: tuple[Refusal, ...] = ()
    already_logged = held_last_tick
    for refusal in refusals:
        conditions = _get_conditions_for(refusal)
        if not conditions <= already_logged:
            new_refusals = (*new_refusals, refusal)
            already_logged = already_logged | conditions
    return new_refusals
