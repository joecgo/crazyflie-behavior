# Review queue

Decisions and review findings waiting for my next code review. `/decide`
and `/project-review` add to it as they go; `/review-packet` posts each
decision and finding as a comment on the review's pull request, then empties
all three lists.
One writer at a time (`CLAUDE.md`, "One writer").

## Decisions

One line each: date, ADR link, the choice in a few words.

## Project reviews

One line for each project review, even one that found nothing: date, what it
reviewed (a commit or range, or "uncommitted" and the files), its level, and
`fresh` if it ran.

- 2026-12-04: uncommitted, ADR-0101's build (`safety/safety_layer.py`, `drone/crazyflie/log_blocks.py`, `tests/safety/test_safety_layer.py`); high, `fresh`. 8 findings, no safety or correctness bug.

## Findings

One line each: date, `file:line`, the finding in a few words, its outcome
(fixed in `<hash>`, open, or the user's call).

- 2026-12-04, `safety_layer.py:279`: the velocity check refuses with and without flow, a choice made while building; ADR-0054's status line doesn't name ADR-0101. Joe kept both; ADR-0101 and ADR-0054 say so (uncommitted).
- 2026-12-04, `safety_layer.py:279`: "no fresh velocity estimate" misstates a non-finite value and gives no age (also line 274). Fixed, both checks (uncommitted).
- 2026-12-04, `safety_layer.py:275`: the new comment's "on its own" and "it" are unclear, and it copies the adapter's fact with no pointer. Fixed (uncommitted).
- 2026-12-04, `safety_layer.py:264`: the docstring's "the estimate ... at the reset point" now reads as the velocity estimate. Fixed (uncommitted).
- 2026-12-04, `test_safety_layer.py:910`: `dropped_alone` names the cause, not the value (Q-58); the docstring's "ages". Fixed (uncommitted).
- 2026-12-04, `test_safety_layer.py:913`: "take-off check" and "dropped" aren't glossary terms. The code no longer uses them; Joe OK'd *Take-off rule* as the term, and "dropped" stays plain English (uncommitted).
- 2026-12-04, `docs/glossary.md:162`: *Safety pre-check*'s "missing or stale values" doesn't say the velocity estimate is left out. Fixed with Joe's OK (uncommitted).
- 2026-12-04, `log_blocks.py:289`: the comment's "an estimate", "then" and "can't follow" are unclear (older lines). Fixed (uncommitted).
