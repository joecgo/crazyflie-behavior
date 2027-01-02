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

- 2026-12-29, #221, `behaviors/behavior.py:88`: the four base classes go: a behavior is a start state and one function, the
  tick step and the clock are protocols, a tuning group is plain data (my call).
- 2027-01-01, #221, `drone/crazyflie/adapter.py:451`: the adapter's waits are plain loops, and what a timeout means is the
  code after the loop (my call).
- 2027-01-01, #221, `loop/tick_plan.py:120`: a stop request is an argument of `plan_tick`, which ends the flight before the
  safety pre-check, so the stop request is the reason when both come on one tick (my call).
- 2027-01-01, #221, `tests/architecture/test_dataclass_rules.py:91`: three new rules: no class of the project is a base
  class, no function inside a function in `behaviors/`, and no class there that could change (my call).
- 2027-01-01, #221, `loop/tick_logger.py:59`: the misplaced changing fields and the five classes that tied things together
  (`CrazyflieCommands`, `LogBlocks`, `ForgedLowBattery`, `TickLogger`, `FakeDrone`) go into #221 too, after I saw the list of
  classes that stay (my call). `DroneInterface.emergency_stop` stays as it is.
- 2027-01-01, #221, `drone/crazyflie/adapter.py:122`: whether the drone was seen on the floor is a field of the connection,
  not a local variable: after Ctrl+C right after connect, `disconnect()` needs it to not drop a flying drone (Claude's
  detail).
