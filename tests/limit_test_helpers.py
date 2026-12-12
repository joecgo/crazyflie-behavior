"""Test cases just under, at and just over a limit, for safety code's tests at a limit (ADR-0113).

Use it with `pytest.mark.parametrize`, with each case's value and whether the limit is crossed there:

    @pytest.mark.parametrize(("time", "is_crossed"), limit_cases_in_seconds(RESCUE_LANDING_TUNING.landing_time_limit))

The cases are exact only when the test's clock starts at 0.0: a sum such as `0.25 + LIMIT` can round onto or off
the limit.
"""

import pytest
from _pytest.mark.structures import ParameterSet

from crazyflie_behavior.timing.tick_rate import TICK_RATE

TIME_LIMIT_STEP = 0.2 / TICK_RATE
"""Seconds past a time limit for its "just under" and "just over" cases: under the boundary plant, the limit plus
0.8 of a tick period (ADR-0109), so a test with these cases catches it."""


def limit_cases(limit: float, *, step: float, crossed_at_the_limit: bool = False) -> list[ParameterSet]:
    """The value `step` under the limit, at it and `step` over it, each with whether the limit is crossed there.

    `step` is in the limit's unit, and has no default: no one step suits meters, volts and meters per second.
    `crossed_at_the_limit` is the test's claim about `>` or `>=`; the limit's own ADR says which is right.
    """
    return [
        pytest.param(limit - step, False, id="just under"),
        pytest.param(limit, crossed_at_the_limit, id="at the limit"),
        pytest.param(limit + step, True, id="just over"),
    ]


def limit_cases_in_seconds(time_limit: float, *, crossed_at_the_limit: bool = False) -> list[ParameterSet]:
    """`limit_cases` for a time limit in seconds, with `TIME_LIMIT_STEP` as its step."""
    return limit_cases(time_limit, step=TIME_LIMIT_STEP, crossed_at_the_limit=crossed_at_the_limit)
