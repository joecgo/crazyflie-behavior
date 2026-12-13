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

## Project reviews

One line for each project review, even one that found nothing: date, what it
reviewed (a commit or range, or "uncommitted" and the files), its level, and
`fresh` if it ran.

## Findings

One line each: date, `file:line`, the finding in a few words, its outcome
(fixed in `<hash>`, open, or the user's call).

- 2026-12-13, the 15 findings left open in pull request #48: 13 fixed at my request, uncommitted (docstrings and comments reworded; `tools/tour_numbers.py`'s functions named with verbs; `is_ignored_while_crossing_the_bad_flow_zone` → `log_if_ignored_while_crossing_the_bad_flow_zone`, `_has_fault_started` → `_update_fault_trigger`, `Streak.starts` → `Streak.start`; `TOUCHDOWN_POLL_PERIOD` → `LANDING_AT_DISCONNECT_PASS_PERIOD`; private names in `log_blocks.py`, `mock_adapter.py` and `hover_test.py`). Not done: the two glossary findings (my OK on the text first), `update_take_off_and_landing` running the take-off block's tick work (an interface change), `SafetyEvents`' docstring, and the "dropped state packets" log line, which a test asserts.

## Explain-backs

Explain-back questions, asked only in review packets, never in chat.
One bullet each: its number, topic and date, then the question with the code
it needs. What a full answer covers goes in `drafts/explain-back-notes.md`
under the same number. I can answer by number in any work session.

None waiting.

The next one is E60.
