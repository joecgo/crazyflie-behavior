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

- 2026-12-12, `docs/coding-style.md` Names: a getter's name starts with a verb (`get_`, or `build_`/`make_`/`parse_` for a new object) and its docstring with "Returns"; names that already say their action keep them; properties stay nouns (my call, from my comment on #46). The repo-wide sweep is backlog #199.
- 2026-12-12, [ADR-0116](decisions/0116-a-tuning-value-is-overridden-per-run-with-set-only-within-its-override-range.md), `src/crazyflie_behavior/tuning.py`: `overridable` renamed `make_overridable_field`, not `is_overridable`, since it returns a field, not a bool (my call).
- 2026-12-12, [ADR-0115](decisions/0115-tuning-values-are-grouped-with-their-owners-passed-in-and-logged-at-start-up-and-in-the-recordings-header.md), `src/crazyflie_behavior/programs/tuning_values.py`: `RunTuning` renamed `FlightTuning` (my call, knowing the bench program has one and never flies; *run* stays out of the glossary); `tuning_with_overrides` → `build_flight_tuning`, `_tuning_override` → `_parse_tuning_override`, and the methods `get_groups`, `get_own_group`, `get_group_records`, `get_override_for`; in `tuning.py`, `get_tuning_values_for` and `get_override_range_for` (my call).
- 2026-12-13, `docs/coding-style.md` Names: a function's name starts with a verb, for what it does or, if it changes nothing, for the value it returns (the UE coding standard), from a list of verbs where one fits; a domain verb (`land`, `send`, `decode_`) needs no approval, and I check names in my code reviews. The rule no longer asks for builder verbs, `_for`/`_of` forms or "Returns ..." docstrings, and the names and docstrings written under it, such as `get_tuning_values_for`, stay; classmethods such as `Verdict.refused` and a clock's `now()` keep their names; no `handle_` or `process_` (my call, after the UE guide). 44 functions in `src/` renamed (#199: the 39 getters, plus `note_pitch` → `compute_note_pitch`, `_drone_time` → `_update_drone_time`, and three whose first word was a verb used as a noun: `_hover_take_off_height_range` → `_get_hover_take_off_height_range`, `move_duration` → `compute_move_duration`, `take_off_log_description` → `get_take_off_log_description`); test helpers get renamed when a change touches them (my call).
- 2026-12-13, my comment on pull request #46 (`failsafe_test.py:40`): 30 local names in #46's code that said how a value was got, or were one letter or a bare adjective, renamed after what they hold, in `src/`, the tests and `tools/`: `found` → `take_off_height_range` and `override_range`, `o` → `override` and `earlier_override`, `stale` → `staleness_failure`, `grown` → `limit_at_height`, `r` → `reading`, `down` → `down_reading`, `shared` → `shared_tuning`, `part` → `take_off_and_landing`, `wrapper` → `forged_drone`, `default` → `default_drone`, `low` → `low_voltage`, `below` → `voltage_below_take_off`, `stale` → `stale_snapshot`, `n` → `index`, `s` → `spec`. Names that describe a value by its relation to another, such as `later` and `just_before`, stay; bools such as `done` stay with #100 (my call).
- 2026-12-13, after the project review of the renames: `docs/coding-style.md` Names says a context manager or a decorator is read after `with` or `@`, so it's named after the state it holds, such as `quick_edit_off` (my call, beyond the UE standard, which has no context managers), and `get_` reads a value, or picks or formats one from what it holds or is given, with no math beyond a check (my call, to fit the names I approved). The code names in ADR-0019, 0031, 0100, 0105 and 0110 follow the renames; fixed in `21fc1a7`: the names updated (my call); ADR-0117's `_final_descent_deadline` is a field, not the function, and stays

## Project reviews

One line for each project review, even one that found nothing: date, what it
reviewed (a commit or range, or "uncommitted" and the files), its level, and
`fresh` if it ran.

- 2026-12-13, uncommitted (the tuning renames from pull request #46's comments, the Names rule, 44 function renames, 30 local renames; 60 files), high, `fresh` (its read covered the 27 touched files in `src/` and `tools/`, not the tests, whose changes are renames only). No correctness bugs; 11 findings on the change, 13 older ones from the fresh read.

## Findings

One line each: date, `file:line`, the finding in a few words, its outcome
(fixed in `<hash>`, open, or the user's call).

- 2026-12-13, `take_off_and_landing.py:299`, `down_reading` holds a `Stamped[float]` distance, not a range reading (Q-41); fixed in `21fc1a7`
- 2026-12-13, `touchdown.py:74`, the renamed comprehension `reading` hides the outer `reading`; `r` at 85; fixed in `21fc1a7`
- 2026-12-13, `tuning_values.py:82`, `TuningOverride.group` and `get_override_for(group: str)` hold a group's name (Q-58); fixed in `21fc1a7`
- 2026-12-13, `review-queue.md:20`, "`_for` forms and 'Returns ...' docstrings are gone" means from the rule; the code keeps them (Q-39); fixed (reworded)
- 2026-12-13, `coding-style.md:83`, `get_`'s and `compute_`'s definitions don't fit some approved names; fixed in `21fc1a7`: `get_` reworded (my call)
- 2026-12-13, ADR-0019, 0031, 0100, 0105, 0110, 0117 and `test_telemetry_buffer.py:247` use old function names; ADR-0110's index row and body disagree (Q-35); my call
- 2026-12-13, `start_up.py:252`, context managers and decorators: no rename, exception or backlog row (Q-49); fixed in `21fc1a7`: the rule names them after the state they hold (my call)
- 2026-12-13, `safety_layer.py:203`, `_get_staleness` also reports a missing value; fixed in `21fc1a7`: `_get_missing_or_stale_failure`
- 2026-12-13, `failsafe_test.py:35, 39`, two docstrings hard to parse; open
- 2026-12-13, `time_limit.py:121`, `_find_interrupt_hidden_in`'s docstring is unclear about which errors count; open
- 2026-12-13, `test_mock_adapter.py:205`, `index` holds a step count; fixed in `21fc1a7`: `step`
- 2026-12-13, `tools/tour_numbers.py`, function names don't start with a verb (the sweep covered `src/` only); my call
- 2026-12-13, `take_off_and_landing.py:252`, `forged_low_battery.py:117`, `log_helpers.py:16`, query names that change state (older code); open
- 2026-12-13, `encoding.py:35`, `tick_loop.py:50`, `log_blocks.py:60`, the glossary's Format version, Hang watchdog and Diagnostic block disagree with the code (older code); my call
- 2026-12-13, `adapter.py:74` and others, terms the glossary lacks or uses for something else: airborne, motor stop, flight state, level part, run (older code); my call
- 2026-12-13, `bench.py:121`, a comment allows a negative age, against ADR-0046 (older code); open
- 2026-12-13, `behavior.py:22`, the docstring leaves the down range out of the pre-check's finite values (older code); open
- 2026-12-13, `safety_layer.py:526`, "the failsafe's land" also covers a stop request and a done behavior (older code); open
- 2026-12-13, `adapter.py:51` and others, names and docstrings that say more or less than the code (older code); open
- 2026-12-13, `take_off_and_landing.py:153` and others, names and comments that say more or less (older code); open
- 2026-12-13, `log_blocks.py:266` and others, callbacks' names and comments that say more or less (older code); open
- 2026-12-13, `mock_adapter.py:14` and others, the mock's docstring and names say more or less (older code); open
- 2026-12-13, `hover_test.py:154`, two meanings of "landed", unclear docstrings (older code); open
- 2026-12-13, `failsafe.py:5` and others, failsafe docstrings: "wrapper", an order the code doesn't check (older code); open

## Explain-backs

Explain-back questions, asked only in review packets, never in chat.
One bullet each: its number, topic and date, then the question with the code
it needs. What a full answer covers goes in `drafts/explain-back-notes.md`
under the same number. I can answer by number in any work session.

None waiting.

The next one is E59.
