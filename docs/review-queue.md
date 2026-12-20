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

- 2026-12-20, [ADR-0126](decisions/0126-the-firmwares-velocity-cap-limits-a-moves-speed-and-the-safety-layer-only-paces-it.md): the firmware's velocity cap (0.5 m/s on each axis) limits a move's speed, and a simple formula paces it, in place of ADR-0123's curve math (option B, Joe).
- 2026-12-19, [ADR-0125](decisions/0125-behaviors-run-take-off-and-landing-as-pure-functions-and-the-snapshot-carries-the-flight-state.md): behaviors run take-off and landing as pure functions, and the snapshot carries the flight state (option A, Joe, overriding the flight layer the AI recommended); steps 1 and 2 before #30, step 3 after Fetch's first flight; the failsafe landing, then the last-resort landing, at the program's exit; the climb and descent functions may know the bad-flow zone (Joe).
- 2026-12-19, [ADR-0124](decisions/0124-the-safety-layers-rules-become-rule-lists-and-one-shared-check-finds-a-missing-stale-or-non-finite-value.md): the safety layer's rules become rule lists, and one shared check finds a missing, stale or non-finite value, for the Crazyflie adapter too (option A, Joe). A rule list preferred over conditionals, in the coding style and Q-62 (Joe). When `if` and `match` stay: Claude's wording, kept by Joe. Building it before the rest of #30, and backlog #213 and #214: Claude's details.
- 2026-12-17, [ADR-0123](decisions/0123-move-to-mode-gets-a-speed-envelope-the-safety-layer-picks-each-moves-duration-inside-it.md): move-to mode (was fast mode) gets a speed envelope; the safety layer picks each move's duration and never refuses for speed; a new move replaces a running one (option A, Joe). The name *Move-to mode* and the flight box to the drone's left (+y): Claude's suggestions, kept by Joe. The default values: Claude's, accepted by Joe.
- 2026-12-17, [ADR-0122](decisions/0122-a-behavior-holds-its-state-as-one-frozen-object-per-state-and-its-tick-returns-a-status-the-tick-step-keeps.md): a behavior's state is one frozen dataclass per state with one `match` (option A, Joe), and `tick` returns a status the tick step keeps; the four smaller defaults accepted with A. Two states for flying to a point and landing, and *Behavior status* (Joe). Keeping the ADR-0062 landing flag: Claude's detail.
- 2026-12-16, [ADR-0120](decisions/0120-the-field-test-apps-stop-and-kill-and-the-emergency-stop-script-are-the-operator-controls.md): the field test app's STOP and KILL and the emergency stop script are the operator controls; no hover, hotkeys, PS5 controller or kill latch (Joe). Partly superseding ADR-0013 and ADR-0027, not fully: Claude's detail.
- 2026-12-17, [ADR-0121](decisions/0121-take-off-and-landing-events-reach-the-recording-through-a-drone-interface-method-read-after-the-send.md): take-off and landing events reach the recording through a drone interface method read after the send; phase starts and ends and how touchdown happened; format version 3; the committed version 2 recordings converted once. Built in pull request #73 (2026-12-18).
- 2026-12-17, [ADR-0121](decisions/0121-take-off-and-landing-events-reach-the-recording-through-a-drone-interface-method-read-after-the-send.md), `src/crazyflie_behavior/take_off_and_landing_events.py`: the event type in a module of its own beside `snapshot.py`, so the recording can read it without importing the drone (decided while building, my call).
- 2026-12-18, [ADR-0121](decisions/0121-take-off-and-landing-events-reach-the-recording-through-a-drone-interface-method-read-after-the-send.md), `src/crazyflie_behavior/loop/tick_step.py`: the tick step drains the events in its `finally` on every tick, with or without a recorder, so none carries over to a later tick (Claude's detail).
- 2026-12-18, [ADR-0121](decisions/0121-take-off-and-landing-events-reach-the-recording-through-a-drone-interface-method-read-after-the-send.md), `src/crazyflie_behavior/take_off_and_landing_events.py`: one event type with a kind and five optional numbers (down distance, height, duration, velocity uncertainty and its age), set only where the matching log line gives them (Claude's detail).
- 2026-12-18, [ADR-0121](decisions/0121-take-off-and-landing-events-reach-the-recording-through-a-drone-interface-method-read-after-the-send.md), `src/crazyflie_behavior/drone/crazyflie/take_off_and_landing.py`: a motor stop or emergency stop records an event only when a phase was under way; the event comes before the command, beside its log line (Claude's detail).
- 2026-12-18, [ADR-0121](decisions/0121-take-off-and-landing-events-reach-the-recording-through-a-drone-interface-method-read-after-the-send.md), `tools/convert_recordings_v2_to_v3.py`: the converter writes a `.converting` file, reads it back with the version 3 reader, then replaces the recording; it keeps a cut-off final line, skips version 3 files, and leaves anything else unchanged with exit code 1 (Claude's detail).

## Project reviews

One line for each project review, even one that found nothing: date, what it
reviewed (a commit or range, or "uncommitted" and the files), its level, and
`fresh` if it ran.

- 2026-12-16, uncommitted: `safety/safety_layer.py` (docstring only: the "land now" and "hover" to-do removed, ADR-0120), `docs/glossary.md`, `README.md`. Run inline by its steps, level low (no code changed), no `/code-review` subagents; one finding.
- 2026-12-17, pull request #73 (`a1f3ce8..8b37e85`, docs only: ADR-0121, the glossary, the backlog, the ADR index, ADR-0087 and ADR-0034's status lines, ARCHITECTURE.md, next-up). Run inline by its steps, level low (no code changed), no `/code-review` subagents; four findings.
- 2026-12-17, pull request #74 (`af840da..37e009e`, docs only: ADR-0122, ADR-0123, the glossary, the backlog, the ADR index, ADR-0005, 0030, 0036 and 0062's status lines). Run inline by its steps, level high, no `/code-review` subagents; eight findings.
- 2026-12-17, pull request #76 (`6294e83`): `docs/choosing-what-to-test.md`, `docs/coding-style.md`, `CLAUDE.md`, `README.md`. Run inline by its steps, level low (docs only), no `/code-review` subagents; six findings, one of them wrong.
- 2026-12-18, uncommitted on pull request #73's branch after `4330b5f`: ADR-0121's build (`take_off_and_landing_events.py`, `drone/crazyflie/take_off_and_landing.py`, `drone/crazyflie/adapter.py`, `drone/interface.py`, `drone/mock_adapter.py`, `loop/tick_step.py`, `recording/`, `programs/bench.py`, `programs/faults/fault_drone.py`, `tools/convert_recordings_v2_to_v3.py`, their tests, ARCHITECTURE.md, the glossary and the decision docs). Level high, `fresh`; nine findings.

## Findings

One line each: date, `file:line`, the finding in a few words, its outcome
(fixed in `<hash>`, open, or the user's call).

- 2026-12-16, `README.md:165`: the hardware list still offered a PS5 controller for the operator controls, which ADR-0120 drops (Q-35). Fixed in the same commit.
- 2026-12-17, `docs/glossary.md:230` and `:232`: the *Event* row and the new *Take-off and landing event* row described the events as recorded today, but nothing is built (Q-39, Q-46). Fixed in the review's commit: both say not built yet, backlog #206.
- 2026-12-17, `docs/decisions/0121-take-off-and-landing-events-reach-the-recording-through-a-drone-interface-method-read-after-the-send.md:58`: ADR-0121 named "the Flight Viewer (chapter 4)", which nothing in the repo or glossary defines (Q-38). Fixed in the review's commit: "a planned page that shows recorded flights".
- 2026-12-17, `docs/decision-backlog.md:21`: backlog #206 left out the golden file a format change rewrites (Q-57, ADR-0089). Fixed in the review's commit.
- 2026-12-17, `docs/decision-backlog.md:21`: nothing says what happens to take-off and landing events no tick step drains: the bench program calls the update itself, and the landing at disconnect runs after the tick loop. Without a rule the list grows unread. Fixed: Joe chose to drop them there (2026-12-17); added to #206 and ADR-0121's failure modes.
- 2026-12-17, `docs/decisions/0123-move-to-mode-gets-a-speed-envelope-the-safety-layer-picks-each-moves-duration-inside-it.md:53`: said a stale velocity estimate fails the safety pre-check; the pre-check doesn't check it (`safety/safety_layer.py:306`). Fixed in `a0e7c00`: the `MoveTo` rule checks it, as the take-off rule does (ADR-0101).
- 2026-12-17, `docs/decisions/0123-move-to-mode-gets-a-speed-envelope-the-safety-layer-picks-each-moves-duration-inside-it.md:34`: the shortest duration for a target where the drone already is comes out 0, and the adapter's `move_to` raises on that (Q-60). Fixed in `a0e7c00`: never under the minimum move duration.
- 2026-12-17, `docs/decisions/0123-move-to-mode-gets-a-speed-envelope-the-safety-layer-picks-each-moves-duration-inside-it.md:42`: the safety layer would approve a move during the initial climb, which the adapter ignores (ADR-0056), so a behavior's deadline runs with the drone not moving. Fixed in `a0e7c00`: refused during the initial climb (Joe's call).
- 2026-12-17, `docs/decisions/0123-move-to-mode-gets-a-speed-envelope-the-safety-layer-picks-each-moves-duration-inside-it.md:3`: ADR-0123 and ADR-0005 sent move-to mode's approval criteria to #209 (the test conversion), and #10 still held them under the old name. Fixed in the review's commit: both point to #10, renamed, and #211 points to #10.
- 2026-12-17, `ARCHITECTURE.md:265`, `docs/next-up.md:36`: still said how the outcome travels is open, after ADR-0122 settled it; #112 and #30 didn't list the records their builds change (Q-35). Fixed in the review's commit.
- 2026-12-17, `docs/decisions/0123-move-to-mode-gets-a-speed-envelope-the-safety-layer-picks-each-moves-duration-inside-it.md:14`: the curve's factors were read on the firmware's master branch, with no facts register row (Q-01); the acceleration factor is 7.51. Fixed in `fa6f54c`: checked at 2026.08 (`54f31e2`), the same curve, with a register row.
- 2026-12-17, `docs/decisions/0041-failsafe-tests-inject-a-fault-into-the-pre-check.md:3`: ADR-0122 changes how the failsafe program reads its pass, and ADR-0041's status line didn't say so (Q-33). Fixed in the review's commit.
- 2026-12-17, `docs/decisions/0005-control-modes-steering-and-fast.md:3` and ADR-0122's Decision: a missing period and an unwrapped line. Fixed in the review's commit.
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

## Explain-backs

Explain-back questions, asked only in review packets, never in chat.
One bullet each: its number, topic and date, then the question with the code
it needs. What a full answer covers goes in `drafts/explain-back-notes.md`
under the same number. I can answer by number in any work session.

- E63, ADR-0121's take-off and landing events, 2026-12-17: the tick step will read the events like this:

  ```python
  self._safety_layer.send()        # sends this tick's approved commands to the drone
  events = self._drone.drain_events()
  ```

  And `TakeOffAndLanding.land()` does this during the initial climb:

  ```python
  elif isinstance(self._phase, _InitialClimb):
      self._start_final_descent(snapshot)   # the phase changes right here, inside the send
  ```

  If `drain_events()` ran before `send()`, which event would be recorded on the wrong tick, and which tick would it land on?

- E65, ADR-0124's rule lists, 2026-12-19: the rules for a take-off request become a list, and a request is refused with the first rule it breaks:

  ```python
  _TAKE_OFF = (
      _armed,
      _not_flying,
      _usable(_BATTERY),   # there, fresh and finite
      _take_off_battery,   # at or above the take-off limit; a missing voltage breaks it too
      ...
  )
  ```

  Someone swaps `_usable(_BATTERY)` and `_take_off_battery`. (1) Could a take-off be approved that was refused before? (2) What can change?

- E66, ADR-0126's velocity cap, 2026-12-20: during a `go_to`, the firmware works out the speed it asks for like this, on each axis on its own:

  ```c
  // error = the curve's point now - where the drone is
  speed = constrain(2.0f * error, -0.55f, 0.55f);   // 0.5 m/s, plus the firmware's 10%
  ```

  (1) A bug sends a 2 m move with a duration of 0.1 s. What does the drone do, and how fast does it go? (2) Why can a diagonal move still be faster than 0.55 m/s?

- E67, ADR-0125's flight state, 2026-12-19: `flight` holds when the flight started, and the estimate reset does nothing while the drone may be flying. A behavior's bug gets both of these approved in one tick:

  ```python
  flight = advance(flight, readings, sent_commands=())   # at the tick's snapshot: the drone is on the floor
  ...
  drone.take_off(0.5)      # sent first
  drone.reset_estimate()   # sent right after, in the same tick
  ```

  (1) If `advance()` ran only at the snapshot, would the reset be sent, and why? (2) What would be wrong with sending it then?

The next one is E68.
