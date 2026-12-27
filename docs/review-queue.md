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

- 2026-12-27, `src/crazyflie_behavior/flight_state.py:213`: the final descent's time limit stays as it is (my call).
  It can still be too short when every recent down range reading is falsely low. The comment there now says when.
- 2026-12-27, #30, `src/crazyflie_behavior/safety/rules.py:374`: a move is refused during the whole take-off and the whole landing, not
  only the initial climb (my call). It also covers the tick of the touchdown, where a move would start the motors again.
- 2026-12-27, #30, `src/crazyflie_behavior/safety/rules.py:363`: a move needs a drone that's "possibly flying" (my call). The drone
  status goes on saying flying for 2 s after the motors stop.
- 2026-12-27, #30, `src/crazyflie_behavior/drone/crazyflie/adapter.py:398`: both adapters ignore a move on the floor too, as they do a
  hover (my call).
- 2026-12-27, #30, `src/crazyflie_behavior/flight_state.py:138`: the take-off and landing phase is in the flight state (my idea), so the
  safety rules can read it.
- 2026-12-27, #30, `src/crazyflie_behavior/flight_state.py:95`: the climb after the hand-over is a phase of its own. It ends when its
  move's time is up, not when the drone arrives (my call): the firmware can't tell that either.
- 2026-12-27, #30, `src/crazyflie_behavior/safety/requests.py:140`: the recorded names `taking_off` and `landing` replace the plan's
  `in_initial_climb` (my call).
- 2026-12-27, #30, `src/crazyflie_behavior/drone/crazyflie/take_off_and_landing.py:315`: the getter `landing_approach_ends_at`
  and eight tests are gone (my call). Tests read the phase in the flight state, and another test in the same folder
  catches every bug that each of the eight caught.
- 2026-12-27, #30, `src/crazyflie_behavior/safety/limits.py:38`: `move_max_average_speed` keeps its name (my call). It limits a
  move's average speed, and the speed varies during the move.
- 2026-12-27, #30, `src/crazyflie_behavior/safety/limits.py:59`: the flight box check takes a whole point, so this module may
  import `geometry` (my call).
- 2026-12-27, #210, `src/crazyflie_behavior/drone/crazyflie/adapter.py:93`: `_is_drone_state_unknown` keeps its name, so #210 is
  closed (my call).
- 2026-12-27, `src/crazyflie_behavior/programs/start_up.py:158`: `run_program` has the program judge its run just before
  the log file closes (`judge_run`). So the failsafe program's log ends by saying whether the test passed, and why if it
  didn't (my call).
- 2026-12-27, #216, no code yet: a landing asked for in the middle of a move hovers for 1 s first, then starts its
  landing approach (my call). Accepted: 1 s more, also on a low battery, and a hang in that second leaves the drone
  hovering at height. Built with #216, since it rewrites the landing.
- 2026-12-27, `src/crazyflie_behavior/drone/crazyflie/take_off_and_landing.py:218`: the landing approach's unfed setpoint
  stream waits for #216 (my call). Accepted for the Failsafe flights: it takes two failures on one tick.
- 2026-12-27, `src/crazyflie_behavior/flight_state.py:308`: after a take-over, one falsely high first reading of 4 m can
  keep the motors running on the floor for up to 15.3 s if touchdown is never confirmed, not 8.67 s. Accepted (my call):
  they stop late, not in the air.

## Project reviews

One line for each project review, even one that found nothing: date, what it
reviewed (a commit or range, or "uncommitted" and the files), its level, and
`fresh` if it ran.

- 2026-12-27, `ebbd4b9`: the #30 build (`MoveTo`, the safety rules' names, the verdict types,
  recording format 7, and the take-off and landing phase in the flight state). Level high, `fresh`. The build's 96
  planted bugs were run again: each is caught by the test meant for it.

## Findings

