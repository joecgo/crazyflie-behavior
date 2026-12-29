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

- 2026-12-29, #216, `loop/tick_logger.py` (not built yet): the tick logger writes the
  flight end's two lines from the plan's values, instead of `plan_tick` returning them as
  log messages.
- 2026-12-29, #216, `loop/tick_step.py:162` (not built yet): the line for an interrupted
  behavior also names the behavior state it was in, so the log shows where a stalled
  behavior was.
- 2026-12-29, #216, `loop/decision_loop.py:17` (not built yet): the decision loop's result
  becomes two classes, `Decided` and `Raised`, in place of one with `decision_or_error`,
  so an error with requests to send can't be built.

## Project reviews

One line for each project review, even one that found nothing: date, what it
reviewed (a commit or range, or "uncommitted" and the files), its level, and
`fresh` if it ran.

## Findings

One line each: date, `file:line`, the finding in a few words, its outcome
(fixed in `<hash>`, open, or the user's call).

- 2026-12-29, `behaviors/behavior.py:75`: the `log_messages` docstring read as if it only
  held failures (Joe, reading pull request #96). Fixed in `30a48b2`.
- 2026-12-29, `loop/tick_logger.py:1`: "just before the send" didn't say what the send is, or
  where to (Joe, on pull request #96). Fixed in `30a48b2`.
- 2026-12-29, `loop/tick_step.py:59`: the docstring's sentences on recording a tick were hard
  to read (Joe, on pull request #96). Fixed in `30a48b2`.
- 2026-12-29, `behaviors/hover_test.py:294`: the hover test's `_Landing` waits on the drone
  with no `deadline`, which ADR-0122 asks for. My call: left as is, and no shared deadline
  check in `Behavior`, unless behaviors turn out to stall in flight. An interrupt signal or
  the low-battery limit still ends the flight.
- 2026-12-29, `safety/requests.py:176`: `Clamped`'s field `as_sent` said how the value is used,
  not what it holds (Joe). Renamed to `move`. A recording's keys are the field names, so the
  format goes to version 9 now (my call, over waiting for #216, which then takes 10). No
  recording needs converting. Fixed in `77cb6e5`.
- 2026-12-29, `safety/safety_layer.py:203`: `case Clamped(as_sent=as_sent):` is hard to read
  (Joe). Now `case Clamped():` and `verdict.move`, here and in `recording/encoding.py`'s
  verdicts, with a rule in the coding style for new code. Fixed in `77cb6e5`.

## Explain-backs

Explain-back questions, asked only in review packets, never in chat.
One bullet each: its number, topic and date, then the question with the code
it needs. What a full answer covers goes in `drafts/explain-back-notes.md`
under the same number. I can answer by number in any work session.

The next one is E86.
