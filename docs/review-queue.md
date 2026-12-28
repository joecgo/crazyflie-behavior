# Review queue

Decisions, review findings and explain-backs waiting for my next code
review. `/decide` and `/project-review` add to it as they go;
`/review-packet` posts each decision and finding as a comment on the review's
pull request, puts the explain-backs in the review packet, then empties all
four lists.
One writer at a time (`CLAUDE.md`, "One writer").

## Decisions

One line each: date, backlog number, `file:line` where it shows in the code
(when it has one), and the choice and why in a few words. A choice made while building says
how it was made: decided while building (my call), kept as built (a choice I
left unticked or skipped), or Claude's detail.

- 2026-12-28, #218, `loop/decision_loop.py` (not built yet): the decision loop is one
  pure function in a module of its own, which can't import the drone, `logging` or the
  recorder.
- 2026-12-28, #218, `safety/safety_layer.py` (not built yet): `send(judged_requests)`
  replaces `request()` and the command slots, for less state before #216 removes the class.
  It trusts the loop, and a fitness function checks that only the loop calls this code.
- 2026-12-28, #218, `safety/rules.py` (not built yet): `judge` doesn't get the flight end
  reason until #216, since a behavior never runs after a flight end.
- 2026-12-28, #218, `recording/recorder.py` (not built yet): one `record_tick` call a tick,
  with every attempt's judged requests.
- 2026-12-28, #218, `tests/`: 45 tests go. Their code goes, another test catches the same
  bugs, or a new test takes over.

## Project reviews

One line for each project review, even one that found nothing: date, what it
reviewed (a commit or range, or "uncommitted" and the files), its level, and
`fresh` if it ran.

## Findings

One line each: date, `file:line`, the finding in a few words, its outcome
(fixed in `<hash>`, open, or the user's call).

## Explain-backs

Explain-back questions, asked only in review packets, never in chat.
One bullet each: its number, topic and date, then the question with the code
it needs. What a full answer covers goes in `drafts/explain-back-notes.md`
under the same number. I can answer by number in any work session.

The next one is E84.
