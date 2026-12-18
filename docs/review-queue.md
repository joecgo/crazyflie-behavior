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

## Project reviews

One line for each project review, even one that found nothing: date, what it
reviewed (a commit or range, or "uncommitted" and the files), its level, and
`fresh` if it ran.

- 2026-12-16, uncommitted: `safety/safety_layer.py` (docstring only: the "land now" and "hover" to-do removed, ADR-0120), `docs/glossary.md`, `README.md`. Run inline by its steps, level low (no code changed), no `/code-review` subagents; one finding.
- 2026-12-17, pull request #76 (`6294e83`): `docs/choosing-what-to-test.md`, `docs/coding-style.md`, `CLAUDE.md`, `README.md`. Run inline by its steps, level low (docs only), no `/code-review` subagents; six findings, one of them wrong.

## Findings

One line each: date, `file:line`, the finding in a few words, its outcome
(fixed in `<hash>`, open, or the user's call).

- 2026-12-16, `README.md:165`: the hardware list still offered a PS5 controller for the operator controls, which ADR-0120 drops (Q-35). Fixed in the same commit.
- 2026-12-17, `docs/choosing-what-to-test.md:25`: credited ADR-0076 for the sim clock, which ADR-0009 made. Fixed in the commit after `6294e83`.
- 2026-12-17, `docs/choosing-what-to-test.md`: "contract test", "invariant" and "costly decision" had no glossary rows (Q-38). Rows added in the commit after `6294e83` (Joe).
- 2026-12-17, `docs/choosing-what-to-test.md:123`: "When to delete a test" read as a call to prune old tests. A note at the top and a line in that section say existing tests stay (Joe). Fixed in the commit after `6294e83`.
- 2026-12-17, `docs/choosing-what-to-test.md:119`: the table quoted the sim time limit's 120 s, and "isn't used yet" (Q-46). Fixed in the commit after `6294e83`.
- 2026-12-17, `docs/choosing-what-to-test.md:121`: the review said the unplugged-radio example was a bench test, not a field test. Wrong: the unplug probe was the Bench field test of Airworthy 1, and the glossary counts Bench as a field test. Left as it was.
- 2026-12-17, `docs/choosing-what-to-test.md:142`: test list entries didn't show each test's kind or check, which questions 2 and 5 need. Advice added in the commit after `6294e83` (Joe).

## Explain-backs

Explain-back questions, asked only in review packets, never in chat.
One bullet each: its number, topic and date, then the question with the code
it needs. What a full answer covers goes in `drafts/explain-back-notes.md`
under the same number. I can answer by number in any work session.

The next one is E63.