- 2027-01-01, #221, `drone/crazyflie/written_profile.py:31`: the names `WrittenProfile`, `PacketReceiver`, `MovementCommands`,
  `LogStreaks` and `write_tick_messages` (Claude's details).
- 2027-01-01, #221, `tests/`: 25 tests go, and 16 lose cases, by `docs/choosing-what-to-test.md`. Nothing fails any more if
  the hover program gets its climb speed option back (my call).
- 2027-01-01, #221: of the project review's ten findings, 6 to 10 are fixed and 1 to 5 stay (my call).
- 2027-01-01, #221, `flight_state.py:157`: three names said the wrong thing: `take_over_flight` (the function) is
  `make_taken_over_flight`, `_prepare_to_close_link` is `_send_last_commands`, and `take_off_height_speed` is
  `steady_climb_speed` (Claude's details).
- 2027-01-01, #221, `drone/crazyflie/written_profile.py:31`: `WrittenProfile` has a file of its own, not `link.py`, by
  `ARCHITECTURE.md`'s "When to split a module": nothing else in `link.py` touches its state, and it changes with the thrust
  base and the velocity cap, not with how cflib connects. So five modules import cflib (my call).
- 2027-01-02, #221, `drone/crazyflie/adapter.py:89`: what a run sets once for the Crazyflie adapter is one value,
  `CrazyflieSettings`, passed to `connect()` and kept in the connection, not in the adapter. The clock stays in the
  adapter. Its methods that only work out an answer are pure functions (my call).

## Project reviews

One line for each project review, even one that found nothing: date, what it
reviewed (a commit or range, or "uncommitted" and the files), its level, and
`fresh` if it ran.

- 2027-01-01, #221: 0e3e42e..ee3072f, high, fresh. No bug that would change a flight. 2,000 random flights of
  whole programs on the fake cflib, main against the branch, sent the drone the same calls in the same order.
  Ten findings, below, most serious first.
- 2027-01-01, #221: `e18e6ee` alone, the fix of finding 6, very short, fresh. No change in behavior found, and simpler.
  The link closed the right way after Ctrl+C at each of 418 points. Two low findings, the last two below.

## Findings

One line each: date, `file:line`, the finding in a few words, its outcome
(fixed in `<hash>`, open, or the user's call).

- 2027-01-01, #221, `programs/rescue_landing.py:76`: no test fails if `sys.exit(main())` stops passing the exit
  code on, so a failed rescue, hover, failsafe or bench run would end as a success. The code is right today, and
  the gap is older than #221. Not fixed in #221 (my call).
- 2027-01-01, #221, `programs/failsafe.py:103`: no test runs the failsafe program as a program, so a lost clock or
  start line (line 153) would show up first at the field session. Older than #221. Not fixed in #221 (my call).
- 2027-01-01, #221, `tests/drone/crazyflie/test_adapter_status.py:17`: it sets crashed and tumbled together, so the
  two flags could be swapped. The drone would still land, but the log and the recording would name the wrong one.
  Older than #221. Not fixed in #221 (my call).
- 2027-01-01, #221, `tests/architecture/test_dataclass_rules.py:118`: the check that no behavior can remember
  something between ticks misses `Behavior[State](...)`, `behavior.Behavior(...)`, a lambda that gets a name first
  and a mutable default argument. No behavior does this today. Not fixed in #221 (my call).
- 2027-01-01, #221, `loop/tick_plan.py:149`: `get_new_flight_end` compares times, so after an error a second tick at
  the same time records the flight end twice. It needs two equal clock readings: seen on the sim clock
  only. Not fixed in #221 (my call).
- 2027-01-01, #221, `drone/crazyflie/adapter.py:103`: `_Connection` ties how to close the link to the tick's latest
  snapshot, so each tick replaces the whole connection, and `connect()`'s own copy is out of date after line 199.
  Using that copy would forget that the drone was seen on the floor: one test catches it. Fixed in `e18e6ee`: the
  snapshot is a field of its own, and `connect()` keeps no copy.
- 2027-01-01, #221, `docs/coding-style.md:358`: "one frozen dataclass, in one field ... as the tick step does with
  `_state`", but the tick step has two such fields now (`loop/tick_step.py:70`), and `PacketReceiver` has four. Both
  were approved, so it's the sentence that's out of date. Fixed in the commit that changes this line: values that must agree go in
  one field, and values that can't disagree get a field each.
- 2027-01-01, #221, `docs/next-up.md:48`: the records still have #221 to build, and its five classes to decide on:
  there, in backlog row 221 and in the plan. The decisions made while building aren't in the list above. Fixed in
  the commit that changes this line.
- 2027-01-01, #221, `loop/tick_step.py:90`: new wording that misleads or is hard to read. `run`'s docstring only says
  what a stop request does. Also `drone/fake_drone.py:49`, `programs/faults/forged_low_battery.py:75`,
  `drone/mock_adapter.py:98`, `drone/crazyflie/link.py:107` (a subclass, which is forbidden now), `link.py:185`,
  `adapter.py:224` and `tests/architecture/test_dataclass_rules.py:94`, `:130` and `:164`. Fixed in `7eebd05`.
- 2027-01-01, `programs/rescue_landing.py:14`: older wording, not from #221, that the same read stopped at: this
  docstring and the comment at line 70 don't agree at first sight, `drone/fake_drone.py:118` moves the drone in
  `reset_estimate`, and `timing/clock.py:32` names a backlog item that doesn't exist. Fixed in `7eebd05`, with three
  names.
- 2027-01-01, #221, `drone/crazyflie/adapter.py:181`: no test notices if the line in `connect()` that clears the old
  snapshot goes. It does no harm today, since `connect()` always takes a new snapshot before anything reads one. Stays
  as it is (my call).
- 2027-01-01, #221, `drone/crazyflie/adapter.py:219`: the last `replace` in `connect()` must start from the newest
  connection, or the floor check is forgotten. It's right today, and a slip fails one test and errs the safe way. Stays
  as it is (my call).

## Explain-backs

Explain-back questions, asked only in review packets, never in chat.
One bullet each: its number, topic and date, then the question with the code
it needs. What a full answer covers goes in `drafts/explain-back-notes.md`
under the same number. I can answer by number in any work session.

The next one is E106.
