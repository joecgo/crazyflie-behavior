# 0130: The safety rules live in a module that only decides, and the safety layer acts on their answers

- **Status:** Accepted. Amends [ADR-0124](0124-the-safety-layers-rules-become-rule-lists-and-one-shared-check-finds-a-missing-stale-or-non-finite-value.md) (where the rule lists live) and [ADR-0030](0030-minimal-safety-layer-for-first-flight.md) (the safety layer's code is two modules). Amended by [ADR-0132](0132-behaviors-and-the-safety-rules-decide-from-one-tick-context-the-snapshot-the-flight-state-and-the-limits.md) (2026-12-22, not built): the rules take the tick context, `SafetyTuning` moves to `safety/limits.py`, and a behavior may import that module and `safety/tick_context.py` too.
- **Date:** 2026-12-22
- **Origin:** Mixed. Keeping policy and execution apart, beyond the rule lists: mine. I asked Gemini for help with the split, and the specific ideas came from it: a module of pure rules, a module that acts on them, and rule tests that need no mocks. Moving the rules to a file of their own was also an AI recommendation, and so was keeping the names `requests.py` and `safety_layer.py`; both accepted.

## Context

ADR-0124 made the safety rules small functions in lists, but they still shared
`safety_layer.py` with the code that fills the command slots, logs and sends.
Only review kept a rule from logging or sending, and the rules' tests sat among
tests that need a mock drone.

## Options considered

- **A. A module for the rules, `safety/rules.py` (chosen).** It only decides,
  and `safety_layer.py` acts on its answers. One more module boundary.
- **B. One file, with the rules in a section of their own.** No boundary to
  keep, but nothing stops a rule from logging or sending.
- **C. A, with `requests.py` renamed `types.py` and `safety_layer.py` renamed
  `layer.py`,** as Gemini's layout has it. Both files already do those jobs, so
  the rename would change about 30 files' imports for names that say less.

## Decision

**A.**

- **`rules.py` only decides:** the safety pre-check, the judging of command
  requests, their rule lists and `SafetyTuning`. A snapshot and the limits go
  in; reasons or a verdict come out. It never logs, sends, waits, reads a clock
  or keeps anything.
- **`safety_layer.py` acts on the answers:** the command slots, the flight end,
  the sends and the log lines. It still refuses a request itself once the
  flight is over, or before any safety pre-check: that depends on its own
  state, not on the snapshot.
- **`requests.py` keeps the types both share,** and stays the only safety
  module a behavior may import (ADR-0008).
- **Two fitness functions keep it so.** One lists what `rules.py` imports, so
  adding a logger or a clock fails it. The one on who sends drone commands now
  exempts only `safety_layer.py`, not all of `safety/`, and a new test fails if a
  drone command is left out of its list.

## Failure modes

- **Inputs:** nothing changes. The functions moved as they were.
- **Backups:** none change.
- **Never:** a rule that logs, sends a command, keeps state or waits (ADR-0124).
- **Always eventually:** a failed safety pre-check still ends with the drone
  landed and its motors off (ADR-0030).

## Consequences

- Easier: the rules' tests are values in and out, with no mock drone.
- Harder: to see why a request was refused, a reader goes from
  `safety_layer.py` to `rules.py`.
- Three tests the shared check made redundant are gone: the missing-value table
  covers their cases (ADR-0108). So is ADR-0042's, on a value newer than its
  snapshot, which ADR-0046 made impossible.
- Deciding and acting still share branches elsewhere, and accepted ADRs already
  part them: the behaviors (ADR-0128), the lines logged once per streak
  (ADR-0129), the tick step's loose fields (ADR-0127), and the climb and
  descent (ADR-0125).
- Follow-up, with ADR-0125's step 2 (backlog #215): an initial climb that has
  to end logs "Landing." before it's known whether the drone may be flying. On
  the floor, only the motors stop.
- `ARCHITECTURE.md` gets rows for `rules.py`.
- Glossary: *Rule list* said where the lists are, on my OK. I took that out
  again on 2026-12-23, so the row needs no update with each new use.
