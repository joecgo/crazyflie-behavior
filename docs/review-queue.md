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

- 2026-12-22, [ADR-0133](decisions/0133-a-decision-has-one-field-per-command-slot-so-no-request-replaces-another.md): a decision has one field per command slot, so no request replaces another; the tick logger runs before the flight end is set, in `loop/tick_logger.py`; and a log message carries its level (Claude's recommendations, accepted by Joe). The level as a small enum, not Python's number, so no behavior imports `logging`: Claude's detail, kept by Joe.
- 2026-12-22, [ADR-0132](decisions/0132-behaviors-and-the-safety-rules-decide-from-one-tick-context-the-snapshot-the-flight-state-and-the-limits.md): behaviors and the safety rules decide from one tick context: the snapshot, the flight state and the limits. Joe's: every behavior knows every safety limit; the snapshot holds nothing from an earlier snapshot; the tick step holds the flight state from #216 on, over Claude's adapter; a newer movement command ends a move without a failure, over Claude's draft; and the name `TickContext`, over Claude's `TickInputs`. Gemini's, added by Joe: the flight state keeps the fact a rule needs, not old readings. Claude's recommendations, accepted: the limits as data in the tick context, the whole flight state beside the snapshot, the rules taking the tick context too, the battery's part in #216, and the operator's inputs with #205. Claude's detail, kept by Joe: the program hands the limits to the tick step, and the safety layer keeps no copy.
- 2026-12-22, [ADR-0131](decisions/0131-a-recording-names-each-broken-safety-rule-beside-its-reason-and-a-new-rule-needs-no-new-format-version.md): a recording names each broken safety rule beside its reason, and the failsafe program passes only if the low battery is the only broken rule (option A, Claude's recommendation, accepted by Joe). Names that say what's wrong, no new format version for a new rule, and building it with #30: the same. One enum in `safety/requests.py`, a rule's function returning its name, the safety layer keeping the failed tick's broken rules, and a test that lists every name: Claude's details, kept by Joe.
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

## Project reviews

One line for each project review, even one that found nothing: date, what it
reviewed (a commit or range, or "uncommitted" and the files), its level, and
`fresh` if it ran.

- 2026-12-16, uncommitted: `safety/safety_layer.py` (docstring only: the "land now" and "hover" to-do removed, ADR-0120), `docs/glossary.md`, `README.md`. Run inline by its steps, level low (no code changed), no `/code-review` subagents; one finding.
- 2026-12-17, pull request #73 (`a1f3ce8..8b37e85`, docs only: ADR-0121, the glossary, the backlog, the ADR index, ADR-0087 and ADR-0034's status lines, ARCHITECTURE.md, next-up). Run inline by its steps, level low (no code changed), no `/code-review` subagents; four findings.
- 2026-12-17, pull request #76 (`6294e83`): `docs/choosing-what-to-test.md`, `docs/coding-style.md`, `CLAUDE.md`, `README.md`. Run inline by its steps, level low (docs only), no `/code-review` subagents; six findings, one of them wrong.
- 2026-12-18, uncommitted on pull request #73's branch after `4330b5f`: ADR-0121's build (`take_off_and_landing_events.py`, `drone/crazyflie/take_off_and_landing.py`, `drone/crazyflie/adapter.py`, `drone/interface.py`, `drone/mock_adapter.py`, `loop/tick_step.py`, `recording/`, `programs/bench.py`, `programs/faults/fault_drone.py`, `tools/convert_recordings_v2_to_v3.py`, their tests, ARCHITECTURE.md, the glossary and the decision docs). Level high, `fresh`; nine findings.
- 2026-12-23, `a6750c8` and the changes from pull request #84's comments (`8ad543a` to `cd3a323`, uncommitted then), code and tests: `safety/`, `snapshot.py`, `drone/crazyflie/bad_flow_zone.py`, `drone/crazyflie/touchdown.py`, `recording/encoding.py`, `programs/log_file_check.py`, the three behaviors that read a verdict, and their tests. Level high, `fresh`; twelve findings, no bug from these changes. Not covered: the docs (ADR-0131 to ADR-0133 among them), and the wording fixed after it.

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
- 2026-12-23, `src/crazyflie_behavior/programs/log_file_check.py:86`: the log of a hover cut short by a stop request has its landing averaged in, so a hover thrust over the limit can say "go on" (run on a made-up log). Older than this change. Open: Joe decided the fix (2026-12-23), and it waits for pull request #85.
- 2026-12-23, `src/crazyflie_behavior/drone/crazyflie/touchdown.py:4`: the docstring said the motors stop only once touchdown is confirmed, but the final descent's time limit stops them too. Older than this change. Fixed in `cd3a323`.
- 2026-12-23, `src/crazyflie_behavior/safety/rules.py:89`: Claude's rewording of the comment on missing values was wrong: with the height missing, the flow rule can return a message too (ADR-0064). Fixed before the commit, `0ed2f07`.
- 2026-12-23, `src/crazyflie_behavior/programs/log_file_check.py:167`: the landing rule compares a message's text, against the coding style's new "Reason, rule, or message". Older than that rule. Open: a TODO there; the landing becomes an enum once pull request #85 is merged.
- 2026-12-23, `src/crazyflie_behavior/recording/encoding.py:49`: "free to change" read as if a flight end reason's recorded name could change; only the enum's sentence can. Fixed in `cd3a323`.
- 2026-12-23, `src/crazyflie_behavior/safety/rules.py:157`: nothing said that an out-of-range or invalid down range passes its rule. Fixed in `0ed2f07`.
- 2026-12-23, `src/crazyflie_behavior/safety/requests.py:114`: "Nothing is clamped yet" was a to-do without a TODO. Fixed in `0ed2f07`.
- 2026-12-23, older wording that was hard to follow, in 8 places: `src/crazyflie_behavior/snapshot.py:165`, `src/crazyflie_behavior/safety/rules.py:56` and `:280`, `src/crazyflie_behavior/drone/crazyflie/touchdown.py:46`, `src/crazyflie_behavior/recording/encoding.py:106`, `src/crazyflie_behavior/programs/log_file_check.py:9`, `:34` and `:61`. Fixed in `d706759`, `0ed2f07` and `cd3a323`.
- 2026-12-23, `src/crazyflie_behavior/safety/rules.py:396`: `get_safety_pre_check_failures` and `SafetyEvents.pre_check_failures` hold messages but aren't named for them. Left until backlog #30, which makes each failure a rule name with its message (ADR-0131). Joe's call.
- 2026-12-23, `docs/glossary.md:183`: *Safety rule* reads as if each rule already has a name in the code, but the names come with backlog #30. Open: the new wording needs Joe's OK.
- 2026-12-23, `docs/decisions/0130-the-safety-rules-live-in-a-module-that-only-decides-and-the-safety-layer-acts-on-their-answers.md:67`: its last line pointed at the *Rule list* sentence that Joe took out of the glossary. Fixed in `0ed2f07`.
- 2026-12-23, `docs/review-queue.md:130`: E70's code still had the key `reason`, which ADR-0131 now calls `message`. Fixed.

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

- E67, ADR-0125's flight state, 2026-12-19: `flight` holds when the flight started, and the estimate reset does nothing while the drone may be flying. A behavior's bug gets both of these approved in one tick:

  ```python
  flight = advance(flight, readings, sent_commands=())   # at the tick's snapshot: the drone is on the floor
  ...
  drone.take_off(0.5)      # sent first
  drone.reset_estimate()   # sent right after, in the same tick
  ```

  (1) If `advance()` ran only at the snapshot, would the reset be sent, and why? (2) What would be wrong with sending it then?

- E68, ADR-0129's tick logger, 2026-12-22: the tick logger works out which refusals to log like this:

  ```python
  held = frozenset((type(refusal.request), refusal.rule) for refusal in refusals)  # this tick's, every attempt
  new = held - self._held_last_tick   # the ones to log
  self._held_last_tick = held
  ```

  Fetch asks for a move outside the flight box on ticks 1, 2 and 4, but not on tick 3. (a) On which ticks is a line logged? (b) `Streak` needs a call to `end()`. Why doesn't this code need one?

- E70, ADR-0131's rule names, 2026-12-22: a recording will hold each broken safety rule like this:

  ```json
  {"rule": "low_battery", "message": "battery at 3.00 V (land below 3.20 V)"}
  ```

  (1) A replay test checks that a recorded flight was ended by the low battery. Why should it compare `rule`, not `message`? (2) Next month you add a rule named `too_far_away`, and the format version stays the same. The reader keeps `rule` as plain text. If it accepted only the names it knows, what would happen when last month's code reads a new recording?

- E71, ADR-0132's flight state, 2026-12-22: the tick step will keep the flight state, which says whether a flight has started. A first version of its update is:

  ```python
  sent = self._safety_layer.send()    # the take-off goes out, then the chirp's send raises an error
  self._flight_state = advance(self._flight_state, sent, tick.snapshot.time)
  ```

  The program's exit then lands a drone that has started a flight, and only closes the link for one that hasn't. Closing it sends a zero-thrust setpoint. (1) What does the flight state say after this tick, and what happens to the drone at the exit? (2) What has to change in the code above?

- E72, ADR-0133's fields, 2026-12-23: a behavior will return its whole decision at once, with one field per command slot. The rejected design held a tuple of requests, where a later movement request replaces an earlier one with a warning:

  ```python
  Decision(status=..., next_state=..., movement=Hover(), buzzer=Chirp())     # chosen
  Decision(status=..., next_state=..., requests=(Hover(), Chirp(), Land()))  # rejected: Land() replaces Hover()
  ```

  (1) A bug asks for both `Hover()` and `Land()` in one tick. With each design, what catches it, and when? (2) A behavior ends while the drone is in flight, and its decision on that tick has `movement=MoveTo(...)`. What does the drone do, and what in the recording shows both?

The next one is E73.
