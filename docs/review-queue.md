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

- 2026-12-09, [ADR-0115](decisions/0115-tuning-values-are-grouped-with-their-owners-passed-in-and-logged-at-start-up-and-in-the-recordings-header.md), `src/crazyflie_behavior/programs/start_up.py:164`: the log gives each tuning value its own line under its group's name (my call).
- 2026-12-09, [ADR-0115](decisions/0115-tuning-values-are-grouped-with-their-owners-passed-in-and-logged-at-start-up-and-in-the-recordings-header.md): phase 3 (per-run overrides) comes next after phase 2, with its own ADR once I've approved phases 1 and 2 (my call).
- 2026-12-11, [ADR-0034](decisions/0034-recorded-flights-as-json-lines.md), `src/crazyflie_behavior/recording/encoding.py:609`: a reader refuses any recording format version but its own; amended there rather than in a new ADR, a one-time exception (my call).

## Project reviews

One line for each project review, even one that found nothing: date, what it
reviewed (a commit or range, or "uncommitted" and the files), its level, and
`fresh` if it ran.

## Findings

One line each: date, `file:line`, the finding in a few words, its outcome
(fixed in `<hash>`, open, or the user's call).

## Explain-backs

Explain-back questions that didn't fit in the work session they came up in.
One bullet each: its number, topic and date, then the question with the code
it needs. What a full answer covers goes in `drafts/explain-back-notes.md`
under the same number. I can answer by number in any work session.

The next one is E55.
