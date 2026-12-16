# 0113: Safety-code limit tests use a `limit_cases` helper, and the time limits get one sweep

- **Status:** Accepted
- **Date:** 2026-12-08
- **Origin:** Mixed. The helper: an AI recommendation Joe kept (C9 of the
  2026-11-13 codebase review, 2026-11-21); using it in safety code only
  follows Joe's ADR-0109. Its shape, its time step, the sweep and its place:
  AI recommendations accepted.

## Context

[ADR-0109](0109-boundary-checks-are-for-safety-code-only-and-no-bug-planting-tool-is-built.md)
keeps boundary checks for safety code, by hand, with no tool, and accepted
that a written rule is the only guard. Each test picks its own step past a
limit today (0.01, 0.001, 0.02, 0.05 and 0.1, and `math.nextafter`). A test
0.05 s past a time limit lets a limit 0.04 s too long through: M-206, M-217,
and on 2026-12-08 the rescue landing's
`test_a_drone_that_keeps_reporting_flying_ends_it_after_the_time_limit`
(from `a900cb6`), where the whole suite passed with
`> LANDING_TIME_LIMIT + 0.8 / 20` planted (the tour tests left out).
Closed backlog #182's last item.

## Options considered

- **Shape:** parametrize cases; the three values only; or a checker that
  asserts all three inside the helper.
- **Step:** 0.01 s for a time limit and the test's own step for others;
  `math.nextafter` everywhere; or the test always passes the step.
- **Scope:** new tests plus one sweep of the time limits; new tests only and
  the rescue landing's test now; or every existing safety-code limit test.
- **Place:** `tests/limit_test_helpers.py`, or `tests/conftest.py` (a
  fixture can't supply `parametrize`'s values).

## Decision

- **`limit_cases`** in `tests/limit_test_helpers.py`, at the root of
  `tests/` and named for its one job (ADR-0100's naming). It returns three
  `pytest.param`s with the ids "just under", "at the limit" and "just over",
  each holding the value and whether the limit is crossed there. The test
  says whether the limit is crossed at the limit itself
  (`crossed_at_the_limit`, default False), so a failure names its case.
- **The step:** 0.01 s for a time limit, written `0.2 / TICK_RATE` so it
  stays under the limit plus 0.8 of a tick period if the tick rate changes.
  Any other limit's step is passed by the test, in the limit's unit, with no
  default: no one step suits meters, volts and m/s. Built (2026-12-08) as two
  functions, so a test can't pick the wrong one silently:
  `limit_cases_in_seconds(limit)` for a time limit, and
  `limit_cases(limit, step=...)` for any other, whose `step` pyright requires.
  The two functions and their names were Joe's choice; Joe had first asked for
  one function with the time step as its default, and kept two after the
  pushback that a forgotten `step` would go unnoticed.
- **Who uses it:** every new safety-code test at a limit. Plus one sweep: at
  each time limit in safety code, plant the other comparison and the limit
  plus 0.8 of a tick period, and move each test that lets one through onto
  the helper, the rescue landing's first.
- **No fitness function.** One would also flag setups such as
  `LOW_BATTERY_VOLTAGE - 0.1`. A coding-style line points safety-code limit
  tests at the helper.
- Amends ADR-0109: its written rule gets a helper that makes the right step
  the default.

## Consequences

- Accepted risk: nothing makes a test call the helper. A new test can still
  pick 0.05 s by hand; the coding-style line is the guard.
- One more result per limit where a test checks only at and past it.
- The cases are exact only when the test starts its clock at 0.0: a sum such
  as `0.25 + TAKE_OFF_TIME_LIMIT` can round onto or off the limit.
- `crossed_at_the_limit` is the test's claim about `>` or `>=`; the limit's
  own ADR says which is right.
- The helper's own tests come from an approved list (ADR-0108).
- Built 2026-12-08: the helper, its tests (`tests/test_limit_cases.py`), the
  coding-style line, and the sweep. The sweep's 33 plants left five survivors
  that matter; their tests moved onto the helper: the rescue landing's time
  limit, may-be-flying's and the wait for not flying's status age limits, and
  the landing approach's and the final descent's ends. Two spots stay
  without a test (backlog #190, closed): the velocity uncertainty's age at the
  climb's end, which only picks a warning, and `_wait_until`'s `>=`, whose
  plant hangs on the fake clock rather than passing.
- Glossary: no change.
