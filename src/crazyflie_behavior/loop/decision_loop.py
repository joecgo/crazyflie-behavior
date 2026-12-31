"""The decision loop (ADR-0128): a behavior decides, the safety rules judge every request, and it decides again with
the refusals until all are approved.

A pure function: it sends, logs and keeps nothing. What it did comes back as a value, so the tick step can log it,
send it and record it. It runs only while the flight isn't over.
"""

from dataclasses import dataclass

from crazyflie_behavior.behaviors.behavior import Behavior, BehaviorStatus, Decision, LogMessage
from crazyflie_behavior.safety.approved_commands import ApprovedRequest, Attempt
from crazyflie_behavior.safety.requests import Refusal
from crazyflie_behavior.safety.rules import judge_requests
from crazyflie_behavior.safety.tick_context import TickContext


@dataclass(frozen=True, slots=True)
class Decided[StateT]:
    """The loop ended with a decision to act on."""

    attempts: tuple[Attempt, ...]
    """Every attempt, in order, those thrown away too."""
    decision: Decision[StateT]
    requests_to_send: tuple[ApprovedRequest, ...] = ()
    """The last attempt's. Empty at the attempt limit."""


@dataclass(frozen=True, slots=True)
class Raised:
    """The behavior, or judging its requests, raised an error. It's a value so that the attempts before it still reach
    the log and the recording."""

    attempts: tuple[Attempt, ...]
    """Those before the error."""
    error: Exception


type DecisionLoopResult[StateT] = Decided[StateT] | Raised
"""What one tick's decision loop did."""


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
            attempt = judge_requests(decision.requests, tick)
        except Exception as error:  # noqa: BLE001  # the tick step raises it again, once the attempts are logged
            return Raised(attempts, error)
        attempts = (*attempts, attempt)
        if not attempt.refusals:
            return Decided(attempts, decision, attempt.approved_requests)
        refusals = (*refusals, *attempt.refusals)
    message = LogMessage.error(f"The behavior failed: still refused after {attempt_limit} attempts")
    return Decided(attempts, Decision(BehaviorStatus.FAILED, state, log_messages=(message,)))
