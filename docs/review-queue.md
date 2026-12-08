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

- 2026-12-08: [ADR-0113](decisions/0113-safety-code-limit-tests-use-a-limit-cases-helper-and-the-time-limits-get-one-sweep.md), no code yet: safety-code limit tests use `limit_cases` (just under, at, just over); a time limit's step is 0.01 s; one sweep of the time limits; no fitness function. Built 2026-12-08.
- 2026-12-08: ADR-0113, `tests/limit_test_helpers.py:21` and `:34`: two functions, `limit_cases(limit, step=...)` and `limit_cases_in_seconds(limit)`, so a time limit can't get the wrong step; the names show one is a variation of the other. Decided while building (my call, after first asking for one function with a default).
- 2026-12-08: ADR-0113, `tests/test_limit_cases.py`: the helper's tests are named after the function, not the module. Decided while building (my call).
- 2026-12-08: ADR-0113, `tests/drone/crazyflie/test_adapter_landing.py` and `test_take_off_and_landing.py`: a limit worked out while the test runs (the landing approach's end, the final descent's deadline) uses `limit_cases_in_seconds(0.0)` as times past it, the sum written in the code's order so "at the limit" is exact. Claude's detail, kept (my call).
- 2026-12-08: ADR-0113, `tests/drone/crazyflie/test_adapter_landing.py`: each status age limit's pair of tests merged into one on the helper's three cases, renamed. Claude's detail, kept (my call).
- 2026-12-08: ADR-0113, `tests/limit_test_helpers.py:12`: `ParameterSet` imported from pytest's private `_pytest.mark.structures`, as pytest doesn't export it. Claude's detail.

## Project reviews

One line for each project review, even one that found nothing: date, what it
reviewed (a commit or range, or "uncommitted" and the files), its level, and
`fresh` if it ran.

- 2026-12-07: uncommitted, pull request #39's fixes (`adapter.py`, `take_off_and_landing.py`, `log_helpers.py`, two tests, `ARCHITECTURE.md`, the glossary, ADR-0008, ADR-0030, the facts register), low, no `fresh`. The bug pass was read inline, without running `/code-review`, to save extra usage. No findings.

## Findings

One line each: date, `file:line`, the finding in a few words, its outcome
(fixed in `<hash>`, open, or the user's call).

- 2026-12-07: `src/crazyflie_behavior/drone/crazyflie/adapter.py:280`: a take-off while flying ended the estimate-reset streak. Fixed: only a take-off that starts an initial climb ends it (Joe: fix as recommended); M-395.
- 2026-12-07: `tests/programs/faults/test_fault_drone.py:24`: checked the named call, not that it was the only one. Fixed: compares `mock_calls`; M-394.
- 2026-12-07: `src/crazyflie_behavior/log_helpers.py:23` and the glossary's *Streak*: left out the events that end a streak. Fixed, glossary with Joe's OK, citing ADR-0111; M-393.
- 2026-12-07: `src/crazyflie_behavior/drone/crazyflie/take_off_and_landing.py:256`: "this command goes through". Fixed: "not ignored for the bad-flow zone"; M-392.
- 2026-12-07: `ARCHITECTURE.md:151`: "today the failsafe program". Fixed: "the programs the fitness function lists"; M-391.
- 2026-12-07: `docs/decisions/0008-drone-interface.md:3`, ADR-0008's and ADR-0030's status lines named a one-file exemption. Fixed: each says ADR-0112 widens it; M-390.
- 2026-12-07: `tests/programs/faults/test_fault_drone.py:13`: pytest's empty parameter set had no facts register row. Fixed: row added; M-389.
- 2026-12-07: `src/crazyflie_behavior/programs/faults/forged_low_battery.py:102`, older: the take-off height is saved before the wrapped drone decides. Open: the interface doesn't say whether a take-off was ignored, and the failsafe test can't reach it.
- 2026-12-07: `src/crazyflie_behavior/programs/faults/fault_drone.py:33`, moved code: the copied `yaw_rate_rad_per_s = 0.0` default hides the wrapped drone's own. Open: no fix was recommended.
- 2026-12-07: `src/crazyflie_behavior/drone/crazyflie/take_off_and_landing.py:246`, older: `is_ignored_while_crossing_the_bad_flow_zone` is named like a query but logs and moves the streak on. Open: no fix was recommended.
