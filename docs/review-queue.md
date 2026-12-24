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

- 2026-12-24, #215, `src/crazyflie_behavior/safety/limits.py:59`: the limits get a third group, the take-off and landing tuning, since "may be flying" needs its take-off grace (Claude's recommendation, accepted by Joe). The two shared groups are modules of their own, `reading_limits.py` and `take_off_and_landing_tuning.py`: Claude's detail.
- 2026-12-24, #215, `src/crazyflie_behavior/flight_state.py:100`: the flight state keeps three facts about the down range, not the last second of readings (Joe asked whether they could be worked out as we go; Claude's three facts, approved by Joe). A final descent keeps one height, the flight's highest, with the command that started it (Claude's recommendation, accepted by Joe).
- 2026-12-24, #215, `src/crazyflie_behavior/flight_state.py:149`: a final descent starts the touchdown hold over, counted from the reading the descent was decided on, so no reading before that one confirms touchdown (decided while building, Joe's call). One landing confirms it a tick earlier than before, 0.30 s after the land instead of 0.35 s: one asked for on the floor with nothing under way.
- 2026-12-24, #215, `src/crazyflie_behavior/drone/crazyflie/take_off_and_landing.py:480`: a step's events are logged before its command is sent, and its phase starts only once the send has returned, so a send that raises is decided again on the next update: Claude's detail. The landing approach's log line used to come after its send.
- 2026-12-24, #215, `src/crazyflie_behavior/recording/encoding.py:46`: format version 4 has the whole flight state on every tick's line. The version 3 recordings stay as they are, and the reader refuses them (Claude's recommendation, accepted by Joe). The version 2 converter, which could no longer run, is deleted (Joe).
- 2026-12-24, #215, `tests/test_flight_state.py:101`: four tests and two fitness functions beyond the 11 approved first, each the only one in its folder that catches its bug (kept by Joe). The three transcript tests ADR-0093 cut are back until #216 moves the same sends again (Joe).
- 2026-12-24, #215, `REVIEW.md:64`: the flight state and the two shared tuning groups are in review tier 1 (Joe).
- 2026-12-24, #215, `src/crazyflie_behavior/snapshot.py:76`: one function says why a value is unusable, as `Missing`, `Stale` or `NotFinite`, and `is_value_usable` asks it; in `tools/tour_numbers.py`, a constant lists its paths newest first (findings 10 and 12 of pull request #84's simplicity review). The names: Claude's detail.
- 2026-12-24, #30, [plan](decision-backlog/030.md): the safety rules' 22 recorded names (Claude's list, approved by Joe); a refusal gives every broken rule, not only the first; a request before the first safety pre-check raises an error; a move's bad duration is clamped, never an error (Joe, over Claude's first recommendation to raise); the version 3 recordings are converted once, probably with #218 (Claude's recommendations, accepted by Joe).
- 2026-12-22, [ADR-0129](decisions/0129-a-tick-logger-writes-a-ticks-messages-just-before-the-send-and-refusals-once-per-streak.md): a tick logger writes a tick's messages just before the send, and refusals and replaced requests once per streak (option A, Joe; before the send instead of after it, Claude's recommendation, accepted). The same condition means the same request type and rule, and the name (Joe). Pure logic and per-tick conditions go through it; a command is logged directly, right before the call that sends it, so the line survives a hang (Gemini's split, added by Joe). No behavior module has a logger, checked by a fitness function: Claude's detail. Refusals at info level, no debug line for each, a behavior's own messages not limited, and no behavior state in the recording: Claude's defaults, kept by Joe. Building it with #218: Claude's detail.
- 2026-12-21, [ADR-0128](decisions/0128-a-behavior-is-a-pure-decide-function-the-tick-step-repeats-until-every-request-is-approved.md): a behavior is a pure decide function, and the tick step repeats it from the original state until every request is approved, up to an attempt limit (option A, Joe). Every behavior uses it, the limit's range is 1-100, and the tick step logs (Joe). A behavior as a frozen object that holds its tuning and start state: Claude's detail.
- 2026-12-20, [ADR-0125](decisions/0125-behaviors-run-take-off-and-landing-as-pure-functions-and-the-snapshot-carries-the-flight-state.md) amended: step 3 (backlog #216) comes before Fetch's first flight, not after, so Fetch is written once on the climb and descent functions; the hover test and failsafe test's conversion (#209) comes with it (Joe).
- 2026-12-19, [ADR-0125](decisions/0125-behaviors-run-take-off-and-landing-as-pure-functions-and-the-snapshot-carries-the-flight-state.md): behaviors run take-off and landing as pure functions, and the snapshot carries the flight state (option A, Joe, overriding the flight layer the AI recommended); steps 1 and 2 before #30, step 3 after Fetch's first flight; the failsafe landing, then the last-resort landing, at the program's exit; the climb and descent functions may know the bad-flow zone (Joe).
- 2026-12-19, [ADR-0124](decisions/0124-the-safety-layers-rules-become-rule-lists-and-one-shared-check-finds-a-missing-stale-or-non-finite-value.md): the safety layer's rules become rule lists, and one shared check finds a missing, stale or non-finite value, for the Crazyflie adapter too (option A, Joe). A rule list preferred over conditionals, in the coding style and Q-62 (Joe). When `if` and `match` stay: Claude's wording, kept by Joe. Building it before the rest of #30, and backlog #213 and #214: Claude's details.
- 2026-12-16, [ADR-0120](decisions/0120-the-field-test-apps-stop-and-kill-and-the-emergency-stop-script-are-the-operator-controls.md): the field test app's STOP and KILL and the emergency stop script are the operator controls; no hover, hotkeys, PS5 controller or kill latch (Joe). Partly superseding ADR-0013 and ADR-0027, not fully: Claude's detail.
- 2026-12-17, [ADR-0121](decisions/0121-take-off-and-landing-events-reach-the-recording-through-a-drone-interface-method-read-after-the-send.md): take-off and landing events reach the recording through a drone interface method read after the send; phase starts and ends and how touchdown happened; format version 3; the committed version 2 recordings converted once. Built in pull request #73 (2026-12-18).
- 2026-12-17, [ADR-0121](decisions/0121-take-off-and-landing-events-reach-the-recording-through-a-drone-interface-method-read-after-the-send.md), `src/crazyflie_behavior/take_off_and_landing_events.py`: the event type in a module of its own beside `snapshot.py`, so the recording can read it without importing the drone (decided while building, my call).
- 2026-12-18, [ADR-0121](decisions/0121-take-off-and-landing-events-reach-the-recording-through-a-drone-interface-method-read-after-the-send.md), `src/crazyflie_behavior/loop/tick_step.py`: the tick step drains the events in its `finally` on every tick, with or without a recorder, so none carries over to a later tick (Claude's detail).
- 2026-12-18, [ADR-0121](decisions/0121-take-off-and-landing-events-reach-the-recording-through-a-drone-interface-method-read-after-the-send.md), `src/crazyflie_behavior/take_off_and_landing_events.py`: one event type with a kind and five optional numbers (down distance, height, duration, velocity uncertainty and its age), set only where the matching log line gives them (Claude's detail).
- 2026-12-18, [ADR-0121](decisions/0121-take-off-and-landing-events-reach-the-recording-through-a-drone-interface-method-read-after-the-send.md), `src/crazyflie_behavior/drone/crazyflie/take_off_and_landing.py`: a motor stop or emergency stop records an event only when a phase was under way; the event comes before the command, beside its log line (Claude's detail).
- 2026-12-18, [ADR-0121](decisions/0121-take-off-and-landing-events-reach-the-recording-through-a-drone-interface-method-read-after-the-send.md), `tools/convert_recordings_v2_to_v3.py`: the converter writes a `.converting` file, reads it back with the version 3 reader, then replaces the recording; it keeps a cut-off final line, skips version 3 files, and leaves anything else unchanged with exit code 1 (Claude's detail).
- 2026-12-24, [ADR-0122](decisions/0122-a-behavior-holds-its-state-as-one-frozen-object-per-state-and-its-tick-returns-a-status-the-tick-step-keeps.md), `src/crazyflie_behavior/behaviors/hover_test.py`: the hover test's landing keeps no time limit, though ADR-0122 gives every waiting state a deadline, and no test is added for a failure handed on through the chirps after a landing (Joe, over Claude's recommendations).

## Project reviews

One line for each project review, even one that found nothing: date, what it
reviewed (a commit or range, or "uncommitted" and the files), its level, and
`fresh` if it ran.

- 2026-12-16, uncommitted: `safety/safety_layer.py` (docstring only: the "land now" and "hover" to-do removed, ADR-0120), `docs/glossary.md`, `README.md`. Run inline by its steps, level low (no code changed), no `/code-review` subagents; one finding.
- 2026-12-17, pull request #73 (`a1f3ce8..8b37e85`, docs only: ADR-0121, the glossary, the backlog, the ADR index, ADR-0087 and ADR-0034's status lines, ARCHITECTURE.md, next-up). Run inline by its steps, level low (no code changed), no `/code-review` subagents; four findings.
- 2026-12-17, pull request #76 (`6294e83`): `docs/choosing-what-to-test.md`, `docs/coding-style.md`, `CLAUDE.md`, `README.md`. Run inline by its steps, level low (docs only), no `/code-review` subagents; six findings, one of them wrong.
- 2026-12-18, uncommitted on pull request #73's branch after `4330b5f`: ADR-0121's build (`take_off_and_landing_events.py`, `drone/crazyflie/take_off_and_landing.py`, `drone/crazyflie/adapter.py`, `drone/interface.py`, `drone/mock_adapter.py`, `loop/tick_step.py`, `recording/`, `programs/bench.py`, `programs/faults/fault_drone.py`, `tools/convert_recordings_v2_to_v3.py`, their tests, ARCHITECTURE.md, the glossary and the decision docs). Level high, `fresh`; nine findings.
- 2026-12-23, pull request #85 (`behaviors/hover_test.py`, `behaviors/failsafe_test.py`: one frozen object per state, ADR-0122). Level high; two small findings, both fixed in the pull request (one list of the in-flight states, and helpers take the snapshot).
- 2026-12-24, uncommitted: backlog #215's build (`flight_state.py`, `reading_limits.py`, `take_off_and_landing_tuning.py`, `snapshot.py`, `safety/`, `loop/tick_step.py`, `drone/`, `recording/`, `programs/`, `tools/tour_numbers.py`, their tests, `ARCHITECTURE.md` and the records). Level high, `fresh`; 20 findings: 13 fixed before the commit, one fixed except its glossary row, two kept as they are, two left, two open. The fixes change comments, docs and one private name, and no second review read them. The old documentation rules' files weren't reviewed.

## Findings

One line each: date, `file:line`, the finding in a few words, its outcome
(fixed in `<hash>`, open, or the user's call).

- 2026-12-16, `README.md:165`: the hardware list still offered a PS5 controller for the operator controls, which ADR-0120 drops (Q-35). Fixed in the same commit.
- 2026-12-17, `docs/glossary.md:230` and `:232`: the *Event* row and the new *Take-off and landing event* row described the events as recorded today, but nothing is built (Q-39, Q-46). Fixed in the review's commit: both say not built yet, backlog #206.
- 2026-12-17, `docs/decisions/0121-take-off-and-landing-events-reach-the-recording-through-a-drone-interface-method-read-after-the-send.md:58`: ADR-0121 named "the Flight Viewer (chapter 4)", which nothing in the repo or glossary defines (Q-38). Fixed in the review's commit: "a planned page that shows recorded flights".
- 2026-12-17, `docs/decision-backlog.md:21`: backlog #206 left out the golden file a format change rewrites (Q-57, ADR-0089). Fixed in the review's commit.
- 2026-12-17, `docs/decision-backlog.md:21`: nothing says what happens to take-off and landing events no tick step drains: the bench program calls the update itself, and the landing at disconnect runs after the tick loop. Without a rule the list grows unread. Fixed: Joe chose to drop them there (2026-12-17); added to #206 and ADR-0121's failure modes.
- 2026-12-17, `docs/choosing-what-to-test.md:25`: credited ADR-0076 for the sim clock, which ADR-0009 made. Fixed in the commit after `6294e83`.
- 2026-12-17, `docs/choosing-what-to-test.md`: "contract test", "invariant" and "costly decision" had no glossary rows (Q-38). Rows added in the commit after `6294e83` (Joe).
- 2026-12-17, `docs/choosing-what-to-test.md:123`: "When to delete a test" read as a call to prune old tests. A note at the top and a line in that section say existing tests stay (Joe). Fixed in the commit after `6294e83`.
- 2026-12-17, `docs/choosing-what-to-test.md:119`: the table quoted the sim time limit's 120 s, and "isn't used yet" (Q-46). Fixed in the commit after `6294e83`.
- 2026-12-17, `docs/choosing-what-to-test.md:121`: the review said the unplugged-radio example was a bench test, not a field test. Wrong: the unplug probe was the Bench field test of Airworthy 1, and the glossary counts Bench as a field test. Left as it was.
- 2026-12-17, `docs/choosing-what-to-test.md:142`: test list entries didn't show each test's kind or check, which questions 2 and 5 need. Advice added in the commit after `6294e83` (Joe).
- 2026-12-18, `src/crazyflie_behavior/drone/crazyflie/take_off_and_landing.py:211`: `land()` on the floor calls the public `stop_motors()`, so a climb that ends with the drone on the floor (time limit up, no flow, stale velocity uncertainty) records "motor stop ended the phase", not the landing it started. Reproduced. Fixed (Joe, 2026-12-18): an initial climb that ends in a landing stops a drone on the floor with no motor stop event, since its own event already says why; a case in the events test, bug-planted.
- 2026-12-18, `src/crazyflie_behavior/drone/crazyflie/take_off_and_landing.py:252`: an emergency stop from another thread could add its event while the tick step drains, and the event could be lost. Nothing calls it from another thread today. Left as it is (Joe, 2026-12-18): no lock and no ADR-0121 line about threads.
- 2026-12-18, `src/crazyflie_behavior/drone/crazyflie/take_off_and_landing.py:194`: a take-off during a landing approach, with the drone settled on the floor, started a climb with no event saying the approach ended (fresh read). Fixed: the take-off cancels any landing first; a case in the events test, bug-planted.
- 2026-12-18, `src/crazyflie_behavior/drone/crazyflie/take_off_and_landing.py:240`: each stop event comes before its command, so a command that raises on a lost link still records the phase as ended, and a retried stop records it twice (fresh read). Kept as it is (Joe, 2026-12-18): each event sits beside its log line, which says the same.
- 2026-12-18, `tools/convert_recordings_v2_to_v3.py`: a recording with bad UTF-8 or a broken gzip stream stopped the whole run, and a NaN literal passed the check. Fixed: each is reported and the file left unchanged.
- 2026-12-18, `tools/convert_recordings_v2_to_v3.py`: an error writing the `.converting` file could leave it beside the recording. Fixed: removed in a `finally`.
- 2026-12-18, `tools/convert_recordings_v2_to_v3.py:60`: read the file with `read_text`, against CLAUDE.md rule 11. Fixed: bytes, decoded.
- 2026-12-18, `docs/glossary.md:230` and `:232`: the *Recording event* and *Take-off and landing event* rows still say the events aren't recorded or built yet (backlog #206), now that they are (Q-39). Fixed (Joe, 2026-12-18): both rows drop the words; backlog #206 removed.
- 2026-12-18, `tests/architecture/`: no fitness test that `take_off_and_landing_events.py` imports nothing from the project, as the log helpers' fitness test does for its module. Fixed (Joe, 2026-12-18): that test is parametrized over both modules; bug-planted. Later widened to all seven modules that `ARCHITECTURE.md` says import nothing, and that row marked **[fitness]** (Joe, 2026-12-18); each new case bug-planted.
- 2026-12-24, `src/crazyflie_behavior/flight_state.py:167`: One false high down range reading lengthens the final descent's time limit for the rest of the flight. Kept as it is, as Claude recommended; the docstring says so.
- 2026-12-24, `src/crazyflie_behavior/drone/crazyflie/take_off_and_landing.py:499`: An emergency stop sent from another thread can be undone by the tick that's running. Kept as it is, as Claude recommended: nothing calls it from another thread, and the docstring now says it isn't safe.
- 2026-12-24, `src/crazyflie_behavior/flight_state.py:150`: One landing confirms touchdown a tick earlier than before, and the records said never. Fixed in the review queue and the commit message; the glossary row is open, it needs Joe's OK.
- 2026-12-24, `src/crazyflie_behavior/loop/tick_step.py:95`: A comment said every decision in a tick sees the same flight state; take-off and landing sees a newer one. Fixed, in 4 files.
- 2026-12-24, `src/crazyflie_behavior/safety/rules.py:369`: Comments said only the adapter can tell whether the drone may be flying; the safety rules can too now. Fixed, in 3 files.
- 2026-12-24, `src/crazyflie_behavior/safety/limits.py:14`: Docstrings named one tuning group shared with the adapters; there are two now. Fixed, in 4 files.
- 2026-12-24, `src/crazyflie_behavior/safety/limits.py:61`: The limits' docstring said behaviors decide with them too; they get none until backlog #218. Fixed: a TODO.
- 2026-12-24, `src/crazyflie_behavior/flight_state.py:113`: A new flight was said to remember nothing of the one before; it keeps when the last motor stop was sent. Fixed.
- 2026-12-24, `src/crazyflie_behavior/flight_state.py:95`: `was_taken_over` was said to be how the flight started; a later take-off clears it. Fixed.
- 2026-12-24, `src/crazyflie_behavior/flight_state.py:105`: A "usable" down range meant a fresh distance here, but an out-of-range reading counts as usable too. Fixed, in 5 docstrings.
- 2026-12-24, `src/crazyflie_behavior/take_off_and_landing_events.py:34`: Four texts named something this change removed, such as the touchdown detector. Fixed.
- 2026-12-24, `src/crazyflie_behavior/drone/crazyflie/take_off_and_landing.py:340`: Only tests read the `is_in_initial_climb` property now, and it didn't say so. Fixed: the docstring says so.
- 2026-12-24, `src/crazyflie_behavior/drone/crazyflie/take_off_and_landing.py:293`: `_State` was said to hold everything kept between calls; the streak of ignored commands is beside it. Fixed.
- 2026-12-24, `src/crazyflie_behavior/drone/crazyflie/take_off_and_landing.py:480`: `_do` didn't say what it does. Fixed: it's `_execute_step` now.
- 2026-12-24, `src/crazyflie_behavior/drone/crazyflie/take_off_and_landing.py:237`: A name that says less than its code does, and three docstrings that were hard to follow. Fixed.
- 2026-12-24, `docs/claude-mistakes.md:78`: The closed mistakes log still said to run a deleted script. Fixed: the paragraph is gone.
- 2026-12-24, `tests/test_flight_state.py:250`: "Short outliers" in a test's name can mean low readings or brief ones. Left: a misread alone is no reason to rename.
- 2026-12-24, `ARCHITECTURE.md:176`: `ARCHITECTURE.md` still says the kill switch isn't built; ADR-0120 replaced it. Older than this change. Open: needs Joe's OK.
- 2026-12-24, `docs/glossary.md:97`: The glossary uses "motor stop" but has no row for it, and an emergency stop isn't one. Open: a new row needs Joe's OK.
- 2026-12-24, several files: Older wording the fresh-context read couldn't follow, in about 35 places. Left: not from this change; listed in the review's summary on the pull request.

## Explain-backs

Explain-back questions, asked only in review packets, never in chat.
One bullet each: its number, topic and date, then the question with the code
it needs. What a full answer covers goes in `drafts/explain-back-notes.md`
under the same number. I can answer by number in any work session.

- **E73, every broken rule in a refusal** (2026-12-24, #30). Today a refusal gives only the first rule in the list that's broken:

  ```python
  return Verdict.refused(messages[0]) if messages else Verdict.approved()
  ```

  Fetch asks for a move to a point outside the flight box while the initial climb is still running. What could go wrong in what Fetch does next if it hears only one of the two broken rules?

- **E74, remembered before the send or after it** (2026-12-24, #215). The flight state remembers a take-off before its command is sent, but a motor stop only after:

  ```python
  # A take-off
  self._set_flight_state(start_flight(...))                  # a flight has started
  self._execute_step(step)                                   # sends the first command up

  # A motor stop
  self._commands.stop_motors()                               # sends it
  self._set_flight_state(end_flight_with_motor_stop(time))   # no flight any more
  ```

  A send can raise an error, and then you can't tell whether the drone got the command. What could go wrong if a motor stop were remembered first, like a take-off?

The next one is E75.
