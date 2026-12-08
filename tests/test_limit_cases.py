"""The limit cases for safety code's tests at a limit (ADR-0113)."""

import pytest
from tests.limit_test_helpers import TIME_LIMIT_STEP, limit_cases

from crazyflie_behavior.timing.tick_rate import TICK_RATE


@pytest.mark.parametrize("crossed_at_the_limit", [False, True])
def test_the_cases_are_just_under_at_and_just_over_the_limit(crossed_at_the_limit: bool) -> None:
    cases = limit_cases(3.25, step=0.25, crossed_at_the_limit=crossed_at_the_limit)

    assert [(case.id, *case.values) for case in cases] == [
        ("just under", 3.0, False),
        ("at the limit", 3.25, crossed_at_the_limit),
        ("just over", 3.5, True),
    ]


def test_a_time_limits_step_stays_under_the_boundary_plant() -> None:
    # A test whose "just over" case is the limit plus 0.8 of a tick period or more lets that plant through
    # (ADR-0109, ADR-0113).
    assert 0.0 < TIME_LIMIT_STEP < 0.8 / TICK_RATE
