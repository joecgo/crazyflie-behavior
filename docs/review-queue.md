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

- 2026-12-27, no backlog number, `src/crazyflie_behavior/flight_state.py`, `get_highest_down_distance`: in the first
  down window after a take-over, the height is the higher of the readings and `height_if_unknown`, so a reading above
  2.0 m makes the final descent's time limit longer at once (my call, reviewing pull request #92).
- 2026-12-27, no backlog number, `src/crazyflie_behavior/flight_state.py`, `FlightState`: `highest_down_distance` is
  `current_highest_down_distance`, since `SentMovement` has a field with the old name that means something else.
  The recording format goes to version 6, since the rename changes a recorded key and a golden file is never edited
  in place (my call, after the project review; keeping version 5 was my call before it).
- 2026-12-27, no backlog number: the review tiers are gone from `REVIEW.md`, since they were a pain to maintain. The
  fresh-context read runs when a change can affect how the drone flies, lands or stops, or what the safety layer
  decides (my call).
- 2026-12-27, no backlog number: if a taken-over drone already rests on something and touchdown is never confirmed, its
  motors run up to 8.67 s into the final descent. Accepted: they stop late, not in the air (my call).

- 2026-12-27, no backlog number, `src/crazyflie_behavior/programs/log_file_check.py`, `read_hover_balance`: a hover
  log that never shows the hover ending says "wait: can't check the hover" (my call, 2026-12-23).
- 2026-12-27, no backlog number, `src/crazyflie_behavior/drone/crazyflie/take_off_and_landing.py`,
  `TOUCHDOWN_CONFIRMED_TEXT`: the module that logs a line owns its text, so the touchdown texts are here and only the
  hover texts are in `hover_test.py`. The drone package can't import from `behaviors/` (Claude's detail).
- 2026-12-27, #30: it doesn't wait for #212's flights. Accepted: two safety changes fly for the first time together (my
  call).

## Project reviews

One line for each project review, even one that found nothing: date, what it
reviewed (a commit or range, or "uncommitted" and the files), its level, and
`fresh` if it ran.

- 2026-12-27: everything since pull request #92 (`a6f2e14` and the uncommitted changes), high, `fresh`. 11 findings,
  none of them a new bug. Tests, types and lint pass, and three bugs planted in the new height logic were caught.

## Findings

One line each: date, `file:line`, the finding in a few words, its outcome
(fixed in `<hash>`, open, or the user's call).

- 2026-12-27, `src/crazyflie_behavior/flight_state.py:172`: "only a flight's very first reading can still be a false low one" isn't true: after a gap in the down range that spans the climb, or two false lows 1 s apart after a take-over, the time limit is still too short. The gap itself is older than this change. Open.
- 2026-12-27, `tests/recording/golden/format_v6.jsonl`: version 5's file was edited in place with the version kept at 5, which the glossary's *Golden file* and `FORMAT_VERSION`'s docstring rule out. Fixed in `15671fd`: the format is version 6.
- 2026-12-27, `docs/next-up.md:115`: says 0 decisions wait in the queue; there are 4. Open.
- 2026-12-27, `docs/review-queue.md:26`: the accepted 8.67 s isn't the most any more: one falsely high first reading of 4 m makes it 15.3 s. Open.
- 2026-12-27, `src/crazyflie_behavior/take_off_and_landing_tuning.py:55`: `height_if_unknown`'s docstring still says it's the most the drone could be above the floor. Open.
- 2026-12-27, `src/crazyflie_behavior/flight_state.py:117`: `start_flight`'s docstring leaves out that it clears `was_taken_over`, which the time limit now depends on. Open.
- 2026-12-27, `docs/glossary.md:158`: *Decision tuning* copies the list of tuning groups the *Tick context* row also holds. Open.
- 2026-12-27, `src/crazyflie_behavior/safety/rules.py:281`: the comment says no distance that isn't finite reads the floor; `-inf` does (older). Open.
- 2026-12-27, `src/crazyflie_behavior/recording/encoding.py:118`: `converted_from` says a converted recording has no events; one from format 3 or 4 would (older, plausible). Open.
- 2026-12-27, `src/crazyflie_behavior/recording/encoding.py:3`: the module docstring leaves out `type` and a verdict's `reason` key (older). Open.
- 2026-12-27, `tests/drone/crazyflie/test_adapter_landing.py:536`: a drone at 1.5 m comes from `adapter_on_the_floor`, and meters are compared with `TICK`, which is seconds (older). Open.

## Explain-backs

Explain-back questions, asked only in review packets, never in chat.
One bullet each: its number, topic and date, then the question with the code
it needs. What a full answer covers goes in `drafts/explain-back-notes.md`
under the same number. I can answer by number in any work session.

The next one is E78.
