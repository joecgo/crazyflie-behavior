# Review queue

Decisions, review findings and explain-backs waiting for my next code
review. `/decide` and `/project-review` add to it as they go;
`/review-packet` posts each decision and finding as a comment on the review's
pull request, puts the explain-backs in the review packet, then empties all
four lists.
One writer at a time (`CLAUDE.md`, "One writer").

**Already read, so not for the next review:** the decisions of 2027-01-01 below, except #217's, #58's and #221's, the first two project
reviews and the first three findings. They belong to pull request #102, `3c1e397` to `a09c7db`, which
I've read. The next review starts after `a09c7db`.

## Decisions

One line each: date, backlog number, `file:line` where it shows in the code
(when it has one), and the choice and why in a few words. A choice made while building says
how it was made: decided while building (my call), kept as built (a choice I
left unticked or skipped), or Claude's detail.

- 2027-01-01, #216, `safety/approved_commands.py:140`: the plain commands are the default case, so a
  new sound request needs no change here. Pyright still reports a flight request without a case,
  unless it holds a plain command (my call).
- 2027-01-01, #216, `safety/rules.py:74`: the comment above the safety rules is rewritten in plain
  words, with an "in short" (my call).
- 2027-01-01, #216, `safety/rules.py:75`: every rule that needs a value gives the requiring rule's answer
  when it's missing, where eight functions said nothing before. Which rules to exempt is then no
  question. What's reported is the same: 460,000 random cases agree (my call).
- 2027-01-01, #216, `flight_state.py:191`: `count_movement_before_send` is merged into
  `add_movement`, which now takes a take-off too and starts a new flight for it. A name that says
  when to call it was strange, and the comment at the call says that instead. Its docstring and
  `start_phase`'s (line 164) are reworded (my call).
- 2027-01-01, #216, `safety/approved_commands.py:54`: a command "belongs to" its flight phase, where the
  docstrings, the glossary and `ARCHITECTURE.md` said it was "sent for" it, which was hard to read
  (my call).
- 2027-01-01, #216, `safety/rules.py:893`: `_judge_beside_a_take_off` is
  `_refuse_estimate_reset_with_take_off`, since the old name read as judging whatever isn't a take-off
  (my call). No project review ran: it's a rename and a docstring.
- 2027-01-01, `tests/`: no test uses a private name any more, with no change to `src/`, and
  `docs/coding-style.md` says so for tests too (my call).
- 2027-01-01, #216, `behaviors/behavior.py:97`: `decide`'s docstring no longer lists which values the
  safety pre-check leaves usable, and points to `get_pre_check_failures`: a list is hard to keep true (my
  call). No project review ran: it's a docstring.
- 2027-01-01, #216, `behaviors/behavior.py:97`: `decide`'s docstring names `is_value_usable` as the check
  for any other value, since pyright catches a missing value but not a stale or non-finite one (my call).
- 2027-01-01, `tools/tour_link_loss.py:94`: it finds `connect()`'s line through the fake cflib's public
  `lose_the_link()`, not a private method. The tour page it writes is the same.
- 2027-01-01, #216, `recording/encoding.py:623`: the plain commands are the default case in
  `_encode_command` too (my call).
- 2027-01-01, #216, `drone_commands.py:123`: `PlainCommand` is defined once, beside the commands. The
  approved plain command and the recording's encoding both use it (Claude's detail).
- 2027-01-01, #217, `take_off_and_landing_tuning.py:29`: velocity setpoints climb at 0.4 m/s and land at 0.3 m/s (my call).
- 2027-01-01, #217, `behaviors/take_off.py:101`: the climb's last 20 cm is one `go_to` without a duration, so the drone doesn't stop
  below the top. It replaces my first pick, 12 cm and 0.5 s (my call).
- 2027-01-01, #217, `flight_state.py:433`: without a down range distance, a landing goes into the final descent at
  once, at any height. Without flow, it does so once its braking is over (my call).
- 2027-01-01, #217, `flight_state.py:364`: every landing approach brakes for its first 0.5 s, also without flow,
  whether or not the drone was moving (my call, which changes my earlier one). Before, only a landing in the middle of a
  move braked. Our code had to guess that from the commands it had sent, and four sequences of commands fooled it. The
  price: if the speed estimate runs away in a hover at 0.5 m, the drone drifts 85 cm, not 57 (model). The landing hover
  goes (my call).
