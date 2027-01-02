# Review checklist

Every code review asks all 12, on top of looking for ordinary bugs: in
Claude's `/project-review` (step 6) and in my own reviews.

1. Is every assumption about cflib, the firmware or Windows checked in its
   source, including what it does on an error or timeout?
2. Would this still work on the real drone, where readings arrive late and
   commands take time to show?
3. For each failure: how is it noticed, how is it logged, and does it stop,
   retry or carry on?
4. Does any backup mistakenly rely on the same thing that just failed?
5. What happens when a reading is missing, old or not a number?
6. Could something left over from an earlier flight or connection fool this
   check?
7. What if it's interrupted halfway, or twice, from PyCharm, a terminal or the
   phone?
8. What does this do when the drone is on the floor, taking off, flying and
   landing?
9. Does it work on the first tick, with no earlier data, on the last, while
   shutting down, and exactly at a threshold?
10. Does each message and exit code say only what was actually seen?
11. If a value's meaning changed, does everything that relied on it still
    hold?
12. Does it follow [coding-style.md](docs/coding-style.md) and
    [ARCHITECTURE.md](ARCHITECTURE.md)?

**12 is the cap.** A new question replaces an old one or merges into it. It
belongs here only if answering it needs tracing what happens; what you can
check by looking at the code is a rule in `docs/coding-style.md`.

## Architecture and boundary audit

Run after every refactor phase, on `git diff <phase start>..HEAD`, with
ARCHITECTURE.md open.

- **Imports.** Do the fitness functions pass (`pytest tests/architecture`)?
  Does the diff add an import that points the wrong way in ARCHITECTURE.md's
  table: cflib or a clock in a behavior, the safety layer or the tick loop;
  `safety/`, `behaviors/` or `loop/` from `drone/`; `tools/` from `src/`?
  Does a rule the phase adds have a fitness function?
- **Boundaries.** Did a signature at a boundary change (`DroneInterface`,
  `Snapshot`, the request types, `Verdict`, `Behavior.decide`, `TickStep.run`,
  `Clock`)? Was that the phase's stated job? Does a cflib object, a raw
  `dict` or an untyped value now cross one?
- **The tick.** Is its order unchanged, with the safety pre-check before
  behaviors? Can any call the diff adds to a tick, a command or a cflib
  callback wait?
- **Safety gates.** Does every command still pass through the safety layer?
  Does every way a flight ends still land or stop, and is the link of a drone
  that is possibly flying still closed without cflib's `close_link()`?
- **Move-only commits.** Are the test bodies unchanged, and the cflib calls
  in the same order?
- **Scope.** Does `git diff --stat` show ARCHITECTURE.md, or a file outside
  the phase's list? Was each asked for?

## My reviews

Each review covers only what's new since the one before.

**Each review is a pull request**, read in PyCharm. A second review on one
day adds `-2` to its `<date>`, a third `-3`, in the branch names and the
packet's file name:

- The last filled row of the log below gives the last reviewed commit.
  `review-base/<date>` on GitHub is a branch at that commit.
- Before a review, Claude commits and pushes `main`, then pushes two
  branches, `review-base/<date>` at the last reviewed commit and
  `review/<date>` at `main`'s last commit, runs `/project-review`, then
  `/review-packet`, on `review-base/<date>..review/<date>`, and opens a pull
  request from `review/<date>` into `review-base/<date>`. Its description
  gives the range and the review packet's path in `drafts/`. Claude posts each finding as a comment at its line,
  starting with "Claude:", without asking.
- Between reviews, every decision and every review finding goes into
  `docs/review-queue.md` as it happens. The review's comments post the
  whole queue (decisions in the summary), then empty it.
- Nothing is pushed to the review branch once it's open. Work,
  flights and review fixes stay on `main`, and the fixes are in the next
  review.
- A GitHub ruleset, "Open review branches take no pushes", refuses every
  push that updates a `review/*` branch, before or after its pull request
  opens. It's a repository setting, not a file here. Creating and deleting
  the branch still work.
