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

- 2026-12-13, `70aa283..8178ea5` (#48's fixes, `format_yes_or_no` and the `format_` verb; 37 files), high, `fresh` (its read covered the 18 touched files in `src/` and `tools/`, not the tests, whose changes are renames only). Nothing changes what the code does: names, docstrings and records only. 30 new findings, 22 on this range and 8 on older code, most of those from the fresh read; one more ("dropped state packets") was already listed.

## Findings

One line each: date, `file:line`, the finding in a few words, its outcome
(fixed in `<hash>`, open, or the user's call).

- 2026-12-13, the 15 findings left open in pull request #48: 13 fixed at my request, uncommitted (docstrings and comments reworded; `tools/tour_numbers.py`'s functions named with verbs; `is_ignored_while_crossing_the_bad_flow_zone` → `log_if_ignored_while_crossing_the_bad_flow_zone`, `_has_fault_started` → `_update_fault_trigger`, `Streak.starts` → `Streak.start`; `TOUCHDOWN_POLL_PERIOD` → `LANDING_AT_DISCONNECT_PASS_PERIOD`; private names in `log_blocks.py`, `mock_adapter.py` and `hover_test.py`). Not done: the two glossary findings (my OK on the text first), `update_take_off_and_landing` running the take-off block's tick work (an interface change), `SafetyEvents`' docstring, and the "dropped state packets" log line, which a test asserts.
- 2026-12-13, `pyproject.toml:38`, `extend-exclude = ["docs"]` also skips `tests/docs/`: continuous integration never lints or formats its six tests (older); open
- 2026-12-13, `tests/docs/test_tour_numbers.py:12`, `test_tour_dots.py:18`, `test_tour_excerpts.py:20`, imports out of order after the renames (ruff I001, unseen because of the line above); open
- 2026-12-13, `behavior.py:24`, the down range distance is finite only when there is one: out of range, it's None; open
- 2026-12-13, `touchdown.py:49`, "one initial climb or one landing": a landing during the climb keeps the climb's detector (ADR-0049); open
- 2026-12-13, `adapter.py:280`, a hover at the final descent height is just above the bad-flow zone (glossary), not in it; open
- 2026-12-13, `adapter.py:132, 193`, the new docstrings of `connect()` and `_land_silence_and_wait` leave out the refusal of a flying drone, the estimate reset, that the wait runs only after a motor stop, and the last-resort landing; open
- 2026-12-13, `2d87550`, changed the safety layer and the Crazyflie adapter and was pushed before its project review (working rule 10); my call
- 2026-12-13, ADR-0105:5 and 28, its index row, ADR-0111:30 and 49, the renames rewrote an origin line and a dated record to names that came later; my call
- 2026-12-13, `adapter.py:6`, the VERIFY sentence went, but `REVIEW.md:164` (Q-46) points to it and VERIFY marks remain; open
- 2026-12-13, `review-queue.md:28`, `next-up.md:12`, no Decisions line for the `format_` verb or `format_yes_or_no`; "uncommitted" is now `2d87550`; "Last commit" misses `8178ea5`; open
- 2026-12-13, `mock_adapter.py:16`, the estimate reset is ignored during the level parts, in the mock and the adapter; open
- 2026-12-13, `mock_adapter.py:318`, "for every command" disagrees with the module docstring's "the command it's following"; open
- 2026-12-13, `hover_test.py:17`, "the tick step's flight end": the flight end is the safety layer's, and a failed take-off lands by itself first; open
- 2026-12-13, `failsafe_test.py:5, 40`, Failsafe high's fault fires during the hover, not after it; "take-off height range" is its override range; open
- 2026-12-13, `hover_test.py:150-163`, `_last_charge_note` holds an index; "may no longer be flying" reads two ways; `has_failed` is true mid-run; open
- 2026-12-13, `log_blocks.py:55, 73`, the pitch sign and the rate integrals' units: firmware claims not in the facts register (Q-01), and "16-bit, signed" isn't a unit; open
- 2026-12-13, `log_blocks.py:146, 291`, `_is_take_off_block_start_sent` leaves out "no stop since"; "either" pairs with nothing; open
- 2026-12-13, `safety_layer.py:531`, "a failsafe's or not" is cryptic; open
- 2026-12-13, `tools/tour_numbers.py:328` and others, `get_` names that put values into text, against the new `format_` verb; also `bench.py:77`, `adapter.py:507`, `tick_loop.py:132`, `start_up.py:132, 217`; my call
- 2026-12-13, `tools/tour_numbers.py:489`, `_count_module_lines` reads a stored count; open
- 2026-12-13, `tools/tour_excerpts.py:351`, `tour_link_loss.py:223`, `written_page` and other names without a verb, beside `get_written_page`; my call
- 2026-12-13, `log_helpers.py:16`, `take_off_and_landing.py:253`, `forged_low_battery.py:95`, `tour_numbers.py:226`, approved names the fresh read misread (`start()`, `log_if_...`, `_update_fault_trigger`, `_find_assignment`); my call
- 2026-12-13, `glossary.md:149`, Drone lock says only "after an emergency stop"; ADR-0058 and `adapter.py:217` say a zero-thrust setpoint after a motor stop locks it too; my call
- 2026-12-13, `mock_adapter.py:406`, the mock zeroes a stale velocity setpoint's vertical speed after 0.5 s; the firmware's level-out keeps z (facts register) (older); open
- 2026-12-13, `adapter.py:74` and others, terms the glossary lacks or uses for something else: state packet, status flags, wait slice, zero-thrust setpoint, receive thread, pitch, the tools' outcome and recording, the tour's jargon (older code; airborne, flight state, level part and run already wait); my call
- 2026-12-13, `adapter.py:72` and others in `drone/crazyflie/`, docstrings and names that say more or less than the code (older code); open
- 2026-12-13, `failsafe_test.py:7` and others in `behaviors/` and `programs/`, the same (older code); open
- 2026-12-13, `mock_adapter.py:7` and others, the same (older code); open
- 2026-12-13, `safety_layer.py:64` and others, the same; "fails below this" leaves out the reading before it (older code); open
- 2026-12-13, `tour_link_loss.py:46` and others in `tools/`, the same (older code); open

## Explain-backs

Explain-back questions, asked only in review packets, never in chat.
One bullet each: its number, topic and date, then the question with the code
it needs. What a full answer covers goes in `drafts/explain-back-notes.md`
under the same number. I can answer by number in any work session.

None waiting.

The next one is E60.