- 2027-01-01, #217, `take_off_and_landing_tuning.py:35`: the steady climb and the landing approach may take 1 s longer than planned (Claude's pick,
  which I accepted).
- 2027-01-01, #58, `behaviors/landing.py:54`: settled by #217 (follows from it).
- 2027-01-01, #217, `ARCHITECTURE.md:274`: one new "never": no velocity setpoint at or below the final descent height,
  without a down range distance, or without flow once the braking is over (my call).
- 2027-01-01, #217, `tests/drone/crazyflie/test_adapter_commands.py:148`: the plan's test double with the setpoint
  priority isn't built. One new case covers the only hand-over bug that no test caught (my call).
- 2027-01-01, #217, `behaviors/high_level_moves.py`: `make_hover` is removed, since nothing called it or tested it
  any more, where the plan kept it. `HoverRequest` and its rule stay (my call). Then the file went too, since only
  `take_off.py` used what was left (my call).
- 2027-01-01, #217, `safety/rules.py:785`: from the end of the initial climb on, a drone whose status doesn't say flying
  1 s after the take-off counts as down, so the take-off fails and the motors stop. Before, only from the cruise on. On
  all 11 recorded real take-offs the status said flying within 0.10 s (kept as built; I want to see it in context).
- 2027-01-01, #217, `safety/requests.py:225`: the new rule names `not_taking_off`, `approach_over` and `wrong_velocity`,
  which recordings keep. `landing_goes_up` and `landing_step_too_long` are out of use for good
  (`tests/safety/test_requests.py:78`) (kept as built; I want to see it in context).
- 2027-01-01, #217, `flight_state.py:315`: a steady climb under way keeps its own take-off height, and no rule refuses a
  request for another one. If the last move is then over 20 cm away, that move is refused and the drone lands (kept as
  built; I want to see it in context).
- 2027-01-01, #217, `tests/loop/test_random_flights.py:154`: the random flights check every command that reached the
  drone for the plan's nevers 1 to 5 (kept as built; I want to see it in context).
- 2027-01-01, #217, `loop/tick_logger.py:127`: a landing that skips its approach logs why, as text only. Turned down: a new
  phase end reason, which recordings would keep too (my call).
- 2027-01-01, #217, `tests/loop/test_random_flights.py:121`: on a fifth of the random flights the estimated height
  sticks, so that only the backup time ends the steady climb (my call).
- 2027-01-01, `safety/limits.py:37`: `move_max_average_speed` is 0.2 m/s, not 0.5, and a move's duration is its distance
  divided by that, without the factor of 2.5. So the number is now the average that its name says. Every move takes as
  long as before. The factor is only in the test that keeps a move from rest under the velocity cap
  (`tests/architecture/test_tuning_rules.py:167`) (my call).
- 2026-12-29, #221, no code yet: no class of the project is a base class. Joe's
  test: simple means not tied together (Rich Hickey), and it's a refactor before
  Fetch.
- 2026-12-29, #221, no code yet: a behavior is a start state and one function, so
  a decision isn't tied to the object that holds its settings.
- 2026-12-29, #221, no code yet: the tick loop takes one function, and a stop
  request is one of its arguments, not a second call that must come first.
- 2026-12-29, #221, no code yet: `plan_tick` ends the flight on a stop request,
  since that's a decision. Turned down: the tick step's `run`.
- 2026-12-29, #221, no code yet: two rules for tests to enforce. No class in `src/`
  inherits another class of the project, and no function sits inside a function in
  `behaviors/`, where it could remember something between attempts.
- 2026-12-29, #221, no code yet: `Clock` and `TickStep` are protocols, which
  reverses ADR-0010. pyright now runs on every push.
- 2026-12-29, #221, no code yet: a tuning group is plain data, and the run that
  lists it names it.
- 2027-01-01, #221, no code yet: the Crazyflie adapter's three waits are plain `for` loops, each of which says for itself
  what running out of time means. Turned down: a helper that gets functions and returns the last value it read, which
  was still too complex (my call).

## Project reviews

