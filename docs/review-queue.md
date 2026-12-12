# Review queue

Decisions, review findings and explain-backs waiting for my next code
review. `/decide` and `/project-review` add to it as they go;
`/review-packet` posts each decision and finding as a comment on the review's
pull request, puts the explain-backs in the review packet, then empties all
four lists.
One writer at a time (`CLAUDE.md`, "One writer").

## Decisions

One line each: date, ADR link, `file:line` where it shows in the code (when
it has one), and the choice in a few words. A choice made while building says
how it was made: decided while building (my call), kept as built (a choice I
left unticked or skipped), or Claude's detail.

- 2026-12-11, [ADR-0117](decisions/0117-take-off-and-landing-holds-its-phase-as-one-frozen-object-per-phase.md): take-off and landing holds its phase in one field, one frozen object per phase; the touchdown detector stays a field; a getter, `landing_approach_ends_at`, for the two tests that read the private field (your idea); the three cut transcripts restored for the change, then deleted. In `src/crazyflie_behavior/drone/crazyflie/take_off_and_landing.py:54`.
- 2026-12-11, [ADR-0117](decisions/0117-take-off-and-landing-holds-its-phase-as-one-frozen-object-per-phase.md), `take_off_and_landing.py:242`: `cancel_landing()` leaves an initial climb alone, as before, with a unit test (decided while building, your call).
- 2026-12-11, [ADR-0117](decisions/0117-take-off-and-landing-holds-its-phase-as-one-frozen-object-per-phase.md), `take_off_and_landing.py`: one update method per phase, each handed its phase object by `update()`'s `match` (decided while building, your call); `ARCHITECTURE.md` section 2's example now names the take-off and landing phase (your call).

## Project reviews

One line for each project review, even one that found nothing: date, what it
reviewed (a commit or range, or "uncommitted" and the files), its level, and
`fresh` if it ran.

- 2026-12-12: uncommitted, ADR-0117's build (`take_off_and_landing.py`, its two test files, the glossary, `ARCHITECTURE.md`, the ADR, index, backlog, next-up and this queue). High, not max: Joe's call. No `fresh`: it wasn't run. Tests, ruff and pyright pass; both new tests caught their planted bug alone. Six findings, no correctness bugs: the sends match the old code on every path.

## Findings

One line each: date, `file:line`, the finding in a few words, its outcome
(fixed in `<hash>`, open, or the user's call).

- 2026-12-12: `glossary.md:157`: *Take-off and landing phase*'s "one of the last two" reads as the final descent or none, and disagrees with *Landing phase* (Q-38, Q-40). Fixed in `415e72c`.
- 2026-12-12: `take_off_and_landing.py:55`: `_Phase`'s "or None between them" is unclear, and the glossary makes none one of the phase's values. Fixed in `415e72c`.
- 2026-12-12: `take_off_and_landing.py:212`: `update()` calls the touchdown detector's `observe` for two phases, `_update_initial_climb` inside itself for the third. Fixed in `415e72c`.
- 2026-12-12: `take_off_and_landing.py:122`: the getter's docstring (and `ends_at`'s) says "backup", the glossary "backup time" (Q-38). Fixed in `415e72c`.
- 2026-12-12: `decision-backlog.md:87`: #180 misses the tour's `_update_landing()` excerpt (`adapter.html:741`), which this change removes (Q-35). Fixed in `415e72c`.
- 2026-12-12: `next-up.md:14`: "Uncommitted: nothing" and the 2026-12-09 date are stale. Fixed in `415e72c`.

## Explain-backs

Explain-back questions, asked only in review packets, never in chat.
One bullet each: its number, topic and date, then the question with the code
it needs. What a full answer covers goes in `drafts/explain-back-notes.md`
under the same number. I can answer by number in any work session.

None waiting.

The next one is E59.