- My comments on the pull request are the review's record; Claude's start
  with "Claude:". When I'm done, it's closed without merging, since
  its commits are already on `main`. The log below gets a row, and both
  branches stay, so the diff stays viewable.

| Dates | Reviewed up to | Pull request | What |
|---|---|---|---|
| 2026-10-22 to 2026-10-27 | `b3bc274` | none | All the source then (geometry, snapshot, clock, the drone interface, telemetry buffer, mock adapter, conversions, touchdown, the Crazyflie adapter) and the tests, as a spec. Led to ADR-0018 to ADR-0021 and 20 new adapter tests |
| 2026-10-28 to 2026-11-02 | `366714a` | none | ADRs 0022 to 0033, the safety layer, the tick loop, behaviors, programs and the drone changes. Led to ADR-0033 and the non-finite-value rule in ADR-0030 |
| 2026-11-04 | `0846826` | none | Everything after `366714a`: `cd6e156` plus the five commits after it on this branch. The drone interface and snapshot, the safety layer, the Crazyflie adapter (ADR-0037, ADR-0038, ADR-0039, ADR-0045), the mock adapter and start-up, the failsafe and rescue landing programs and behaviors, the emergency stop tool, wording changes, and the tests as a spec. Led to ADR-0046, three coding-style rules, the glossary's *Stale value* and backlog #45(c) |
| 2026-11-17 | `93c8f5f`, C1 only | [#24](https://github.com/joecgo/crazyflie-behavior/pull/24), closed unmerged | C1 alone: console output on a background thread, 2 s at exit. Led to `d404629` (`_CONSOLE_LEVEL` dropped, two coding-style rules) and M-182 to M-184 |
| 2026-11-17 | `f973e8a`, ADR-0077 only | [#25](https://github.com/joecgo/crazyflie-behavior/pull/25), closed unmerged | ADR-0077 alone: the initial climb ends at a fixed 0.15 m. Led to the placeholder comment dropped from `bad_flow_zone.py` (ADR-0077 unchanged) and a glossary row for *Flow* |
| 2026-11-18 | `28cc232`, ADR-0076 and ADR-0080 only | [#26](https://github.com/joecgo/crazyflie-behavior/pull/26), closed unmerged | ADR-0076 alone (program tests on the sim clock), with ADR-0080 (their 120 s sim-time limit). No comments from Joe. The project review of ADR-0080's build left seven findings, not fixed: backlog #129. M-191 (a packet's bare "the same") |
| 2026-11-21 | `fab1d5d`, ADR-0081 only | [#27](https://github.com/joecgo/crazyflie-behavior/pull/27), closed unmerged | ADR-0081 alone (one age limit, `STALE_AFTER`). Led to `2bf62ae`: the low-light warning's (time, quality) pair became `Stamped[int]`, and `STALE_AFTER`'s placeholder comment went |
| 2026-11-21 | `edbc4a9`, ADR-0082 only | [#28](https://github.com/joecgo/crazyflie-behavior/pull/28), closed unmerged | ADR-0082 alone (the sim-time limit for every tick-loop test). No comments from Joe, and no project review ran on it |
| 2026-11-22 | `1b673f9` to `e8f7e10`, ADR-0083 and ADR-0084, then ADR-0085 and ADR-0086 | [#29](https://github.com/joecgo/crazyflie-behavior/pull/29), closed unmerged | ADR-0083 and ADR-0084 (flight ends land in the tick loop, a lost link is an error), updated during the review to include ADR-0085 and ADR-0086. Led to `4a97e68` (review fixes: `FlightEndReason`, plain names) and ADR-0086, which moved the lost-link check to `take_snapshot()`. M-207 and M-209 |
| 2026-11-23 | `e8f7e10` to `fdcd31c`, ADR-0087 and ADR-0088 | [#30](https://github.com/joecgo/crazyflie-behavior/pull/30), closed unmerged | The recorder and the boundary tests. Led to the review fixes on `main` (`_TickStepRecord`, the `CallNoting*` test doubles, the interrupt message at start-up, the "Recording finished" line), ADR-0089 (the golden file, Q-57) and backlog #149 to #151. M-222 to M-224 |
| 2026-12-03 | `fdcd31c` to `acb0903` | [#31](https://github.com/joecgo/crazyflie-behavior/pull/31), closed unmerged | The Crazyflie adapter's split into parts (ADR-0093), ADR-0094 and ADR-0095. Led to the fixes in `162dfd3` to `e312660`, ADR-0099 to ADR-0101, new coding-style rules, the glossary's Fact, backlog #177 to #179 and mistakes M-311 to M-327 |
| 2026-12-03 | `acb0903` to `1c2feab` | [#32](https://github.com/joecgo/crazyflie-behavior/pull/32), closed unmerged | The fixes from #31. Led to `b777fb7` (the drone status named by what it holds), M-329 and Q-58 |
| 2026-12-04 | `1c2feab` to `3b81729` | [#33](https://github.com/joecgo/crazyflie-behavior/pull/33), closed unmerged | ADR-0102, ADR-0103, the fix for #32's comment and the no-global-data rule. Led to a plainer `connect()` docstring in the drone interface, and M-332 |
| 2026-12-04 | `a50c401` to `bee4865` | [#34](https://github.com/joecgo/crazyflie-behavior/pull/34), closed unmerged | ADR-0101 alone: the take-off rule checks the velocity estimate. No comments from Joe; closed after its explain-back |
| 2026-12-05 | `bee4865` to `1523ba4` | [#35](https://github.com/joecgo/crazyflie-behavior/pull/35), closed unmerged | ADR-0104 (take-off and landing decides from the tick's snapshot) and its project review's seven fixes, with tour chapter 1's lost-link script. `ad69e54` is quoted in its summary. Led to ADR-0105 (the first-snapshot decorator, disconnect's measured `dt`), Q-59 and a coding-style pattern |
| 2026-12-06 | `1523ba4` to `bc3faf0` | [#36](https://github.com/joecgo/crazyflie-behavior/pull/36), closed unmerged | ADR-0105 and its project review's ten fixes. No comments from Joe |
| 2026-12-07 | `bc3faf0` to `4e8b747` | [#37](https://github.com/joecgo/crazyflie-behavior/pull/37), closed unmerged | The shared cflib fake (ADR-0106, ADR-0107) and the test rules (ADR-0108, ADR-0109). Led to `adapter_helpers.py` renamed `adapter_test_helpers.py` |
| 2026-12-07 | `4e8b747` to `c424f7f` | [#38](https://github.com/joecgo/crazyflie-behavior/pull/38), closed unmerged | ADR-0110: non-finite values count as missing, and the missing-value table. No comments from Joe; closed 2026-12-08 after its explain-backs |
| 2026-12-07 | `c424f7f` to `30158b8` | [#39](https://github.com/joecgo/crazyflie-behavior/pull/39), closed unmerged | ADR-0111 (the `Streak` helper) and ADR-0112 (fault drones). Joe approved it as is (2026-12-08) |
| 2026-12-08 | `30158b8` to `b1dd5e5` | [#40](https://github.com/joecgo/crazyflie-behavior/pull/40), closed unmerged | ADR-0113 (the limit helper) and the fixes to #39's findings. Joe approved it as is (2026-12-08) |
| 2026-12-09 | `b1dd5e5` to `dab4b21` | [#41](https://github.com/joecgo/crazyflie-behavior/pull/41), closed unmerged | ADR-0114 (the link close's time limit) and its project review's fixes. Joe approved it as is (2026-12-09) |
| 2026-12-11 | `dab4b21` to `86745ef` | [#42](https://github.com/joecgo/crazyflie-behavior/pull/42), closed unmerged | ADR-0115, phase 1: tuning values logged and recorded. No comments from Joe on the pull request. Led to backlog #150 being decided: a reader refuses any format version but its own (ADR-0034, amended) |
| 2026-12-13 | `86745ef` to `e9e8733` | [#46](https://github.com/joecgo/crazyflie-behavior/pull/46), closed unmerged | ADR-0115's phase 2 and ADR-0116 (tuning groups passed in, `--set` within override ranges), the recording reader's format version refusal and tour chapter 2. Led to the tuning functions renamed, `RunTuning` renamed `FlightTuning`, the Names rule after the UE coding standard with its verb list, 44 functions renamed (#199) and 30 local names renamed after what they hold; M-427 and M-428 |
| 2026-12-13 | `e9e8733` to `9e69bec` | [#47](https://github.com/joecgo/crazyflie-behavior/pull/47), closed unmerged | ADR-0117 (take-off and landing holds its phase as one frozen object per phase) and its project review's six fixes. No comments from Joe; approved |
| 2026-12-13 | `9e69bec` to `70aa283` | [#48](https://github.com/joecgo/crazyflie-behavior/pull/48), closed unmerged | The function names after the UE coding standard. No comments from Joe on the pull request. The fixes and `format_yes_or_no` came after this range |
| 2026-12-13 | `70aa283` to `a691090` | [#49](https://github.com/joecgo/crazyflie-behavior/pull/49), closed unmerged | The fixes for #48's open findings and the `format_` verb. Closed by Joe's call (2026-12-14) as docstrings and renames only; no comments from Joe. The project review's findings stay open in the pull request's comments |
| 2026-12-14 | `a691090` to `0657caf` | [#54](https://github.com/joecgo/crazyflie-behavior/pull/54) and [#55](https://github.com/joecgo/crazyflie-behavior/pull/55), closed unmerged | The fixes for pull request #49's 31 findings and for the 25 its fix pass's project review found: docstrings, names and glossary words, and the mock's level-out keeping the vertical speed, with a floor that stops a descent. Pull request #55 adds the mock's 1 cm floor height and the fresh read's docstrings, with one packet for both. Joe approved both (2026-12-14). No comments from Joe. The old words left in `ARCHITECTURE.md` are backlog row 201 |
| 2026-12-18 to 2026-12-21 | `b945f00` to `8ae4587` | [#74](https://github.com/joecgo/crazyflie-behavior/pull/74), merged (`d887029`) | ADR-0122 (behavior states with a status) and ADR-0123's move-to speed envelope, its math then replaced by ADR-0126 (the firmware's velocity cap). Also the rename to `move_max_average_speed`, ADR-0127 (a class keeps its changing state in one frozen object) with Q-63, and the test that a failed rescue landing exits 1. Joe approved and merged it (2026-12-21) before the project review of `f9a89a2..8ae4587` ran |
| 2026-12-21 | `ae24dc4` to `ba60c44` | [#82](https://github.com/joecgo/crazyflie-behavior/pull/82), closed, its commits merged (`68482ac`); [#83](https://github.com/joecgo/crazyflie-behavior/pull/83), merged (`6f659a4`) | Three decisions, none built: ADR-0124 (#82), ADR-0125 and ADR-0128 (#83). Led to a plainer Q-62. No project review ran on either |
| 2026-12-22 to 2026-12-23 | `8c62b40` to `8cf2307` | [#84](https://github.com/joecgo/crazyflie-behavior/pull/84), closed unmerged | The build of ADR-0124 and ADR-0130: the safety rules as rule lists in `safety/rules.py`, which only decides, and one shared check for a missing, stale or non-finite value. Led to the coding style's "Reason, rule, or message" (`Verdict.reason` is now `Verdict.message`, `a6750c8`), `is_usable` renamed `is_value_usable`, a docstring on every rule that says what it returns (`8ad543a` to `cd3a323`), a shorter *Rule list* in the glossary, and backlog #219 |
| 2026-12-23 to 2026-12-24 | `8cf2307` to `5db5e9c` | [#86](https://github.com/joecgo/crazyflie-behavior/pull/86), closed unmerged | The fixes from #84, messages named as messages, and three decisions, none built: ADR-0131, ADR-0132 and ADR-0133. Led to `pre_check_has_failed` renamed `has_pre_check_failed`, a shorter docstring for the log file check, a TODO there for M-454 (a hover cut short), and a clearer docstring on the recorded flight end reasons (`5d98828` to `3452c83`) |
| 2026-12-24 | `65e4a5e` to `03f5e28` | [#85](https://github.com/joecgo/crazyflie-behavior/pull/85), merged (`21ce201`) | The hover test and failsafe test, one frozen object per state (ADR-0122, ADR-0127, backlog #209). Approved by Joe; no comments |
| 2026-12-24 to 2026-12-26 | `4789a12` to `6243c80` | [#90](https://github.com/joecgo/crazyflie-behavior/pull/90), closed unmerged | The flight state, and the climb and descent as pure functions (backlog #215, ADR-0125's steps 1 and 2). Led to the final descent's time limit from the last 1 to 2 s of down range, `DecisionTuning`, `is_possibly_flying` and a tick context that holds only facts (`fbaeafb`), a new flight that no longer remembers the last motor stop (`82566d7`), three coding-style rules, the mistakes logs deleted, and the plan for #216's phase transitions. Its explain-backs are answered |
| 2026-12-26 | `6243c80` to `c9d0054` | [#91](https://github.com/joecgo/crazyflie-behavior/pull/91), closed unmerged | The changes from #90's review. Approved by Joe. Led to a rescue landing that no longer trusts its first second of down range, `down_window_started_at` and the glossary's *Down window* (`a1e4e39`), `DecisionTuning.reading_limits` and two clearer rule docstrings (`066e8e6`). Four findings carried over to #92 |
| 2026-12-26 to 2026-12-27 | `c9d0054` to `a1e4e39` | [#92](https://github.com/joecgo/crazyflie-behavior/pull/92), closed unmerged | A rescue landing's first second of down range, and two renames. Led to a first reading above `height_if_unknown` counting at once after a take-over (`d63ede3`), `current_highest_down_distance` with recording format 6 (`15671fd`), two glossary rows (`19a76af`) and the review tiers removed (`a2dbeb8`) |
| 2026-12-27 | `a1e4e39` to `e295fac` | [#93](https://github.com/joecgo/crazyflie-behavior/pull/93), closed unmerged | The fixes from #92's review, the log file check's cleanup (a hover cut short waits) and #30's plan. Approved by Joe; no comments. No project review covered the cleanup (`8524d3e`) or #30's plan (`4791b5a`). Led to corrected docstrings (`3cbfca9`). The final descent's time limit stays as it is, though it can still be too short (Joe's call). Three findings stay open in the pull request's comments |
| 2026-12-27 to 2026-12-28 | `e295fac` to `86bcd87` | [#94](https://github.com/joecgo/crazyflie-behavior/pull/94), closed unmerged | The `MoveTo` build (backlog #30): moves to a point, the safety rules' names, the verdict types and recording format 7. One comment from Joe, on the list of exceptions above the safety rules: the list is gone, and each rule's docstring says its own. Led to `report_run_result` (`392a18f`), the glossary's *Drone interface* (`1895488`), clearer docstrings on a move's duration, and two additions to #216's plan: `FlightPhase` with a `Cruise` phase, and the code that's the same in both adapters |
| 2026-12-28 | `86bcd87` to `f1ba797` | [#95](https://github.com/joecgo/crazyflie-behavior/pull/95), closed unmerged | Small wording changes in the code (`report_run_result`, each safety rule's docstring says its own exceptions) and #216's build plan, not built. Approved by Joe; no comments. No project review ran: it's a rename, docstrings and docs. Its explain-back is answered |
| 2026-12-29 | `f1ba797` to `48424c0` | [#96](https://github.com/joecgo/crazyflie-behavior/pull/96), closed unmerged | #218's build: behaviors as pure decide functions, the decision loop, the tick logger and recording format 8, with two decisions for #216's plan. Two comments from Joe, both on hard wording. Led to `Clamped`'s field renamed `move`, with recording format 9 and a coding-style rule on `match` (`77cb6e5`), clearer docstrings (`30a48b2`), and three additions to #216's plan (`e84f183`). The hover test's landing stays without a deadline (Joe's call) |
| 2026-12-29 | `48424c0` to `8acedc4` | [#97](https://github.com/joecgo/crazyflie-behavior/pull/97), closed unmerged | What came out of #96's review: `Clamped`'s field renamed `move`, recording format 9, the coding-style rule on `match`, clearer docstrings and three additions to #216's plan. No comments from Joe on the pull request, and no project review (a rename and docstrings). Led to the rule on `match` covering older code too: 38 cases changed (`7f79162`) |
| 2026-12-29 | `8acedc4` to `b96d1fb` | [#98](https://github.com/joecgo/crazyflie-behavior/pull/98), closed unmerged | Every `match` checks the type and reads the fields from the object, in the older code too (`7f79162`). Approved by Joe; no comments. No project review ran: only how fields are read changed |
| 2026-12-30 to 2026-12-31 | `b96d1fb` to `e4abb18` | [#99](https://github.com/joecgo/crazyflie-behavior/pull/99), closed unmerged | #216's build (`e8f2482`): every step of a climb and a landing is asked for and judged, and the tick step holds the flight state. Recording format 10. Led to the fixes for 10 of its 12 findings (`4e7b1f4`, recording format 11); findings 9 and 10 stay as they are (Joe's call) |
| 2026-12-31 to 2027-01-01 | `e4abb18` to `3c1e397` | [#101](https://github.com/joecgo/crazyflie-behavior/pull/101), closed unmerged | The fixes from #99's review (`4e7b1f4`), behaviors that build their commands (`c179deb`, recording format 12), a climb that says how it's going (`641b55d`), the flight end that lands a hover test out of time (`dd993b0`), 2026-12-31's renames, and the project review's fixes. No comments from Joe on the pull request. Led to simpler safety rules and plain commands (`457fc48`, `630431e`, `3761e7f`), `add_movement` taking a take-off too (`5d2f23c`), and tests that use only public names, with a coding-style rule (`c5541fb`). 13 of its explain-backs are answered, and E95 is skipped |
| 2027-01-01 | `3c1e397` to `a09c7db` | [#102](https://github.com/joecgo/crazyflie-behavior/pull/102), closed unmerged | What came out of #101's review: simpler safety rules and plain commands, `add_movement` taking a take-off too, tests that use only public names, and clearer docstrings. Approved by Joe ("it looks good to me"); no comments on the pull request. It had no review packet and no explain-backs. Its project review (high, with a fresh read) found no bug and 12 small findings. Led to the fixes of eight, all wording (`a7c3049`, `09328c6`, `cd282e4`, and the pull request's description); four stay as they are |
| 2027-01-01 to 2027-01-02 | `a09c7db` to `e472ff7` | [#103](https://github.com/joecgo/crazyflie-behavior/pull/103), closed unmerged | #217's build (`e472ff7`): a climb without the pause, and a landing that drifts less. Recording format 13. Three comments from Joe, on a name, a formula and a hard sentence. Led to pull request #105: `get_or_make_` names, the safety rules' `_not_over` names, the fixes of its four other open findings, and backlog #223 and #224. Its five explain-backs, E101 to E105, are closed, with one try each |
| 2027-01-02 | `e472ff7` to `dc795c4` | [#105](https://github.com/joecgo/crazyflie-behavior/pull/105), merged | What came out of #103's review: `get_or_make_` names, the safety rules' `_not_over` names, a simpler comment on `move_max_average_speed`, clearer docstrings, a test that a climb and a landing approach read their own tuning values, and backlog #223. Approved by Joe; no comments on the pull request. Merged, since its commits weren't on `main` yet. Its project review (low) found nothing. No review packet |
| Next | | none yet | Everything after `dc795c4`. Joe finished the line-by-line read of the code during the pull request reviews (2026-12-07). The `review-base/*` branches stay so the diffs stay viewable |
