"""The decision loop (ADR-0128): a behavior decides, the safety rules judge every request, and it decides again with
the refusals until all are approved.

A pure function: it sends, logs and keeps nothing. What it did comes back as a value, so the tick step can log it,
send it and record it.
"""

from dataclasses import dataclass

from crazyflie_behavior.behaviors.behavior import Behavior, BehaviorStatus, Decision, LogMessage
from crazyflie_behavior.safety.requests import Attempt, JudgedRequest, Refusal
from crazyflie_behavior.safety.rules import judge
from crazyflie_behavior.safety.tick_context import TickContext


@dataclass(frozen=True, slots=True)
class DecisionLoopResult[StateT]:
    """What one tick's decision loop did."""

    attempts: tuple[Attempt, ...]
    """Every attempt, in order, those thrown away too."""
    decision_or_error: Decision[StateT] | Exception
    """The decision to act on, or the error that ended the loop. An error is a value so that the attempts before it
    still reach the log and the recording."""
    requests_to_send: tuple[JudgedRequest, ...] = ()
    """The last attempt's, all approved or clamped. Empty at the attempt limit and after an error."""


def decide_until_approved[StateT](
    behavior: Behavior[StateT], state: StateT, tick: TickContext, attempt_limit: int
) -> DecisionLoopResult[StateT]:
    """Run a behavior's attempts for one tick, each from the same `state`. At `attempt_limit` the behavior ends failed
    and nothing it asked for is sent."""
    attempts: tuple[Attempt, ...] = ()
    refusals: tuple[Refusal, ...] = ()
    for _ in range(attempt_limit):
        try:
            decision = behavior.decide(state, tick, refusals)
            attempt = _judge_every_request(decision, tick)
        except Exception as error:  # noqa: BLE001  # the tick step raises it again, once the attempts are logged
            return DecisionLoopResult(attempts, error)
        attempts = (*attempts, attempt)
        if not attempt.refusals:
            return DecisionLoopResult(attempts, decision, attempt.judged_requests)
        refusals = (*refusals, *attempt.refusals)
    message = LogMessage.error(f"The behavior failed: still refused after {attempt_limit} attempts")
    return DecisionLoopResult(attempts, Decision(BehaviorStatus.FAILED, state, log_messages=(message,)))


def _judge_every_request[StateT](decision: Decision[StateT], tick: TickContext) -> Attempt:
    requests = (decision.movement, decision.buzzer, decision.estimate_reset)
    return Attempt(tuple(JudgedRequest(request, judge(request, tick)) for request in requests if request is not None))
