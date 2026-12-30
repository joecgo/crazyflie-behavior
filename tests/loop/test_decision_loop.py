"""The decision loop (ADR-0128): which attempt counts, and what each attempt is given."""

from collections.abc import Callable
from dataclasses import dataclass

import pytest
from tests.safety.safety_test_helpers import ARMED, FLYING, NO_FLIGHT, get_rules, snapshot, tick_context

from crazyflie_behavior.behaviors.behavior import Behavior, BehaviorStatus, Decision
from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.loop.decision_loop import Decided, decide_until_approved
from crazyflie_behavior.safety.requests import (
    Arm,
    Chirp,
    Hover,
    MoveTo,
    Refusal,
    ResetEstimate,
    SafetyRule,
    TakeOff,
)

TICK = tick_context(snapshot(FLYING))
OUTSIDE = MoveTo(Vector3(50.0, 0.0, 0.5))
"""Refused: outside the flight box."""
ALSO_OUTSIDE = MoveTo(Vector3(60.0, 0.0, 0.5))
ATTEMPT_LIMIT = 3


@dataclass(frozen=True, slots=True)
class ScriptedBehavior(Behavior[str]):
    """Decides with the function it's given, from the behavior state and the refusals."""

    script: Callable[[str, tuple[Refusal, ...]], Decision[str]]
    start_state: str = "start"

    def decide(self, state: str, tick: object, refusals: tuple[Refusal, ...]) -> Decision[str]:
        return self.script(state, refusals)


def test_only_the_last_attempts_requests_are_sent() -> None:
    def chirp_and_move_then_hover(state: str, refusals: tuple[Refusal, ...]) -> Decision[str]:
        if not refusals:
            return Decision(BehaviorStatus.RUNNING, "moving", movement=OUTSIDE, buzzer=Chirp())
        return Decision(BehaviorStatus.RUNNING, "hovering", movement=Hover())

    result = decide_until_approved(ScriptedBehavior(chirp_and_move_then_hover), "start", TICK, attempt_limit=10)

    assert isinstance(result, Decided)
    first, last = result.attempts
    assert [judged.request for judged in first.judged_requests] == [OUTSIDE, Chirp()]
    assert [refusal.request for refusal in first.refusals] == [OUTSIDE]  # the chirp was approved, but thrown away
    assert [judged.request for judged in last.judged_requests] == [Hover()]
    assert result.requests_to_send == last.judged_requests
    assert result.decision.next_state == "hovering"


def test_every_attempt_gets_the_ticks_original_state_and_every_refusal_so_far() -> None:
    given: list[tuple[str, list[object]]] = []
    decisions = [
        Decision(BehaviorStatus.RUNNING, "first", movement=OUTSIDE, estimate_reset=ResetEstimate()),  # both refused
        Decision(BehaviorStatus.RUNNING, "second", movement=ALSO_OUTSIDE),
        Decision(BehaviorStatus.RUNNING, "third", movement=Hover()),
    ]

    def try_each_in_turn(state: str, refusals: tuple[Refusal, ...]) -> Decision[str]:
        given.append((state, [refusal.request for refusal in refusals]))
        return decisions[len(given) - 1]

    decide_until_approved(ScriptedBehavior(try_each_in_turn), "start", TICK, attempt_limit=10)

    first_two = [OUTSIDE, ResetEstimate()]
    assert given == [("start", []), ("start", first_two), ("start", [*first_two, ALSO_OUTSIDE])]


@pytest.mark.parametrize(
    ("refused_attempts", "is_approved"),
    [
        pytest.param(ATTEMPT_LIMIT - 2, True, id="approved just under the limit"),
        pytest.param(ATTEMPT_LIMIT - 1, True, id="approved at the limit"),
        pytest.param(ATTEMPT_LIMIT, False, id="still refused at the limit"),
    ],
)
def test_a_behavior_still_refused_at_the_attempt_limit_ends_failed_with_nothing_to_send(
    refused_attempts: int, is_approved: bool
) -> None:
    movements = iter([*[Arm()] * refused_attempts, Hover()])  # an arm is refused: the drone is flying

    def ask_for_the_next(state: str, refusals: tuple[Refusal, ...]) -> Decision[str]:
        return Decision(BehaviorStatus.RUNNING, state, movement=next(movements), buzzer=Chirp())

    result = decide_until_approved(ScriptedBehavior(ask_for_the_next), "start", TICK, ATTEMPT_LIMIT)

    assert isinstance(result, Decided)
    assert result.decision.status is (BehaviorStatus.RUNNING if is_approved else BehaviorStatus.FAILED)
    assert (len(result.requests_to_send) > 0) == is_approved  # not even the approved chirp
    errors = [message.text for message in result.decision.log_messages]
    assert errors == ([] if is_approved else ["The behavior failed: still refused after 3 attempts"])


def test_an_estimate_reset_beside_a_take_off_is_refused() -> None:
    """On the floor each is fine alone. Together, the estimate would jump while the drone lifts off (ADR-0132)."""

    def reset_beside_a_take_off_then_alone(state: str, refusals: tuple[Refusal, ...]) -> Decision[str]:
        movement = None if refusals else TakeOff(0.5)
        return Decision(BehaviorStatus.RUNNING, state, movement=movement, estimate_reset=ResetEstimate())

    on_the_floor = tick_context(snapshot(ARMED), NO_FLIGHT)
    result = decide_until_approved(
        ScriptedBehavior(reset_beside_a_take_off_then_alone), "start", on_the_floor, ATTEMPT_LIMIT
    )

    refused = [
        [(refusal.request, get_rules(refusal.broken_rules)) for refusal in attempt.refusals]
        for attempt in result.attempts
    ]
    assert refused == [[(ResetEstimate(), [SafetyRule.TAKING_OFF])], []]
