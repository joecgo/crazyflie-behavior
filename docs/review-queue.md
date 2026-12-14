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

- 2026-12-13, ADR-0100, `docs/coding-style.md:88` and `log_helpers.py:5`: the Names rule's verb list gets `format_`, for a function that puts values into the text that shows them, and `get_yes_or_no` is renamed `format_yes_or_no`. Recorded from `8178ea5` and `4274f15`, which had no decision line (pull request #49's finding 10).
- 2026-12-14, `2d87550` was pushed before its project review (pull request #49's finding 7); the review of `70aa283..8178ea5` covered it after the push. Sonnet's commit, so not in the mistakes log. Nothing more: my call.
- 2026-12-14, ADR-0100, ADR-0105 and ADR-0111 (finding 8): a record keeps the names it had when written, with the current name in brackets at its first mention in each file, such as `TOUCHDOWN_POLL_PERIOD` (now `LANDING_AT_DISCONNECT_PASS_PERIOD`): my call. ADR-0100's `get_yes_or_no` follows the same rule: Claude's detail.
- 2026-12-14, `tools/tour_numbers.py`, `bench.py:77`, `tick_loop.py:132`, `start_up.py:217`, `adapter.py:507` (finding 19): `format_` for the nine functions that make text a person reads; `strip_markdown`, `make_code_url`, `make_adr_url` and `build_numbers_json` for the four that strip Markdown, build a URL or build JSON for a script; `get_take_off_log_description` keeps `get_`, since it picks one of two fixed texts: my call.
- 2026-12-14, `tools/tour_excerpts.py` and `tools/tour_link_loss.py` (finding 21): their 21 names without a verb get one, such as `written_page` → `get_written_page`; `source_url` and `cases_json` follow finding 19, as `make_source_url` and `build_cases_json`: my call.
- 2026-12-14, `tools/tour_numbers.py:226` (finding 22): a name follows the Names rule, not a reader's misread; `_find_assignment` → `_get_assignment`, the one of the four that breaks it, and `Streak.start()`, `log_if_ignored_while_crossing_the_bad_flow_zone` and `_update_fault_trigger` stay: my call.
- 2026-12-14, `docs/glossary.md`, Drone lock (finding 23): "after an emergency stop, or after a link close while it still counts as flying", with ADR-0058: my call.
- 2026-12-14, finding 25: glossary rows for Wait slice and Zero-thrust setpoint; the code says "packet of the state block", `_latest_drone_status_flags` and "cflib's background thread" for state packet, status flags and receive thread; pitch keeps both meanings; `tools/tour_link_loss.py`'s `Outcome` becomes `CaseEnding`, its field and JSON key `ending`, and "recording" becomes "running the cases", the tour page with it: my call.
- 2026-12-14, `docs/glossary.md` (findings 7 to 9 and 24 of the fix pass's review): Wait slice defined by what it is, the new Level-out row, Zero-thrust setpoint's "unless it knows the drone is on the floor", and Streak's "packets of the state block": your OK on each text.
- 2026-12-14, ADR-0011, `drone/mock_adapter.py:334` (findings 1 and 2): a test that the level-out keeps the vertical speed, and a floor that stops a descent, with its test: my recommendation, accepted.
- 2026-12-14, `drone/crazyflie/log_blocks.py:148` and `drone/mock_adapter.py:123` (findings 22 and 23): `_is_take_off_block_on` and `_take_off_height` keep their names; you found the longer names no clearer: your call.

## Project reviews

One line for each project review, even one that found nothing: date, what it
reviewed (a commit or range, or "uncommitted" and the files), its level, and
`fresh` if it ran.

- 2026-12-14, the fix pass for pull request #49's 31 findings, then uncommitted (56 files, now `5179693..6af627d`), high, fresh: 25 findings.

## Findings

One line each: date, `file:line`, the finding in a few words, its outcome
(fixed in `<hash>`, open, or the user's call).

- 2026-12-14, `drone/mock_adapter.py:334`: a descending stream that stops could take the mock's height below the floor during the level-out. Fixed in `4464d89`: the floor stops a descent, with a test.
- 2026-12-14, `tests/drone/test_mock_adapter.py:312`: no test that the level-out keeps the vertical speed. Fixed in `4464d89`.
- 2026-12-14, `behaviors/hover_test.py:17`: the docstring said a failed take-off ends once the drone is down; with chirps it goes on as after a hover. Fixed in `7a8bd17`.
- 2026-12-14, `loop/tick_loop.py:152`: `_get_ms` makes text: `format_`. Fixed in `7a8bd17`, now `_format_ms`.
- 2026-12-14, `programs/hover.py:69`: the local `chirp: bool` isn't a question. Fixed in `7a8bd17`, now `should_chirp`.
- 2026-12-14, `drone/crazyflie/log_blocks.py:6`: the module docstring still said `telemetry`. Fixed in `995e57a`.
- 2026-12-14, `drone/mock_adapter.py:83`: "level-out" used without a glossary term. Fixed in `6af627d`: the glossary's new Level-out row, with your OK.
- 2026-12-14, `docs/glossary.md:120`: the Wait slice row was defined by its value. Fixed in `6af627d` and `995e57a` (`WAIT_SLICE`'s docstring).
- 2026-12-14, `docs/glossary.md:66`: the Zero-thrust setpoint row said "may be flying" where the code checks airborne or an unknown state. Fixed in `6af627d`.
- 2026-12-14, `drone/mock_adapter.py:84`: the level-out docstring cited the facts register and said the firmware stops sideways motion. Fixed in `4464d89`.
- 2026-12-14, `drone/mock_adapter.py:34`: new mock wording quoted the setpoint constants' values. Fixed in `4464d89`.
- 2026-12-14, `safety/safety_layer.py:222`: judge's docstring: a temporary refusal without `TODO:`. Fixed in `7a8bd17`.
- 2026-12-14, `drone/crazyflie/adapter.py:7`: "marked VERIFY", but adapter.py has no VERIFY marks. Fixed in `995e57a`: "In this package".
- 2026-12-14, `drone/crazyflie/log_blocks.py:222`: `start_take_off_block`'s docstring used "run" for two things. Fixed in `995e57a`.
- 2026-12-14, `behaviors/hover_test.py:156`: `_has_own_landing_ended`'s docstring: "after it no longer said". Fixed in `7a8bd17`.
- 2026-12-14, `behaviors/hover_test.py:260`: the Charge docstring's "or the silence" read as part of "unless". Fixed in `7a8bd17`.
- 2026-12-14, `programs/faults/forged_low_battery.py:43`: `climb_fault_down_range`'s docstring: the dip explained nothing. Fixed in `7a8bd17`.
- 2026-12-14, `drone/crazyflie/commands.py:126`: `stop_motors`' docstring: "its own record of the flight". Fixed in `995e57a`.
- 2026-12-14, `drone/crazyflie/adapter.py:135`: `connect()`'s docstring: "Raises while a link is open". Fixed in `995e57a`.
- 2026-12-14, `drone/mock_adapter.py:15`: "the motor stops" read as a clause. Fixed in `4464d89`.
- 2026-12-14, `tools/tour_link_loss.py:4`: the docstring didn't name the test it runs. Fixed in `5179693`.
- 2026-12-14, `drone/crazyflie/log_blocks.py:148`: `_is_take_off_block_on` reads as running. Your call: kept as built.
- 2026-12-14, `drone/mock_adapter.py:123`: the mock's `_take_off_height` doubles as the climb flag. Your call: kept as built.
- 2026-12-14, `ARCHITECTURE.md:189`: old words left in ARCHITECTURE.md ("receive thread", "latest status flags"), the facts register and the glossary's Streak row. Streak fixed in `6af627d`; ARCHITECTURE.md and the facts register open (ARCHITECTURE.md needs your ask).
- 2026-12-14, `drafts/2026-12-14-pr50-fresh-read.md`: about 50 fresh-read items in lines the change didn't write. Open, older: backlog row 199 (`6af627d`).

## Explain-backs

Explain-back questions, asked only in review packets, never in chat.
One bullet each: its number, topic and date, then the question with the code
it needs. What a full answer covers goes in `drafts/explain-back-notes.md`
under the same number. I can answer by number in any work session.

- **E61, the mock's level-out and its floor (2026-12-14).** When set_velocity
  stops arriving, the mock adapter's update does this, then moves the drone by
  its velocity times `dt`; a position below the floor goes back to height 0
  with no vertical speed:

  ```python
  time_since_setpoint = now - self._last_velocity_setpoint_time
  if time_since_setpoint > SETPOINT_CUT_MOTORS_AFTER:  # 2.0 s
      self._drop_to_ground()  # the motor cut
  elif time_since_setpoint > SETPOINT_LEVEL_OUT_AFTER:  # 0.5 s
      self._velocity = Vector3(0.0, 0.0, self._velocity.z)  # the level-out keeps the setpoint's z
  ```

  1. At a height of 0.3 m, a behavior sends `set_velocity(Vector3(0.3, 0.0, -0.4))`
     once and then nothing. About where is the drone 1 s later, and is it still
     flying?
  2. Why does the mock keep the vertical speed in its level-out, instead of
     stopping the drone when setpoints stop arriving?

The next one is E62.
