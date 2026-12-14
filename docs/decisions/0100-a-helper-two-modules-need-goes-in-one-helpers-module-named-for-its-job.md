# 0100: A helper two modules need goes in one helpers module, named for its one job

- **Status:** Accepted. Amended by [ADR-0111](0111-once-per-streak-log-lines-use-a-streak-helper-in-log-helpers.md)
  (2026-12-07): `log_helpers.py`'s job widens to when a once-per-streak line comes, with `Streak`.
- **Date:** 2026-12-03
- **Origin:** Mine: the rule came from my review of pull request #31, where the adapter and the bench program each kept a copy of one helper. Recording it as an ADR, so `ARCHITECTURE.md` can cite one, was an AI recommendation accepted.

## Context

`adapter.py` and `programs/bench.py` each had a private `_yes_no` that put a
bool into words for a log message. The coding style had no rule for where a
helper two modules need should live, and `ARCHITECTURE.md` changes only with
the ADR behind it.

## Options considered

- **A. A copy in each module:** no new module, but the copies drift apart.
- **B. One catch-all module, such as `utils.py`:** one place, but unrelated
  helpers collect in it, and its imports grow with them.
- **C. One module per job, named for it and ending in `helpers`:** each holds
  the helpers for one job and imports only what that job needs.

## Decision

C. A helper moves into a helpers module as soon as a second module is about
to need it, never a copy in each. Each helpers module is named for its one
job and ends in `helpers`; there's no `utils.py`. It gets its rows in
`ARCHITECTURE.md`: what it owns, and what it may import.

The first is `log_helpers.py`, at the package root: helpers that put values
into words for log messages, starting with `get_yes_or_no` (now `format_yes_or_no`). It imports nothing
from the project, so every layer may use it.

## Consequences

- The adapter and the bench program call `log_helpers.get_yes_or_no`.
- A fitness function fails if `log_helpers.py` imports anything from the
  project.
- `docs/coding-style.md` keeps the rule's wording and points here.
- No glossary change.
