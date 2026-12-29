"""The tick logger (ADR-0129): writes a tick's log messages, just before the tick's commands go to the drone.

A command isn't logged here but right before the call that sends it, so its line survives a call that hangs.
"""

import logging
from typing import NamedTuple

from crazyflie_behavior.behaviors.behavior import LogLevel, LogMessage
from crazyflie_behavior.safety.requests import Attempt, Refusal, SafetyRule, format_broken_rules

logger = logging.getLogger(__name__)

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
    """Writes each refusal once per streak, and the behavior's log messages (glossary: Tick logger).

    It never raises, since an error here would stop the landing that's sent next.
    """

    def __init__(self) -> None:
        self._held_last_tick: frozenset[_RefusalCondition] = frozenset()

    def write(self, attempts: tuple[Attempt, ...], log_messages: tuple[LogMessage, ...]) -> None:
        """Write this tick's messages. Call it on every tick, with no attempts when the behavior didn't run: a streak
        ends on the first tick without its refusal."""
        try:
            refusals = tuple(refusal for attempt in attempts for refusal in attempt.refusals)
            new_refusals = _find_new_refusals(refusals, self._held_last_tick)
            self._held_last_tick = frozenset(
                condition for refusal in refusals for condition in _get_conditions_for(refusal)
            )
            for refusal in new_refusals:
                logger.info("Refused %s: %s", refusal.request, format_broken_rules(refusal.broken_rules))
            for message in log_messages:
                logger.log(_LOGGING_LEVELS[message.level], "%s", message.text)
        except Exception:
            logger.exception("Couldn't write this tick's log messages. The flight goes on.")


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