One line each: date, `file:line`, the finding in a few words, its outcome
(fixed in `<hash>`, open, or the user's call).

- 2026-12-27, `src/crazyflie_behavior/safety/rules.py:306`: not a finding after all. `RangeReading` refuses a negative
  distance, so `-inf` never reaches the rule and its comment is true.
- 2026-12-27, #30, `src/crazyflie_behavior/drone/crazyflie/take_off_and_landing.py:186`: a landing asked for in the
  middle of a move aims straight down while the drone still moves sideways. In a simple model (halfway through a 1 m
  move; `drafts/030-review/`, not in the repository), the level final descent then starts at 0.16-0.30 m/s sideways;
  after a 1 s hover first, at 0.02-0.03 m/s. ADR-0073's flights had at most 0.10 m/s there. No program asks for a move
  yet. Settled, not built: #216 adds a hover first (my call).
- 2026-12-27, #30, `src/crazyflie_behavior/programs/failsafe.py:130`: when another rule breaks on the tick of the forged
  voltage, the program only exits with code 1. No log line says that the test failed, or why. Fixed (`ebbd4b9`).
- 2026-12-27, #30, `src/crazyflie_behavior/safety/rules.py:59`: the comment gives one exception to "reported as unusable
  and never as something else". There are two more: a stale status that says crashed or tumbled is reported as that too,
  and with a missing velocity uncertainty a take-off's estimate rules can break too. Fixed (`ebbd4b9`).
- 2026-12-27, #30, `src/crazyflie_behavior/flight_state.py:139`: the phase's docstring is wrong in two cases. After a
  take-off whose send raised, the phase is still none, so nothing sends it again. And a hover or a move that cancels a
  landing ends the phase before its own send. Disconnect lands the drone in both. Fixed (`ebbd4b9`).
- 2026-12-27, #30, `docs/decision-backlog.md:22`: #212 says the Failsafe flights are the first flights of `MoveTo`. No
  program asks for a move, so no planned flight tests one by itself. Fixed (`ebbd4b9`).
- 2026-12-27, #30, `src/crazyflie_behavior/safety/requests.py:133`: "reads something higher than the floor" sounds like
  an object under the drone. The rule breaks when the distance is longer than on the floor. Fixed (`ebbd4b9`).
- 2026-12-27, #30, `tests/drone/crazyflie/test_adapter_commands.py:148`: the test's name says a motor stop, but it sends
  an emergency stop. Fixed (`ebbd4b9`).
- 2026-12-27, #30, `src/crazyflie_behavior/safety/rules.py:391`: `_require_target_in_flight_box` takes the target and
  the tuning, and is in no rule list. `ARCHITECTURE.md` says each rule takes the tick context. Fixed: that line
  names the exception. #216 changes it again.
- 2026-12-27, #30, `src/crazyflie_behavior/safety/safety_layer.py:143`: two loose true-or-false fields, and a streak
  counted by hand though `Streak` exists. Open; it goes with #216, which removes the class.
- 2026-12-27, #30, `src/crazyflie_behavior/drone/crazyflie/adapter.py:398`: `_log_if_ignored_on_the_floor` is the same
  in both adapters (`src/crazyflie_behavior/drone/mock_adapter.py:356`). Open; it goes with #216.
- 2026-12-27, #30, `docs/coding-style.md:194`: the coding style says an enum's text is never the recorded name, but
  ADR-0131 makes it so for `SafetyRule`. The coding style needs that exception. Fixed (`ebbd4b9`).
- 2026-12-27, #30,
  `docs/decisions/0131-a-recording-names-each-broken-safety-rule-beside-its-reason-and-a-new-rule-needs-no-new-format-version.md:3`:
  its status still says it isn't built. Earlier builds took those words out in the same commit. The four ADRs that
  mention it said so too. Fixed (`ebbd4b9`).
- 2026-12-27, #30, `src/crazyflie_behavior/programs/failsafe.py:20`: "a crash on the same tick" reads as the program
  crashing. It's the drone that reports a crash, on the tick of the forged voltage. Fixed (`ebbd4b9`).
- 2026-12-27, #30, `src/crazyflie_behavior/safety/requests.py:168`: an approved request isn't always sent, since a later
  one in the same tick can replace it. `src/crazyflie_behavior/recording/encoding.py:155` claims the same. Fixed (`ebbd4b9`).
- 2026-12-27, #30, `src/crazyflie_behavior/safety/rules.py:48`: "How many times a move's average speed its top speed may
  be" takes several readings. Fixed (`ebbd4b9`).
- 2026-12-27, #30, `src/crazyflie_behavior/safety/safety_layer.py:146`: "the warning about one that isn't" doesn't say
  what isn't finite. Fixed (`ebbd4b9`).
- 2026-12-27, #30, `tests/safety/test_safety_layer.py:112`: the log isn't "the only place it shows". The recording keeps
  the duration the behavior asked for. Fixed (`ebbd4b9`).
- 2026-12-27, #30, `tests/loop/test_tick_step.py:719`: the comment says a move would start the motors again, but both
  adapters would ignore it too. Fixed (`ebbd4b9`).
- 2026-12-27, #30, `src/crazyflie_behavior/programs/failsafe.py:75`: older than this build. The help text says "hover"
  for both field tests, but Failsafe low forges the voltage during the initial climb. Fixed (`ebbd4b9`).
- 2026-12-27, #30, `src/crazyflie_behavior/drone/mock_adapter.py:39`: older than this build. The mock doesn't stream
  every value "like a real drone": the drone's battery reading comes once a second, as the same docstring says further
  up. Fixed (`ebbd4b9`).
- 2026-12-27, #30, `src/crazyflie_behavior/safety/rules.py:141`: older than this build. The docstring leaves out that a
  distance that isn't finite breaks the rule too. Fixed (`ebbd4b9`).
- 2026-12-27, #30, `src/crazyflie_behavior/drone/crazyflie/adapter.py:104`: older than this build. "With no setpoint
  stream" reads as if it can't send one. It means that none has started. Fixed (`ebbd4b9`).
- 2026-12-27, #30, `docs/glossary.md:120`: older than this build. *Decision*, *Refusal*, *Attempt*, *Attempt limit*,
  *Tick logger* read as built, but they come with #218. Fixed: each row says what
  isn't built yet. *Drone interface* still says behavior code uses it, which it doesn't; #216's plan has its new text.
- 2026-12-27, `src/crazyflie_behavior/drone/crazyflie/take_off_and_landing.py:218`: older than this build. The landing
  approach can leave a setpoint stream unfed. It takes two failures on one tick: a falsely low down range reading early
  in the approach, and a descent's setpoint that raises after it went out. On the fake drone, the motors were then cut
  at 0.37 m in a landing from 1 m. Nothing was found that raises that late. Open until #216, whose `land` sends the
  descent again.
- 2026-12-27, from #93, `docs/glossary.md:157`: *Tick context* and *Decision tuning* held the same list of tuning
  groups. Fixed: only *Decision tuning* lists them.
- 2026-12-27, from #93, `tests/drone/crazyflie/test_adapter_landing.py:541`: the test compared meters with seconds.
  Fixed.
- 2026-12-27, #30, `tests/programs/test_failsafe.py:284`: older than this build. A planted bug showed that no test
  notices if the failsafe program counts a real low battery in flight, before the forged one, as a pass. No test added
  (my call).

## Explain-backs

Explain-back questions, asked only in review packets, never in chat.
One bullet each: its number, topic and date, then the question with the code
it needs. What a full answer covers goes in `drafts/explain-back-notes.md`
under the same number. I can answer by number in any work session.

- **E80. A move on the touchdown tick (2026-12-27).** A landing ends: `update_take_off_and_landing` sends the motor
  stop. Then, in the same tick, the behavior asks for a move. `_require_no_landing` refuses it. Why doesn't
  `_require_flying` refuse it too?

  ```python
  _MOVE_TO_RULES = (
      _require_position_estimate,
      _require_flying,       # possibly flying, by the tick context's flight state
      _require_no_take_off,
      _require_no_landing,   # no landing phase, by the same flight state
  )
  ```

- **E81. Every broken rule (2026-12-27).** A behavior asks for a move to a point outside the flight box while the drone is
  still taking off. The refusal used to give only the first broken rule. Now it gives both, `taking_off` and
  `outside_flight_box`:

  ```python
  for rule in rules:
      broken_rule = rule(tick)          # None if the rule isn't broken
      if broken_rule is not None:
          broken_rules.setdefault(broken_rule.rule, broken_rule)   # goes on to the next rule
  ```

  What could the behavior do wrong if it heard only `taking_off`?

- **E82. Hovering before a landing (2026-12-27).** A landing asked for in the middle of a move will hover for 1 s first, and
  the landing code does that by itself. A behavior could instead ask for a hover, wait 1 s, then ask to land. For which
  landing would that not work, and why?

The next one is E83.
