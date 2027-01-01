"""The tick logger (ADR-0129): writes a tick's log messages, just before the tick's commands go to the drone.

A command isn't logged here but right before the call that sends it, so its line survives a call that hangs.
"""

import logging
import math
from typing import NamedTuple

from crazyflie_behavior.behaviors.behavior import BehaviorStatus, LogLevel, LogMessage
from crazyflie_behavior.flight_state import PhaseEndReason, is_in_initial_climb, is_landing
from crazyflie_behavior.loop.tick_plan import FlightEnd, TickPlan
from crazyflie_behavior.safety.requests import (
    DescendBlindRequest,
    DescendLevelRequest,
    FlightEndReason,
    MoveToRequest,
    Refusal,
    SafetyRule,
    format_broken_rules,
)
from crazyflie_behavior.safety.tick_context import TickContext, get_landing_approach_end_reason_this_tick

logger = logging.getLogger(__name__)

TOUCHDOWN_CONFIRMED_TEXT = "Touchdown confirmed; stopping the motors."
"""The log line for a confirmed touchdown. `programs/log_file_check.py` finds the landing by it."""
TOUCHDOWN_NEVER_CONFIRMED_TEXT = "Touchdown never confirmed by the down range"
"""How the log line for a final descent whose time limit is up begins. `programs/log_file_check.py` finds the landing by
it."""

_LOGGING_LEVELS = {
    LogLevel.INFO: logging.INFO,
    LogLevel.WARNING: logging.WARNING,
    LogLevel.ERROR: logging.ERROR,
}


class _RefusalCondition(NamedTuple):
    """What makes two refusals the same: the same rule refused the same type of request. Not the message, since it
    holds live numbers such as the battery voltage."""

    request_type: type
    rule: SafetyRule


class TickLogger:
    """Writes how a phase ended, why a landing skips its approach, why the flight ended and the behavior's log messages.
    Once per streak, it writes each refusal and a move's duration that isn't finite (glossary: Tick logger). It
    remembers only what the streaks need.

    It never raises, since an error here would stop the landing that's sent next.
    """

    def __init__(self) -> None:
        self._held_last_tick: frozenset[_RefusalCondition] = frozenset()
        """What was refused on the last tick."""
        self._was_move_duration_finite = True
        """Whether the latest move sent asked for a finite duration, or for none."""

    def write(self, plan: TickPlan[object]) -> None:
        """Write this tick's messages. Call it on every tick, also one whose plan holds an error: a streak ends on the
        first tick without its refusal."""
        try:
            _write_phase_end(plan)
            self._write_new_refusals(plan)
            _write_messages(plan.log_messages)
            _write_flight_end(plan)
            _write_skipped_approach(plan)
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


def _write_messages(messages: tuple[LogMessage, ...]) -> None:
    for message in messages:
        logger.log(_LOGGING_LEVELS[message.level], "%s", message.text)


def _write_phase_end(plan: TickPlan[object]) -> None:
    if plan.phase_end_reason is not None:
        _write_messages((_make_phase_end_message(plan.phase_end_reason, plan.tick),))


def _write_flight_end(plan: TickPlan[object]) -> None:
    """Why the flight ended, on the tick it was set only, then where that interrupted the behavior."""
    flight_end = _get_new_flight_end(plan)
    if flight_end is None:
        return
    _write_messages((_make_flight_end_message(flight_end),))
    if plan.next_state.behavior_status is BehaviorStatus.INTERRUPTED:
        # The behavior state too, so the log says where a stalled behavior was.
        state = plan.next_state.behavior_state
        _write_messages((LogMessage.info(f"The behavior was interrupted in {state}: {flight_end.reason.value}"),))


def _get_new_flight_end(plan: TickPlan[object]) -> FlightEnd | None:
    """The flight end, on the tick it was set only."""
    flight_end = plan.next_state.flight_end
    return flight_end if flight_end is not None and flight_end.ended_at == plan.tick.snapshot.time else None


