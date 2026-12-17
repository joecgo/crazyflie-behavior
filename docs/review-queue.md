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

- 2026-12-16, [ADR-0120](decisions/0120-the-field-test-apps-stop-and-kill-and-the-emergency-stop-script-are-the-operator-controls.md): the field test app's STOP and KILL and the emergency stop script are the operator controls; no hover, hotkeys, PS5 controller or kill latch (Joe). Partly superseding ADR-0013 and ADR-0027, not fully: Claude's detail.
- 2026-12-17, [ADR-0121](decisions/0121-take-off-and-landing-events-reach-the-recording-through-a-drone-interface-method-read-after-the-send.md): take-off and landing events reach the recording through a drone interface method read after the send; phase starts and ends and how touchdown happened; format version 3; the Dec 15 recordings converted once. Not built yet (#206, #207).

## Project reviews

One line for each project review, even one that found nothing: date, what it
reviewed (a commit or range, or "uncommitted" and the files), its level, and
`fresh` if it ran.

- 2026-12-16, uncommitted: `safety/safety_layer.py` (docstring only: the "land now" and "hover" to-do removed, ADR-0120), `docs/glossary.md`, `README.md`. Run inline by its steps, level low (no code changed), no `/code-review` subagents; one finding.

## Findings

One line each: date, `file:line`, the finding in a few words, its outcome
(fixed in `<hash>`, open, or the user's call).

- 2026-12-16, `README.md:165`: the hardware list still offered a PS5 controller for the operator controls, which ADR-0120 drops (Q-35). Fixed in the same commit.

## Explain-backs

Explain-back questions, asked only in review packets, never in chat.
One bullet each: its number, topic and date, then the question with the code
it needs. What a full answer covers goes in `drafts/explain-back-notes.md`
under the same number. I can answer by number in any work session.

The next one is E63.
