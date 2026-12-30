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

- 2026-12-27, #216, `loop/tick_plan.py:93`: one pure function plans the whole tick, and
  the tick step is only the shell that logs, sends and records. The `SafetyLayer` class
  goes (#219).
- 2026-12-27, #216, `safety/rules.py:641`: `judge` answers every step of a climb and a
  landing, the motor stop too, with an `ApprovedCommand` or every broken rule. `Clamped`
  goes.
- 2026-12-27, #216, `safety/approved_commands.py:60`: what an approved request is sent
  as, and the phase it starts, is worked out in one module, the only one that makes an
  `ApprovedCommand`.
- 2026-12-27, #216, `safety/requests.py:51`: one request per thing the drone does, with
  no speeds in them: the safety layer has the speeds.
- 2026-12-27, #216, `behaviors/take_off_and_landing.py:40`: `take_off` and `land` pick
  each step from the tick context, for every behavior and for the failsafe landing.
- 2026-12-27, #216, `loop/tick_step.py:102`: a movement counts in the flight state
  before its send, the phase and a motor stop only after it, so a send that raises
  leaves a flight that still has to land.
- 2026-12-28, #216, `flight_state.py:64`: the part between the climb and the landing is
  a phase of its own, and the phases' type is `FlightPhase`.
- 2026-12-27, #216, `flight_state.py:373`: the flight ends when its phase needed a
  command and got none, so a behavior that forgets the landing can't leave the drone in
  the air.
- 2026-12-28, #216, `flight_state.py:69`: a landing asked for in the middle of a move
  hovers for 1 s first, so it doesn't slide sideways into the final descent.
- 2026-12-27, #216, `programs/start_up.py:428`: after an error, a second tick loop runs
  once with the flight marked as over, and lands. The last-resort landing comes only
  after that.
- 2026-12-27, #216, `drone/interface.py:23`: the drone interface is a frozen dataclass
  of five functions, and commands are values. `disarm` goes.
- 2026-12-27, #216, `programs/faults/forged_low_battery.py:86`: a fault drone is a real
  drone's interface with one function swapped, so the `FaultDrone` base class goes. The
  forged battery reading is a new report on every tick.
- 2026-12-28, #216, `drone/connection_helpers.py:1`: what both adapters answer the same
  way when they connect and close is in one module.
- 2026-12-28, #216, `drone_commands.py:118`: the adapters check no command's numbers. A
  tone's pitch is checked where the `Tone` is made.
- 2026-12-29, #216, `loop/decision_loop.py:29`: the decision loop answers `Decided` or
  `Raised`.
- 2026-12-27, #216, `recording/encoding.py:63`: format version 10: each tick has its
  phase end reason and the command each approved request was sent as. The 39 version-3
  recordings are converted, and keep their `land` requests.
- 2026-12-29, #216, `behaviors/hover_test.py:276` and `behaviors/failsafe_test.py:164`:
  if the drone comes down by itself during the take-off, both field tests fail instead
  of taking off again, which would hide what went wrong. Decided while building (my
  call).
- 2026-12-29, #216, `safety/approved_commands.py:74`: `JudgedRequest` and `Attempt` are
  here with `Verdict`, since `safety/requests.py` would otherwise import this module
  back. Eight rows of `ARCHITECTURE.md` differ a little from the plan's text for reasons
  like this one (my call).
- 2026-12-29, #216, `tests/`: 19 older tests go, since another test in their folder
  catches every bug they catch (my call).
- 2026-12-29, #216, `tests/`: 14 small tests beyond the approved list stay. Each catches
  a planted bug that no other test in its folder catches (my call).
- 2026-12-29, #216, `docs/decision-backlog.md`: #79 goes without being built. Behaviors
  ask for each landing step themselves, so there's no landing of the adapter's own left
  to notice (my call).
- 2026-12-29, #216, `recordings/`: the script that converted the old recordings isn't
  committed, since nothing is left to convert (my call).
- 2026-12-29, #216, `loop/tick_plan.py:37`: `TickTuning` is here, not in
  `loop/tick_step.py`, since the tick plan uses it (Claude's detail).
- 2026-12-29, #216, `programs/start_up.py:375`: while the second tick loop lands after
  an error, the interrupt signal changes nothing, so it can't cut that landing short
  (Claude's detail).
- 2026-12-29, #216, `drone/connection_helpers.py:28`: an emergency stop no longer
  shortens the wait for "not flying" when disconnecting. No program calls it, and
  `tools/emergency_stop.py` sends its own (Claude's detail).
- 2026-12-29, #216, `drone/crazyflie/adapter.py:425`: the snapshots of that wait get a
  `dt` of 0, since nothing reads it there (Claude's detail).
- 2026-12-29, #216, `drone/mock_adapter.py:85`: the mock adapter has no tuning any more,
  since it only sends and receives. The fake drone has its own numbers (Claude's
  detail).
- 2026-12-29, #216, `drone/crazyflie/log_blocks.py:168`: the log blocks keep the latest
  snapshot, so the estimate reset's log line shows the estimate its tick decided on
  (Claude's detail).
- 2026-12-29, #216, `flight_state.py:97`: a phase end reason's value is its text for a
  message, so "climb time limit up" is written once (Claude's detail).
- 2026-12-29, #216, `tests/loop/test_random_flights.py:95`: each of the 300 random
  flights is a test case of its own, so a failure names its seed (Claude's detail).
- 2026-12-29, #216, `recording/encoding.py:131`: a converted recording's
  `converted_from` says "format version 3" (Claude's detail).
- 2026-12-29, #216, `loop/tick_plan.py:167`: a behavior that's done on the tick it asks
  for a take-off is an error, by the same path as one that reports interrupted. The
  take-off isn't sent, the log says why, and the run exits with code 1. Dropping the
  take-off quietly would hide the behavior's mistake (my call).
- 2026-12-29, #216, `loop/tick_plan.py:163`: when a behavior's decision is an error, the
  log still gets the behavior's own messages (Claude's detail).
- 2026-12-29, #217: above 0.15 m the climb and the landing use velocity setpoints. The
  climb no longer pauses at the hand-over, and the landing no longer tilts against the
  position estimate's jumps. Not built (my call).

## Project reviews

One line for each project review, even one that found nothing: date, what it
reviewed (a commit or range, or "uncommitted" and the files), its level, and
`fresh` if it ran.

- 2026-12-29, #216's build, uncommitted, high, `fresh` (the source files only).
  The tests were checked by planting 34 bugs, not read line by line: they
  caught 32, and the other two change nothing the drone does. The 39 converted
  recordings hold the same snapshots, requests and timings as before.

## Findings

One line each: date, `file:line`, the finding in a few words, its outcome
(fixed in `<hash>`, open, or the user's call).

- 2026-12-29, `loop/tick_plan.py:167`: a behavior done on the tick of its own take-off
  ended the run in the air, so the last-resort landing landed it and the run passed. No
  behavior did this. Fixed before the build's commit: it's an error now.

## Explain-backs

Explain-back questions, asked only in review packets, never in chat.
One bullet each: its number, topic and date, then the question with the code
it needs. What a full answer covers goes in `drafts/explain-back-notes.md`
under the same number. I can answer by number in any work session.

The next one is E87.
