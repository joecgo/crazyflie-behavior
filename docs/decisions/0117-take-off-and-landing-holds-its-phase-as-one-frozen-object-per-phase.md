# 0117: Take-off and landing holds its phase as one frozen object per phase

- **Status:** Accepted. To be amended by [ADR-0125](0125-behaviors-run-take-off-and-landing-as-pure-functions-and-the-snapshot-carries-the-flight-state.md), step 2 (2026-12-19): no mutable touchdown detector.
- **Date:** 2026-12-11
- **Origin:** Mixed: one state object per phase was Claude's recommendation
  (the 2026-11-13 code recommendations), and so were one field, the touchdown
  detector staying a field, and the transcripts restored for the change.
  The getter for the tests, in place of reading private state, was mine.

## Context

`TakeOffAndLanding` (ADR-0093) keeps six loose fields for its phases:
`_is_in_initial_climb`, `_take_off_height`, `_landing_phase`,
`_landing_approach_ends_at`, `_is_final_descent_level` and
`_final_descent_deadline`. Four are documented as "meaningful while" a phase
holds, and nothing stops code from reading one outside it, where it holds a
leftover value. Backlog #160 (closed) asked for one state object per phase.

## Options considered

- **A. One field:** `_phase` is `_InitialClimb | _LandingApproach |
  _FinalDescent | None`, each a frozen dataclass holding only its own values,
  and `update()` matches on it. Climbing and landing at once can't be
  written down. Needs a glossary term.
- **B. Two fields:** an initial climb field and a landing phase field. Matches
  the glossary's *Landing phase*, but climbing and landing at once stays
  possible, guarded by each transition clearing the other field, as now.

## Decision

**A, one field.** A transition replaces the whole object, so no value outlives
its phase, and a landing during the initial climb becomes one assignment.

- **The touchdown detector stays a field.** It carries the initial climb's
  readings into the final descent (ADR-0049) and changes with each reading,
  so it can't live in a frozen phase object (ADR-0018), and no transition can
  drop it.
- **A getter for the tests:** `landing_approach_ends_at`, a read-only property
  returning `None` outside the landing approach, like the part's `is_landing`.
  Two tests in `test_adapter_landing.py` read it in place of the private
  field. Only tests use it.
- **The safety net:** before the change, the three transcript tests ADR-0093
  cut (a landing during the initial climb, a landing with no usable down
  range, `disconnect()` while flying) are restored and their transcripts
  written on the code before the change. All five pass after it; then the
  three are deleted again, as ADR-0093 says, and never committed.
- A logic change, not a move: sends and their order don't change.

## Failure modes

- **A transition that doesn't set the phase:** "may be flying" stays wrong,
  or the final descent has no time limit. Every transition is one
  assignment, and the five transcripts and the unit tests compare each send.
- **The climb's readings lost:** a final descent started during the initial
  climb would take a time limit from too short a height. The detector isn't
  in a phase object, so a transition can't drop it.
- **Never:** the motors stop before touchdown is confirmed or the final
  descent's time limit is up.
- **Always eventually:** a final descent ends in a motor stop, by touchdown
  or its time limit.

## Consequences

- Easier: each phase's values are in one place, and `match` shows every
  phase's handling side by side; #159 (closed) (the mock runs this code) starts from it.
- Harder: one more property that only tests read.
- Glossary: *Take-off and landing phase* added; *Landing phase* unchanged.
- Built in `take_off_and_landing.py`, with two unit tests: a landing
  cancelled during the initial climb keeps the climb (no adapter command
  reaches that), and the getter is None outside a landing approach.
