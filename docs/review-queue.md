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

- 2026-12-30, #216, `drone/crazyflie/commands.py:59`: the setpoint stream is one value, the
  running setpoint. It's set before its send and forgotten only once the setpoint priority's
  release has gone out, so a send that raises can't leave a stream the adapter doesn't know
  about. It stays in the adapter: the flight state can't know what was released.
- 2026-12-30, #216, `flight_state.py:97`: a sent movement holds the phase it was sent for, so a
  final descent is told by its phase, not guessed from its speed. The same setpoint for another
  phase is a new movement.
- 2026-12-30, #216, `flight_state.py:337` and `behaviors/high_level_moves.py:32`: a phase whose
  end time is NaN is over, and no move is worked out from a position that isn't finite, so a
  landing goes on with a NaN estimate.
- 2026-12-30, #216, `drone/crazyflie/log_blocks.py:125`: the take-off block's timer is a class
  of its own. The adapter's `take_snapshot` updates it in plain sight, and making a snapshot
  only copies.
- 2026-12-30, #216, `safety/rules.py:872`: one function judges everything a behavior asks for
  on a tick, so refusing an estimate reset beside a take-off is a safety rule.
- 2026-12-30, #216, `safety/rules.py:891`: the check that a behavior isn't done on the tick of
  its own take-off is in `safety/` too. The tick plan calls it and makes the error; it's no
  refusal. Decided while building (my call).
- 2026-12-30, #216, `safety/rules.py:910`: a request's rules are picked in one function and run
  in one place. A height or a target is a rule too, the last in its list. The answers are the
  same, compared on 150,000 random requests.
- 2026-12-30, #216, `programs/start_up.py:368`: what the interrupt signal does follows from one
  state: connecting, running, landing after an error or stopping. The log no longer says it made
  a stop request that nothing received.
- 2026-12-30, #216, `loop/tick_plan.py:50`: a flight end is one value with its reason, its time
  and the failed pre-check's rules. What's asked for between two ticks waits, and the next tick
  makes the whole flight end. The last tick's time would do for the time limit, but there may be
  no last tick, and the tick logger looks for this tick's time.
- 2026-12-30, #216, `safety/approved_commands.py:60`: an approved movement has a type of its
  own (now `ApprovedFlightCommand`), with the phase it starts. Nothing else carries a phase, and
  only approved requests are sent.
- 2026-12-30, #216, `recording/encoding.py:69`: format version 11 (12 since then), for the sent movement's
  phase. In the 39 converted recordings only the version number changes.
- 2026-12-30, #216, no code: two findings on pull request #99 are left as they are. A level
  descent in the middle of a blind one is still approved, and there's no test double with
  setpoint priority: a send that raises is tested on the fake cflib.
- 2026-12-30, #216, `flight_state.py:178`: after a movement's send the tick step starts its
  phase, and after a motor stop's it ends the flight, two functions instead of one for both.
  Decided while building (my call).
- 2026-12-30, #216, `behaviors/behavior.py:81`: `Decision.requests` lists everything a behavior
  asks for, in the order it would be sent. Decided while building (my call).
- 2026-12-30, #216, `behaviors/high_level_moves.py:28`: the drone's estimated position is named
  after what it holds, `estimated_position` instead of `here`, as in pull request #100 (my
  call). `get_estimated_position` since the commands moved to the behaviors.
- 2026-12-30, #216, `tests/test_flight_state.py`: `test_only_a_final_descent_can_touch_down`
  goes. The new test on a movement sent for the final descent catches its bug and a harder one.
  Decided while building (my call).
- 2026-12-30, #216, no code: `drafts/flight_parts.py`, which gives a flight's parts from its
  recording, isn't committed to `analysis/` yet. It has only read mock flights (my call).
