# Review queue

Decisions and review findings waiting for my next code review. `/decide`
and `/project-review` add to it as they go; `/review-packet` posts each
decision and finding as a comment on the review's pull request, then empties
all three lists.
One writer at a time (`CLAUDE.md`, "One writer").

## Decisions

One line each: date, ADR link, the choice in a few words.

- 2026-12-03, no ADR ([coding style](coding-style.md), "Module boundaries"): no global data; data that changes belongs to a class, and a helper that keeps none needn't be in one.

## Project reviews

One line for each project review, even one that found nothing: date, what it
reviewed (a commit or range, or "uncommitted" and the files), its level, and
`fresh` if it ran.

## Findings

One line each: date, `file:line`, the finding in a few words, its outcome
(fixed in `<hash>`, open, or the user's call).
