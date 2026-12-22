# 0111: Once-per-streak log lines use a `Streak` helper in `log_helpers.py`

- **Status:** Accepted. Amended by [ADR-0129](0129-a-tick-logger-writes-a-ticks-messages-just-before-the-send-and-refusals-once-per-streak.md) (2026-12-22, not built): the command slot no longer keeps its own streak code; the tick logger works out its streaks.
- **Date:** 2026-12-07
- **Origin:** Mixed. The `Streak` helper: an AI recommendation (C9 of the
  2026-11-13 codebase review) that Joe kept on 2026-11-21. Putting it in the
  shared `log_helpers.py`: Joe's choice, overriding an AI recommendation (a
  module inside the Crazyflie adapter). No test of its own: Joe's choice,
  overriding an AI recommendation.

## Context

Four log lines in the Crazyflie adapter come once per streak: an ignored
hover, an ignored estimate reset, a skipped buzzer command, and a command
ignored while crossing the bad-flow zone. Each hand-wrote the same flag, set
on the first and cleared when the condition stops holding. A streak that never
ended was M-074. Backlog #182 (closed).

## Options considered

- **A. Inside the Crazyflie adapter:** where all four users are, with no
  shared surface. A module of its own there would need a name ending in
  `helpers` (ADR-0100).
- **B. In `log_helpers.py`:** the helpers module the drone package and the
  programs already share, which imports nothing from the project. Any layer
  can use it, but its one job widens.

## Decision

B. `Streak` goes in `log_helpers.py`: `starts()` (now `start()`) is true only the first time
in a streak, and `end()` is called each time the condition doesn't hold. The
four flags use it. A take-off ends the ignored-estimate-reset streak, as it
already ended the hover streak: each take-off opens a new window where a reset
is ignored (the project review's finding, M-386).

This amends [ADR-0100](0100-a-helper-two-modules-need-goes-in-one-helpers-module-named-for-its-job.md):
`log_helpers.py`'s one job is now helpers for log messages, their words and
when a once-per-streak line comes. It still imports nothing from the project.

Two once-per-streak warnings keep their own code. `log_blocks.py`'s count of
dropped state packets also logs how many were dropped when the streak ends.
The safety layer's `_CommandSlot` counts its streak in ticks: it ends only
after a whole tick with no replacement.

## Consequences

- `Streak` has no test of its own. The four call sites' tests guard it: on
  2026-12-07 they caught both planted bugs (`end()` doesn't clear: 3 tests
  fail; `starts()` always true: 5 tests fail).
  `test_a_take_off_ends_the_streak_of_ignored_estimate_resets` guards the
  take-off's end.
- Accepted risk: `log_helpers.py` now holds state as well as words, so its job
  is wider than the one ADR-0100 named.
- `ARCHITECTURE.md`'s `log_helpers.py` row names both helpers.
- No glossary change: *Streak* is already there.