def _write_skipped_approach(plan: TickPlan[object]) -> None:
    """Why a landing starts with the final descent, on the tick it does. One in the initial climb always does, so that
    isn't logged."""
    tick = plan.tick
    descents = DescendLevelRequest | DescendBlindRequest
    is_descending = any(isinstance(approved.request, descents) for approved in plan.requests_to_send)
    if not is_descending or is_in_initial_climb(tick.flight_state) or is_landing(tick.flight_state):
        return
    reason = get_landing_approach_end_reason_this_tick(tick)
    if reason is None:
        return
    text = f"The landing skips its approach: {_format_approach_end(reason, tick)}. Starting the final descent."
    is_low_enough = reason is PhaseEndReason.APPROACH_DONE
    _write_messages((LogMessage.info(text) if is_low_enough else LogMessage.warning(text),))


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
        case PhaseEndReason.STEADY_CLIMB_DONE:
            return LogMessage.info(f"Steady climb done at {_format_estimated_height(tick)} by the position estimate.")
        case PhaseEndReason.STEADY_CLIMB_BACKUP_TIME_UP:
            return LogMessage.warning(
                f"The steady climb took {tuning.steady_climb_backup_time:g} s longer than planned, "
                f"{_format_estimated_height(tick)} by the position estimate. Landing."
            )
        case PhaseEndReason.APPROACH_DONE:
            return LogMessage.info(f"Landing approach done at {_format_down_distance(tick)} by the down range.")
        case PhaseEndReason.APPROACH_WITHOUT_DOWN_RANGE_DISTANCE | PhaseEndReason.APPROACH_WITHOUT_FLOW:
            return LogMessage.warning(
                f"The landing approach is over: {_format_approach_end(reason, tick)}. Starting the final descent."
            )
        case PhaseEndReason.APPROACH_BACKUP_TIME_UP:
            return LogMessage.warning(
                f"The landing approach took {tuning.landing_approach_backup_time:g} s longer than planned, "
                f"{_format_down_distance(tick)} by the down range. Starting the final descent."
            )
        case PhaseEndReason.TOUCHDOWN_CONFIRMED:
            return LogMessage.info(TOUCHDOWN_CONFIRMED_TEXT)
        case PhaseEndReason.DESCENT_TIME_LIMIT_UP:
            return LogMessage.warning(
                f"{TOUCHDOWN_NEVER_CONFIRMED_TEXT}; the final descent's time limit is up, so the drone must be on the "
                "floor. Stopping the motors."
            )


def _format_approach_end(reason: PhaseEndReason, tick: TickContext) -> str:
    """Why a landing approach is over, or would be over at once."""
    height = f"{_format_down_distance(tick)} by the down range"
    match reason:
        case PhaseEndReason.APPROACH_WITHOUT_DOWN_RANGE_DISTANCE:
            return _format_no_down_range_distance(tick)
        case PhaseEndReason.APPROACH_WITHOUT_FLOW:
            return f"{_format_no_flow(tick)}, {height}"
        case _:
            return f"only {height}"


def _format_no_down_range_distance(tick: TickContext) -> str:
    """No distance, or the reading's age if it's only too old: the telemetry may just have stopped for a moment."""
    time = tick.snapshot.time
    down = tick.snapshot.range_readings.down
    if down is not None and down.is_stale(time, tick.tuning.reading_limits.stale_after):
        return f"the down range is {down.compute_age(time):.2f} s old"
    return "no down range distance"


def _format_no_flow(tick: TickContext) -> str:
    """No flow by the velocity uncertainty. If it never arrived or is only too old, it says that instead: the telemetry
    may just have stopped for a moment."""
    time = tick.snapshot.time
    uncertainty = tick.snapshot.velocity_uncertainty
    if uncertainty is None:
        return "no velocity uncertainty yet"
    if uncertainty.is_stale(time, tick.tuning.reading_limits.stale_after):
        return f"the velocity uncertainty is {uncertainty.compute_age(time):.2f} s old"
    return f"no flow by a velocity uncertainty of {uncertainty.value:.3f} m/s"


def _format_down_distance(tick: TickContext) -> str:
    down = tick.snapshot.range_readings.down
    distance = None if down is None else down.value.distance
    return "an unknown height" if distance is None else f"{distance:.3f} m"


def _format_estimated_height(tick: TickContext) -> str:
    position = tick.snapshot.position_estimate
    return "an unknown height" if position is None else f"{position.value.z:.3f} m"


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
