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

- 2026-12-27, #216, no code yet: #218 is built before #216, and the version 3 recordings are converted with #216, which
  changes the format last (my call).
- 2026-12-27, #219, no code yet: the `SafetyLayer` class goes, in #216 (my call). The flight end moves into the tick
  step's state, and the tick step sends only what `judge` made.
- 2026-12-27, #216, no code yet: a behavior asks for each step of a climb or a landing, one request for each and no
  speeds in them (my call). So the safety layer judges the motor stop too.
- 2026-12-27, #216, no code yet: the drone interface becomes a frozen dataclass of five functions, and commands become
  values (my idea).
- 2026-12-27, #216, no code yet: the recording keeps why each phase ended, in place of the take-off and landing events
  (my idea).
- 2026-12-27, #216, no code yet: after an error, a second tick loop lands the drone with the same tick step (my call). A
  second error goes to the last-resort landing.
- 2026-12-27, #216, no code yet: the flight ends when a climb or a landing needed a command and got none (my call).
- 2026-12-27, #216, no code yet: after a flight end, only a landing step or the motor stop is approved, and `Hover` is refused
  during a take-off and a landing, as a move is (my call).
- 2026-12-27, #216, no code yet: `safety/approved_commands.py` works out what an approved request is sent as (my name for
  it). The tick step sends it.
- 2026-12-27, #216, no code yet: eight new recorded names, six safety rules and two flight end reasons, and the old
  recordings keep their `land` requests (my call).
- 2026-12-27, #216, no code yet: `disarm` goes (my call). Fetch doesn't need it to take off again: the drone stays armed
  after a landing, then arms itself.
- 2026-12-27, #216, no code yet: the tick step keeps the flight state and calls `connect()` and `disconnect()` (my call).
  The tick loop goes on keeping only its timing.
- 2026-12-27, #216, no code yet: one pure function, `plan_tick`, plans the whole tick, and the tick step only takes the
  snapshot, keeps the state, sends and records (from my question about "functional core, imperative shell").
- 2026-12-27, #216, no code yet: the hover before a landing is `HoverBeforeLanding`, with the phase `LandingHover`. It
  ends with a phase end reason, so a behavior that stops asking can't leave the drone hovering (my call).
- 2026-12-27, #216, no code yet: a program reads one `RunResult` from the tick step after a run (my call).
- 2026-12-27, #216, no code yet: a climb's height is checked alone, not its whole target. The flight box starts at
  exactly 0 in x and y, so an estimate 1 cm off would refuse the climb (Claude's detail).
- 2026-12-28, #216, no code yet: the phase type becomes `FlightPhase`, and the part between the climb and the landing gets
  a phase, `Cruise` (my call), so None no longer means both on the floor and in the air. No phase before the initial
  climb: that wait is the behavior's own state.

## Project reviews

One line for each project review, even one that found nothing: date, what it
reviewed (a commit or range, or "uncommitted" and the files), its level, and
`fresh` if it ran.

## Findings

One line each: date, `file:line`, the finding in a few words, its outcome
(fixed in `<hash>`, open, or the user's call).

- 2026-12-27, from #94, `docs/glossary.md:107`: *Drone interface* said behavior code uses it. Fixed: the safety layer,
  the tick step and the programs do (my call). #216 rewrites the row again.
- 2026-12-27, from #94, `src/crazyflie_behavior/safety/safety_layer.py:143` and
  `src/crazyflie_behavior/drone/crazyflie/adapter.py:398`: the streak counted by hand and the helper that's the same in
  both adapters stay until #216, which removes them (my call).
- 2026-12-28, from #94, `src/crazyflie_behavior/drone/mock_adapter.py:371`: more code that's the same in both adapters,
  which #216's plan missed: the lost link's closing lines, `connect()`'s two refusal texts, and the checks on a move's
  duration and a take-off's height. Open: noted in `docs/decision-backlog/216.md`, to fix in that build.
- 2026-12-28, from #94, `src/crazyflie_behavior/safety/rules.py:59`: Joe asked whether the list of exceptions above the
  safety rules is worth maintaining. Fixed: the list is gone, and each rule's docstring says its own.

## Explain-backs

Explain-back questions, asked only in review packets, never in chat.
One bullet each: its number, topic and date, then the question with the code
it needs. What a full answer covers goes in `drafts/explain-back-notes.md`
under the same number. I can answer by number in any work session.

- **E83. What counts before a send, and what after (2026-12-27).** A send can raise an error, and then nobody knows
  whether its packet went out. Take-off and landing keeps the flight state right anyway, by when it changes it. Why does
  a take-off count before its send, but a motor stop only after it?

  ```python
  # A take-off:
  self._set_flight_state(start_flight(...))              # from now on, a flight is started
  self._execute_step(step)                               # sends the first setpoint up; may raise

  # A motor stop:
  self._commands.stop_motors()                           # may raise
  self._set_flight_state(end_flight_with_motor_stop(time))
  ```

The next one is E84.
