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

- 2026-12-07: [ADR-0111](decisions/0111-once-per-streak-log-lines-use-a-streak-helper-in-log-helpers.md), `src/crazyflie_behavior/log_helpers.py:10`: `Streak` goes in the shared `log_helpers.py`, amending ADR-0100 (my call; Claude recommended the Crazyflie adapter). No test of its own: the four call sites' tests caught both plants (my call).
- 2026-12-07: [ADR-0111](decisions/0111-once-per-streak-log-lines-use-a-streak-helper-in-log-helpers.md), `src/crazyflie_behavior/drone/crazyflie/adapter.py:120`: the `Streak` attributes' names (`_ignored_hover_streak`, `_ignored_estimate_reset_streak`, `_skipped_buzzer_command_streak`, `_ignored_command_streak`) and the shorter end-of-streak comments (Claude's detail, kept: my call).
- 2026-12-07: [ADR-0112](decisions/0112-fault-drones-go-in-programs-faults-on-a-faultdrone-base-class.md), `src/crazyflie_behavior/programs/faults/fault_drone.py:8`: fault drones go in `programs/faults/` on a `FaultDrone` base class, made now rather than with the second fault (Claude's recommendation, accepted); only a listed set of programs imports from `faults/` (Claude's recommendation, accepted); the name `FaultDrone`, after its purpose (my call). How Flow cut reaches its parameter stays open in #44.
- 2026-12-07: [ADR-0112](decisions/0112-fault-drones-go-in-programs-faults-on-a-faultdrone-base-class.md), `src/crazyflie_behavior/programs/faults/forged_low_battery.py:83`: the forged low battery drone calls `super()`, not `self._drone`, so its calls go through `FaultDrone` (Claude's detail, kept: my call).
- 2026-12-07: [ADR-0112](decisions/0112-fault-drones-go-in-programs-faults-on-a-faultdrone-base-class.md), `tests/architecture/test_import_rules.py:157`: the `imports_faults` helper, the recording rule's two checks for the faults package; the names `FAULTS_ROOT`, `FAULTS_PACKAGE`, `FAULT_IMPORTERS` (Claude's detail, kept: my call).
- 2026-12-07: [ADR-0112](decisions/0112-fault-drones-go-in-programs-faults-on-a-faultdrone-base-class.md), `tests/programs/faults/test_fault_drone.py:13`: a module-level check that the interface's method list isn't empty, which would skip the test, not fail it; the moved test file's name `test_forged_low_battery.py` (Claude's detail, kept: my call). The new test that a snapshot comes back was dropped (my call, ADR-0108): 23 tests caught its plant too.


## Project reviews

One line for each project review, even one that found nothing: date, what it
reviewed (a commit or range, or "uncommitted" and the files), its level, and
`fresh` if it ran.

- 2026-12-07: uncommitted (`log_helpers.py`, `adapter.py`, `commands.py`, `take_off_and_landing.py`, ADR-0111 and its records), high. `fresh` skipped (my call, to save usage; tier 1 asks for it). Five findings: one older gap, four nits.
- 2026-12-07: uncommitted (ADR-0112's `programs/faults/`, its tests and fitness functions; the take-off fix lines in `adapter.py` and their test), high, no `fresh`. The bug pass was read inline, without running `/code-review`, to save usage. One nit.

## Findings

One line each: date, `file:line`, the finding in a few words, its outcome
(fixed in `<hash>`, open, or the user's call).

- 2026-12-07: `src/crazyflie_behavior/drone/crazyflie/adapter.py:332`, older: a take-off doesn't end the ignored-estimate-reset streak, so a reset ignored after a later take-off logs nothing (ADR-0020, Q-18). Fixed (uncommitted): a take-off ends it, with `test_a_take_off_ends_the_streak_of_ignored_estimate_resets`; M-386.
- 2026-12-07: `src/crazyflie_behavior/log_helpers.py:16`, `Streak.starts()` changes state under a query-like name (coding style, Q-34); also the older `is_ignored_while_crossing_the_bad_flow_zone`. Withdrawn for `starts()`: it names the state change, it isn't a query (my reading of the rule; M-385). Open for the older `is_ignored_while_crossing_the_bad_flow_zone`, a query's name on a function that logs and moves the streak on.
- 2026-12-07: `docs/decisions/README.md:128`, ADR-0111's Built column says 'Yes', not 'Yes, no test cites it' (Q-39). Fixed (uncommitted) by the take-off fix's test, which cites ADR-0111, so 'Yes' holds.
- 2026-12-07: `docs/next-up.md:138`, says the review queue is empty; it holds ADR-0111's decisions (M-383's pattern). Fixed (uncommitted); M-384.
- 2026-12-07: ADR-0111, its rule has no fitness function and doesn't say it's review-only (Q-32). Dropped (my call): a convention, not a structural rule, so no fitness function and no backlog row.
- 2026-12-07: `docs/decisions/0008-drone-interface.md:3`, ADR-0008's and ADR-0030's status lines still name a one-file commands exemption; ADR-0112 widens it to `programs/faults/` and marks only ADR-0041. Open.
