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

- 2026-12-25, #215, `src/crazyflie_behavior/flight_state.py:169`: the final descent's time limit uses the highest down range of the last 1 to 2 s, kept as two blocks' highest values, not the flight's highest (my call, reviewing #90). One false high reading no longer lasts the whole flight. Format version 5.
- 2026-12-25, #215, `src/crazyflie_behavior/safety/limits.py:59`: `Limits` is now `DecisionTuning`, read as `tick.tuning`, since it holds more than limits (my call, reviewing #90).
- 2026-12-25, `src/crazyflie_behavior/programs/tuning_values.py:21`: `SharedTuning` is now `SharedFlightTuning`, the part of `FlightTuning` every program shares (my call, reviewing #90).
- 2026-12-25: the three mistakes logs and the glossary's Mistake ID entry are deleted, with the IDs the skills cited (my call). The ADRs, the work log and `REVIEW.md` keep theirs as history.
- 2026-12-25, `src/crazyflie_behavior/safety/tick_context.py:21`: `may_be_flying` is now `is_possibly_flying`, since a bool asks a question. The tick context holds only facts: its two properties are gone, `is_possibly_flying_this_tick(tick)` replaces one and the rule calls `is_in_initial_climb` directly, so `rules.py` may import `flight_state` (my call, reviewing #90).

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

The next one is E75.
