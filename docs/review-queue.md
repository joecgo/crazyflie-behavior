# Review queue

Decisions and review findings waiting for my next code review. `/decide`
and `/project-review` add to it as they go; `/review-packet` posts each
decision and finding as a comment on the review's pull request, then empties
all three lists.
One writer at a time (`CLAUDE.md`, "One writer").

## Decisions

One line each: date, ADR link, `file:line` where it shows in the code (when
it has one), and the choice in a few words. A choice made while building says
how it was made: decided while building (my call), kept as built (a choice I
left unticked or skipped), or Claude's detail.


## Project reviews

One line for each project review, even one that found nothing: date, what it
reviewed (a commit or range, or "uncommitted" and the files), its level, and
`fresh` if it ran.

- 2026-12-07: uncommitted (`safety_layer.py`, `tests/safety/test_safety_layer.py`, `tests/safety/test_missing_value_table.py`, ADR-0110 and its records), high. Six findings: one older safety bug outside the change, five nits.
- 2026-12-07: uncommitted, the review's fix lines (`touchdown.py`, `take_off_and_landing.py`, `tests/drone/crazyflie/test_touchdown.py`), low. One nit.


## Findings

One line each: date, `file:line`, the finding in a few words, its outcome
(fixed in `<hash>`, open, or the user's call).

- 2026-12-07: `src/crazyflie_behavior/drone/crazyflie/touchdown.py:68`, older: a NaN down range counts as touchdown during a landing, and +inf makes the final descent's time limit infinite; can't happen today (integer millimeters; the mock doesn't run this code until #159). Fixed (uncommitted): `fresh_down_distance()` drops it, ADR-0110, M-376.
- 2026-12-07: ADR-0110 line 57, the Failure modes line says a non-finite down range on the floor only refuses a take-off; the pre-check fails and the flight ends (Q-24). Fixed (uncommitted), M-377.
- 2026-12-07: ADR-0110 lines 52 and 60 overclaim: a stale previous battery voltage passes the pre-check (ADR-0069); `ARCHITECTURE.md:211` too. Fixed (uncommitted) in both, Joe's OK for `ARCHITECTURE.md`, M-377.
- 2026-12-07: `tests/safety/test_missing_value_table.py:157`, the completeness test doesn't require a not-finite row. Fixed (uncommitted): required unless `NO_NOT_FINITE_ROW` gives a reason, M-378.
- 2026-12-07: `tests/safety/test_missing_value_table.py:59`, *missing-value table* isn't in the glossary (Q-38). Fixed (uncommitted): row added with Joe's OK, M-379.
- 2026-12-07: `tests/safety/test_missing_value_table.py:134`, local names `holder`, `stamped`, `changed`, `detail` (Q-58). Fixed (uncommitted): `field_value`, `original`, `replacement`, `not_finite_shown`, M-379.
- 2026-12-07: `src/crazyflie_behavior/drone/crazyflie/take_off_and_landing.py:400`, "fresh" in `fresh_down_distance()` and the high-level final descent's log line now also means finite (Q-43). Open: Joe's call.