One line for each project review, even one that found nothing: date, what it
reviewed (a commit or range, or "uncommitted" and the files), its level, and
`fresh` if it ran.

- 2027-01-01, `bef6b40..1d8de1e`, high: the simpler safety rules and plain commands. No bug found,
  and two small findings.
- 2027-01-01, `add_movement`'s merge, uncommitted on top of `85e6593`, high. No bug found, and three small
  findings. Two were hard or inexact words, fixed before the commit.
- 2027-01-01, `3c1e397..a09c7db` (pull request #102), high, `fresh`. No bug found, and 12 small findings:
  eight fixed, all wording, and four left. Not covered: most of `start_up.py`, and the recorder's tests about git.
- 2027-01-01, uncommitted on top of `1f5016b` (#217, the new climb and landing), high. One gap in the braking that no
  program can reach yet, and seven small findings, all fixed. Not covered: the fresh-context read.
- 2027-01-01, the same build with those fixes, high, `fresh`. A bug in the braking fix, which led to the new braking, and
  two gaps in the field-testing steps. The fresh reader found 14 comments that weren't true and about 60 sentences that
  were hard to follow. All fixed. The new braking came after it, so it gets a project review of its own before the
  commit (my call).
- 2027-01-01, two changes of the same build, uncommitted on top of `1f5016b`, high, `fresh`: the braking of every landing
  approach, and a move's duration without a factor. No bug found, and five small findings, all open. 11 bugs planted,
  three not caught.

## Findings

One line each: date, `file:line`, the finding in a few words, its outcome
(fixed in `<hash>`, open, or the user's call).

- 2027-01-01, `tests/safety/test_unusable_values.py:5`: the file turns off pyright's check for private
  names, and the coding style allows that only in modules that import cflib. No exception for tests
  (my call, 2027-01-01). Fixed: the file is deleted, and the other tests use only public names.
- 2027-01-01, `REVIEW.md`, "My reviews": it says a finished review's pull request is merged, but since
  pull request #24 almost all are closed unmerged. Fixed: it says they're closed without merging (my
  call, 2027-01-01).
- 2027-01-01, `flight_state.py:191`: `add_movement` also starts a new flight for a take-off, which its
  name doesn't say, though the coding style asks for that. Left: I chose the merge, and the
  docstring says it.
- 2027-01-01, `docs/coding-style.md:146`: the rule that tests use only public names isn't true of two
  architecture tests, which list private functions by name. Fixed in `cd282e4`: the rule names the exception.
- 2027-01-01, pull request #102's description: it lists `tests/safety/test_unusable_values.py` as deleted, but
  the file came and went within the range. Fixed in the description.
- 2027-01-01, `tests/fake_cflib.py:101`, `tests/drone/crazyflie/test_adapter_connect.py:1383`,
  `tests/recording/test_recorder.py:260`: three comments were no longer true. Fixed in `09328c6`.
- 2027-01-01, `tests/drone/crazyflie/test_adapter_connect.py:327`, `1420` and `1463`,
  `tests/drone/test_telemetry_buffer.py:49`: four comments were hard to follow. Fixed in `09328c6`.
- 2027-01-01, `safety/rules.py:686` and `77`: a docstring asked for a known position for every move, and two rules
  didn't say they still check a stale value. Fixed in `a7c3049`.
- 2027-01-01, `flight_state.py:102`, `safety/rules.py:870`, `safety/approved_commands.py:113`: they still said a
  command starts its phase. Fixed in `a7c3049`: it belongs to it.
- 2027-01-01, `REVIEW.md:134`: the log mentioned the `reviewed` branch, which nothing explains any more. Fixed in
  `cd282e4`.
- 2027-01-01, `loop/tick_step.py:118`: a sentence in `_send`'s docstring had no verb. Fixed in `a7c3049`.
- 2027-01-01, `safety/rules.py:75`: no test checks that eight rules answer for a missing value. Left: the rule that
  requires the value reports it anyway.
- 2027-01-01, `tests/fake_cflib.py:383`: the fake leaves cflib's drivers marked as initialized for the rest of a
  test run. Left: the one test that depends on it loads its own copy.
- 2027-01-01, `tests/drone/crazyflie/test_adapter_telemetry.py:156`: the log block size test skips the battery and
  multiranger blocks. Left: they're too small to reach the limit.
- 2027-01-01, `docs/field-testing/README.md:182`: after the Crazyradio comes out, the steps said the drone keeps
  hovering. Now that's true only in the cruise: in a climb or a landing it goes on for about 2 s, then its motors cut.
  Fixed: the steps say both, and what to do once the motors have cut.
- 2027-01-01, `flight_state.py:364`: a landing without flow didn't brake if a hover had just cut a move short, or if
  the send of the approach's first setpoint raised, since `is_move_under_way` looked only at the latest movement. No
  program asks for a move yet. Fixed: every landing approach brakes, and that function is gone.
- 2027-01-01, `ARCHITECTURE.md:85`: it said `high_level_moves.py` makes the moves that behaviors share, but it made
  none any more. Fixed: the file and its sentence are gone.
- 2027-01-01, `tests/loop/test_random_flights.py:180`: the random flights didn't check the steady climb's backup time, so
  they didn't cover all of the plan's nevers 1 to 5, as its entry above says. Fixed: they check it.
- 2027-01-01, `loop/tick_logger.py:183`: "No down range distance" and "No flow" were also logged when the value was
  only too old, so a telemetry stall read as lost flow. Fixed: the line then says how old the value is.
- 2027-01-01, `behaviors/landing.py:54`: when a landing skipped its approach, nothing logged why, unless the safety
  pre-check failed for the same reason. Fixed: the tick logger does (`loop/tick_logger.py:127`).
- 2027-01-01, `drone/crazyflie/adapter.py:13` and `drone/fake_drone.py:65`: they still said velocity setpoints are for
  steering mode, but every climb and landing streams them now. Fixed.
- 2027-01-01, `tests/loop/test_random_flights.py:192`: a `match` case took out two fields it doesn't check in the
  pattern, against the coding style. Fixed.
- 2027-01-01, `flight_state.py:439`: the first fix for that remembered when a move ends. A hover or a `MoveTo` asked
  for on every tick moved that end on every tick, so a drone that had long stopped still counted as moving. Fixed the
  same way.
- 2027-01-01, `docs/field-testing/README.md:64` and `160`: the steps left out a final descent without a down range
  distance, which goes on to the floor with its motors running, and the ones for a program that dies didn't mention the
  motors cutting. Fixed.
- 2027-01-01, `loop/tick_logger.py:222`: "no flow" didn't say how high the velocity uncertainty was, and a missing one
  read as no flow too. Fixed: the line says both.
- 2027-01-01, `ARCHITECTURE.md:89` and `172`: the tick logger's rows didn't say that it logs why a landing skips its
  approach, or that it needs the flight phases for that. Fixed.
- 2027-01-01, `safety/limits.py:37`: the fresh reader took `move_max_average_speed` for a limit on a move's top speed.
  It limits the average, and the velocity cap limits the top speed, so the name and docstring stay (my call, as on
  2026-12-20 and 2026-12-27). What misled the reader was the formula's factor of 2.5. Fixed: it's gone.
- 2027-01-01, `tests/default_tuning.py:85`: "No two speeds or times alike" wasn't true, since five fields kept their
  defaults. Fixed: they have their own values.
- 2027-01-01, `tests/loop/test_random_flights.py:59` and `204`: they said that the behavior lands, and that no
  setpoint is ever late. It only goes on with a landing that a random request started, and one missed tick passes. Fixed.
- 2027-01-01, `tests/architecture/test_import_rules.py:244`: it said that no other file has a pyright setting, but it
  checks only the package. Fixed.
- 2027-01-01, `safety/rules.py:85`: a rule that still uses an old value has to say so, and `_require_not_flying` and
  `_is_without_flow` didn't. Fixed.
- 2027-01-01, `safety/rules.py:171`: it said that only `_require_on_the_floor` needs a down range distance. A landing
  approach does too. Fixed.
- 2027-01-01, `flight_state.py:62` and `safety/requests.py:90`: they said that a level descent has a fresh down range
  distance. It's only meant to start with one. Fixed.
- 2027-01-01, `flight_state.py:118` and `behaviors/hover_test.py:224`: they said that every time is a snapshot's, but
  some are planned from one. Fixed.
- 2027-01-01, `flight_state.py:567`: it said that nothing else would end an initial climb without a start time. Reaching
  the final descent height would. Fixed.
- 2027-01-01, `flight_state.py:355`: it mixed up the landing approach's planned time and its backup time. Fixed.
- 2027-01-01, `behaviors/landing.py:3` and `behaviors/take_off.py:4`: both said that every behavior uses them. The
  failsafe test doesn't land the drone itself, and the rescue landing doesn't take off. Fixed.
- 2027-01-01, `behaviors/hover_test.py:126`: it said that `Tone` refuses a pitch the buzzer can't play. It refuses one
  that people can't hear. Fixed.
- 2027-01-01, the files of the #217 build: about 60 sentences were hard to follow for a reader who knows only the code and
  the glossary. Fixed. Left: names that their docstrings explain, and "deadline" in `tools/tour_numbers.py:128`, which
  the tour's pages show, so it changes with the tour.
- 2027-01-01, `tests/safety/test_approved_commands.py:106`: no test notices if a landing approach reads the wrong one of
  two tuning values that are alike by default: `min_move_duration` for `landing_brake_time` (both 0.5 s), or
  `steady_climb_backup_time` or `hover_settle_duration` for `landing_approach_backup_time` (all 1.0 s). Found by
  planting each. Open.
- 2027-01-01, `safety/limits.py:33`: the comment says that a move planned any faster than 0.2 m/s on average could ask for
  more than the velocity cap allows. From rest, that starts at about 0.23 m/s. It also copies the cap's 0.5. Open.
- 2027-01-01, `flight_state.py:53`: "The final descent can't" reads as if it can't go on without flow. It means that it
  can't stop a sideways movement. Open.
- 2027-01-01, `tests/test_flight_state.py:303`: `past_the_end` isn't a distance or a time for an approach without a down
  range distance: only its sign counts there. Open.
- 2027-01-01, `tests/safety/test_approved_commands.py:81`: nothing uses `MOVE`. Open.

## Explain-backs

Explain-back questions, asked only in review packets, never in chat.
One bullet each: its number, topic and date, then the question with the code
it needs. What a full answer covers goes in `drafts/explain-back-notes.md`
under the same number. I can answer by number in any work session.

The next one is E105.

- **E101** (#217, 2027-01-01). 20 cm below the top of a climb, the drone still goes up at 0.4 m/s, and this takes over:

  ```python
  HighLevelMove(Vector3(x, y, height), duration=0.0)  # a go_to whose target counts at once
  ```

  The firmware asks for a speed of 2.0 times the distance to the target. Why would the drone brake right away if the
  duration were 0.5 s?

- **E102** (#217, 2027-01-01). A landing asks for its approach again on every tick. This gives the phase it belongs to:

  ```python
  def get_landing_approach(flight_state, snapshot, tuning) -> LandingApproach:
      phase = flight_state.phase
      # _make_landing_approach sets ends_at to now, plus the time the way down takes, plus 1 s
      return phase if isinstance(phase, LandingApproach) else _make_landing_approach(flight_state, snapshot, tuning)
  ```

  The down range gets stuck at 0.5 m while the drone comes down. What would happen if this always returned
  `_make_landing_approach(...)`?

- **E103** (#217, 2027-01-01). Flow is lost, so a landing starts. Its approach still goes on for 0.5 s, and then the
  final descent only holds the drone level:

  ```python
  is_braking = snapshot.time < approach.brakes_until  # 0.5 s after the approach started
  if not is_braking and not has_fresh_flow(snapshot, reading_limits, distance.value):
      return PhaseEndReason.APPROACH_WITHOUT_FLOW  # the final descent starts
  ```

  During those 0.5 s the drone brakes to a sideways speed of 0, by its own estimate of that speed. Why doesn't it brake
  like that all the way down?

- **E104** (a stop request as a value, #221, 2026-12-29). Today the tick loop makes
  two calls:

  ```python
  self._tick_step.request_stop()            # only on the first tick after a stop request
  done = self._tick_step.run(start, dt)
  ```

  After #221 it makes one:

  ```python
  done = self._run_tick(start, dt, self._stop_requested.is_set())
  ```

  What did whoever writes the loop have to get right in the first version that
  can't go wrong in the second?