- 2026-12-30, #216, `drone/crazyflie/commands.py:142`: an emergency stop still forgets the
  running setpoint, though it releases nothing: the drone stays locked until it's restarted
  (Claude's detail).
- 2026-12-30, #216, `programs/start_up.py:486`: during the cleanup after a failed connect, the
  first interrupt signal is ignored too, not only a later one (Claude's detail).
- 2026-12-30, #216, `safety/requests.py:52`: a request holds the command it asks for. Behaviors
  make the commands, and the safety rules check the step and its numbers. An approved request is
  sent as its own command, unchanged, but for a move to a point: its command is made in
  `safety/approved_commands.py`, with its duration clamped to the minimum allowed (`c179deb`).
- 2026-12-30, #216, `behaviors/take_off.py`: `take_off_and_landing.py` is split into `take_off.py`,
  `landing.py` and `high_level_moves.py`, and every request type's name ends in `Request` (`c179deb`).
- 2026-12-30, #216, `recording/encoding.py:69`: format version 12, for the command in each
  request. In the 39 converted recordings only the version and how requests are written change
  (`c179deb`).
- 2026-12-30, #216, `behaviors/take_off.py`: `get_climb_progress` answers how the climb is
  going: climbing, with the next step, at the take-off height, or failed, with the reason
  (`641b55d`). It was named `climb` there, which sounded like a command (my call, 2026-12-31).
- 2026-12-30, #216, `behaviors/hover_test.py`: a take-off that doesn't reach the height in time ends
  the hover test failed at once, and the flight end lands the drone (`dd993b0`, amends ADR-0033).
- 2026-12-31, #216, `behaviors/hover_test.py` and `behaviors/failsafe_test.py`: the climb's progress
  gets a name and its fields are read from it, and the take-off's time limit is an `if` inside one
  `Climbing` case, which reads more easily (my call; `5a65757`, `5a8e645`).
- 2026-12-31, #216, `behaviors/landing.py:45`: `land` is `get_next_landing_request`, since it only
  picks the next step to ask for (my call; `50cb9b2`). `_is_low` is
  `_is_at_final_descent_height_this_tick` (my call; `2285767`).
- 2026-12-31, #216, `docs/coding-style.md`: a function that only returns a value is named for it, not
  as if the drone acts. The new functions that broke this are renamed (my call; `6326638`).
- 2026-12-31, #216, `safety/requests.py:179`: a movement request is an arm request or a flight
  request, defined as types, so the tick plan needs no function with exceptions (my call;
  `d572109`). Bug planting found no test for a landing step beside the flight end's landing, so
  `tests/loop/test_tick_plan.py` has that case now.
- 2026-12-31, #216, `drone/crazyflie/adapter.py:211`: `_finish_before_closing` is
  `_prepare_to_close_link` (my call; `c8f4502`).
- 2026-12-31, #216, `drone/connection_helpers.py:17`: `Closing` and `choose_closing` are `LinkClosure`
  and `choose_link_closure`, and the glossary has *Link closure* (my call).
- 2026-12-31, #216, `loop/tick_logger.py:51`: `TickLogger.write` is five steps in one fixed order. A
  flight end's line now always comes after the phase end's line and the behavior's messages, so the
  two orders it had before are gone (my call).
- 2026-12-31, #216, `loop/tick_plan.py:90`: `failsafe_landing` is `failsafe_landing_request`, in the
  tick plan and the tick step record. The recording's own field keeps its name, so the format
  stays 12 (my call).
- 2026-12-31, #216, `loop/tick_plan.py:67`: the behavior's status is None until it has finished a
  tick, so one field says how the behavior is doing and `has_behavior_ticked` is gone (my call,
  amends ADR-0122).
- 2026-12-31, #216, `flight_state.py:351` and `loop/tick_plan.py:204`: `is_command_needed` is
  `is_flight_request_needed`, since at the end of the final descent what's needed is the motor stop,
  and the tick plan names its other half, `has_flight_request` (my call).
- 2026-12-31, #216, `safety/rules.py:750`: after a flight end, a request is approved only if it's in
  `LandingRequest`, one check instead of a list of every request type. A new test has that group
  written out (my call).
- 2026-12-31, #216, `safety/rules.py:622` and `:637`: the hover before a landing may take at most
  the settle duration, and an approach must keep its tuning speed or take at most the shortest
  duration. A plain hover and a climb may take longer, since a landing doesn't wait for them
  (my call; `ed6c574`).
- 2026-12-31, #216, `safety/rules.py:474`: a final descent that's over is refused (my call). A
  blind one too, and a level one may still take over from a blind one that isn't over (Claude's
  detail).
- 2026-12-31, #216, `safety/requests.py:229` and `:243`: two new rule names, `descent_over` and
  `landing_step_too_long`. The format version stays 12 (Claude's detail).

## Project reviews

One line for each project review, even one that found nothing: date, what it
reviewed (a commit or range, or "uncommitted" and the files), its level, and
`fresh` if it ran.

- 2026-12-31, `e4abb18..d6007a5`, high, `fresh` (the source files only, at `fe40a1a`).
  Nothing ran on the drone or the real cflib. The tests were read where they cover the
  safety rules, the tick plan, the tick step, the adapter and the start-up; the others
  were skimmed.

## Findings

One line each: date, `file:line`, the finding in a few words, its outcome
(fixed in `<hash>`, open, or the user's call).

All from 2026-12-31's review, with lines as of `d6007a5`. "#99" means pull request #99's
code.

- 2026-12-31, `safety/rules.py:594` and `:676`: a landing hover or a landing approach that takes too
  long is approved, and the failsafe landing waits for it. No behavior asks for one today. Fixed in `ed6c574`.
- 2026-12-31, `safety/rules.py:775`: a level descent that's over can go on, so the motors may keep
  running on the floor (#99). No behavior does it today. Fixed in `ed6c574`.
- 2026-12-31, `drone_commands.py:7`: says a request is the command itself, which ended with
  `c179deb`. Fixed in `9da27a0`.
- 2026-12-31, `safety/rules.py:78`: says no landing step needs a usable value, but an approach to a
  height needs a finite position estimate. Fixed in `9da27a0`.
- 2026-12-31, `recording/encoding.py:174`: names `take_off` for what's written as
  `whole_take_off`. Fixed in `9da27a0`.
- 2026-12-31, `recording/encoding.py:165` and `:140`: "what was sent" is also said of requests that
  were approved but never sent. Fixed in `9da27a0`.
- 2026-12-31, `safety/requests.py:250`: "no rule list" is no longer true of steering mode's rule. Fixed in `9da27a0`.
- 2026-12-31, `drone/interface.py:46`: `disconnect`'s docstring is wrong about the buzzer and the
  motors when a flight is still started (#99). Fixed in `9da27a0`.
- 2026-12-31, `behaviors/behavior.py:101`: what a behavior may rely on leaves out the velocity
  estimate (#99). Fixed in `9da27a0`.
- 2026-12-31, `flight_state.py:148` and `:205`: say "once sent" for what's worked out before the
  send. Fixed in `9da27a0`.
- 2026-12-31, `docs/decision-backlog.md`, row 58: names a function that has moved. Fixed in `9da27a0`.
- 2026-12-31, `safety/requests.py:262` and `loop/tick_plan.py:222`: the log says "possibly flying"
  where the code checks that a flight is started (#99). Fixed in `9da27a0`.
- 2026-12-31, `safety/requests.py:263`: the log says the behavior sent no command, also when it sent a
  chirp (#99). Fixed in `9da27a0`.
- 2026-12-31, `safety/approved_commands.py:60`: "starts a flight phase" is said of repeated setpoints
  too, and the two approved types have no glossary row. Fixed in `9da27a0`.
- 2026-12-31, `behaviors/hover_test.py:54` and `loop/tick_logger.py:19`: "the log file check" isn't in
  the glossary or explained. Fixed in `9da27a0`.
- 2026-12-31, `.claude/skills/review-packet/list_names.py:55`: misses types written without the
  `type` keyword. Fixed in `46e60a5`.
- 2026-12-31, seven places: hard or inexact docstrings (`drone/crazyflie/log_blocks.py:198`,
  `loop/tick_step.py:45`, `flight_state.py:468`, `drone/crazyflie/commands.py:246`,
  `programs/bench.py:11`, `drone_commands.py:54`, `safety/rules.py:72`). Fixed in `9da27a0`.
- 2026-12-31, `drone/fake_drone.py:119`, `programs/faults/forged_low_battery.py:136` and "VERIFY":
  small gaps in names and comments, older than #99. Left as it is (my call).

## Explain-backs

Explain-back questions, asked only in review packets, never in chat.
One bullet each: its number, topic and date, then the question with the code
it needs. What a full answer covers goes in `drafts/explain-back-notes.md`
under the same number. I can answer by number in any work session.

- **E92** (a note about a send, #216), 2026-12-30. The adapter notes that a setpoint stream is
  running before it sends the setpoint:

  ```python
  self._running_setpoint = LevelSetpoint(vertical_speed)
  self._current_crazyflie().send_packet(packet)  # can raise
  ```

  Say the packet did go out, and then the send raised. What would happen to the next landing if
  the note came after the send?

The next one is E93.
