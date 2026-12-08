# Next up

The project's state on one page, read first by a fresh work session.
`/wrap-up` rewrites it at the end of each work session.

**Keep it current.** When an item here finishes (a decision made, a pull
request merged, a step built), update this page in the same step: remove or
move the item, renumber "Next three", and update "Last commit" and
"Uncommitted".

- **Date:** 2026-12-08 (Pacific)
- **Last commit:** the records that scope the rest of Airworthy (2026-12-08),
  after ADR-0113's build (`b1dd5e5`). Pushed. Nothing uncommitted.
- **The tour:** chapter 2 (the safety layer) is unscheduled (Joe, 2026-12-08;
  #170). Chapter 3 (the tick) is in the next milestone.

## Done last

- **ADR-0113 built** (the limit helper, 2026-12-08, `1a5ed10`): `limit_cases` and
  `limit_cases_in_seconds` (Joe's names) in `tests/limit_test_helpers.py`, tested in
  `tests/test_limit_cases.py`; the coding-style line. The sweep (`drafts/191-plants/`: `before.json`,
  `after.json`) planted 33 bugs at safety code's time limits; five tests moved onto the helper (the
  rescue landing, two status age limits, the landing approach's and final descent's ends). Two spots
  noted in #190 with no test. M-398 (a dialog about code with no code, after M-370) added working
  rule 12 to `CLAUDE.md`. M-399 (a commit trailer copied from another session's commit).
- **ADR-0113** (decided, 2026-12-08, `260c6a8`): no fitness function; amends ADR-0109. M-396, M-397.
- **Pull request #37's review** (2026-12-08, `41a7698`, `31a660f`): closed unmerged;
  `adapter_helpers.py` renamed `adapter_test_helpers.py`; tour chapter 2 left Airworthy.
- **ADR-0112** (C9's base class, with #44, 2026-12-07, `08adfdd`): drones that inject a fault go in
  `programs/faults/` on a `FaultDrone` base class, made now rather than with the second fault; only a
  listed set of programs (the failsafe program) imports from `faults/`; the name, after its purpose, is
  Joe's. Built: `programs/faults/` (`fault_drone.py`, `forged_low_battery.py`), the fitness functions,
  `ARCHITECTURE.md` (Joe's OK). Plants: `drafts/191-plants/`, each test caught its plant; a second new
  test was dropped (ADR-0108). #44 keeps only how the Flow cut program reaches its parameter. M-387, M-388.
- **The `Streak` helper** (#182, 2026-12-07, `0c574dc`): `Streak` in
  `log_helpers.py` (Joe's call, ADR-0111, amends ADR-0100); the adapter's four
  once-per-streak flags use it (`adapter.py` two, `commands.py`,
  `take_off_and_landing.py`). No test of its own (Joe cut it): the call sites'
  tests caught both plants. `ARCHITECTURE.md`'s row reworded with Joe's OK.
  Its project review (high, `fresh` skipped at Joe's call): a take-off now ends
  the ignored-estimate-reset streak, with a test; two records fixed; one older
  naming finding open. M-381 to M-386.
- **The project review of the missing-value table** (high, 2026-12-07, `6d5a4e2`,
  `13ca247`): six findings, all fixed. The touchdown detector read a NaN down
  range as low, and +∞ made the final descent's time limit infinite:
  `fresh_down_distance()` now drops it (folded into ADR-0110 at Joe's choice;
  amends ADR-0019). ADR-0110's failure lines and `ARCHITECTURE.md` corrected;
  the completeness test requires a not-finite row; glossary *Missing-value
  table*; the test's locals renamed. A low review of the fix lines: one nit,
  open in the review queue. M-376 to M-380.
- **The missing-value table** (#182's first item, 2026-12-07, `6d5a4e2`):
  `tests/safety/test_missing_value_table.py`, through the safety layer, with a
  completeness test. It found a NaN down range distance and an infinite
  velocity uncertainty counted as safe; both now count as missing (ADR-0110,
  M-374). The floor test gained two refused cases (a NaN distance, a missing
  down range). Plants: `drafts/182-plants/` (`plants.py`, `results.json`):
  no survivors. Glossary: *Safety pre-check* and *Take-off rule* reworded.
- **ADR-0108 and ADR-0109** (2026-12-07): new tests come from a list Joe
  approves, with one plant each, checked in their test folder; boundary
  checks are for safety code only, and no bug-planting tool is built. M-373.
- **#158 done** (2026-12-07, `88d366a`): `adapter.py`'s test-only forwards
  and re-exports are gone; the tests reach `_take_off_and_landing`,
  `_log_blocks` and `_link`, take cflib's bits and each constant from its own
  module. Project review at low without `fresh` (Joe's call, to save usage):
  two nits. Plants: `adapter.py`'s 64 on the seven changed files (Joe's
  scope), `drafts/158-plants/after-step3.json`: no file lost a plant but #36
  and #37 (take-off catches them, as step 2 found); #56's hang and #207, #208
  unchanged (#190). ADR-0106 and ADR-0107 built.
- **#158, first part** (2026-12-06, `d65a284`): `tests/fake_cflib.py` from
  connect's fake under a plain parent mock, its `fake_cflib` fixture in
  `tests/conftest.py`; the connect tests on it (only
  `ValueArrivesAtTheDeadlineClock` changed); both transcripts on it, stored
  files unchanged; ADR-0106's two fitness functions. The plants:
  `drafts/158-plants/` (`plants.py`, `before.json`).

## In progress

- The review of pull request #38 (ADR-0110, `4e8b747..c424f7f`): pending Joe's
  feedback. One finding is open for Joe: "fresh" now also means finite.
- The review of pull request #39 (ADR-0111, ADR-0112, `c424f7f..30158b8`): pending Joe's
  feedback. Its findings were fixed as recommended (2026-12-07, M-389 to M-395); three stay open with
  no fix recommended (pull request #40's summary): the forged low battery's saved take-off height,
  `FaultDrone`'s copied yaw-rate default, and `is_ignored_while_crossing_the_bad_flow_zone`'s name.

- The review of pull request #40 (ADR-0113 and the fixes to pull request #39's findings, `30158b8..b1dd5e5`):
  pending Joe's feedback. No project review covers ADR-0113 or the helper file's rename.

## Next three

1. C9, the rest of the small mechanisms Joe kept:
   - the time limit on closing the link (#163)
   - with it: can the adapter swallow a `BoundedSimClock` failure (#132), and
     reword `ARCHITECTURE.md`'s sentence on what crosses threads rather than
     move code (#176; Joe approves the wording first)

2. The partway regression flights (#185), overdue: fly them before #147's
   phase 2 and #160 change flight code, so a regression has fewer suspects.
   Their debrief checks the recordings and drops the snapshot line (#155).

3. C7, both phases (#147, needs a decision and an ADR):
   - phase 1: log the tuning values, commit and versions at start-up
   - phase 2: group the values and pass them in (touches flight-critical code)
   - phase 3, per-run overrides, only when something needs it

## The next milestone

- Last: C8, behavior building blocks and the tick's outcome (#112), with the
  first behaviors. Nothing about the plan changes, so no ADR for the move
  (Joe, 2026-12-04).
- #146, the adapter's events in recordings, before its first field session.

## The rest of Airworthy

After "Next three", in this order:

- One state object per take-off and landing phase (#160), before #159.
- The mock runs the real take-off and landing code (#159, needs an ADR). It
  also answers #64 and #122.
- Section 4's unenforced import rules (#183).
- The final regression flights (#185), with the rescue landing flown on
  hardware (part of #105). Passing them reaches Airworthy.

Also in Airworthy, order not set:

- Yes-or-no renames, in one pass (#100).
- The clarity items from ADR-0077's fresh read: check which still hold, then
  Joe picks (#124).
- The reason ADR-0102 gives, and its comment in `connect()` (#187).

Also open: Joe's reviews of pull request #38, pull request #39 and pull
request #40.

## Explain-backs waiting

- **E45** (ADR-0108's duplicate check, 2026-12-07): you add a test for the
  safety layer to `tests/safety/test_safety_layer.py` and plant the bug the
  approved list names for it. Which tests do you run with the plant in, and
  what result means the new test gets dropped or folded into another?

- **E46** (ADR-0110's floor check, 2026-12-07): the take-off rule's floor
  check was `if down.value.distance > TOUCHDOWN_DOWN_RANGE:` (refuse: not
  on the floor) and is now `if not down.value.distance <= TOUCHDOWN_DOWN_RANGE:`.
  What does each do with a NaN distance, and why?

- **E47** (ADR-0111's `Streak`, 2026-12-07): in the adapter,

  ```python
  # hover():
  if not may_be_flying:
      if self._ignored_hover_streak.starts():  # true only the first time in a streak
          logger.info("Hover ignored: the drone isn't flying. Logged once per streak.")
      return
  self._ignored_hover_streak.end()  # this hover goes through
  # take_off(), once the take-off is sent:
  self._ignored_hover_streak.end()
  ```

  Three hovers on the floor, a take-off and a landing with no hover between,
  then two hovers on the floor: how many "Hover ignored" lines? And how many
  if `take_off()` didn't call `end()`?

- **E48** (ADR-0112's `FaultDrone`, 2026-12-07): the fitness function "only the safety layer sends
  commands" flags a file outside `safety/` and `drone/` that calls a command such as
  `self._drone.arm()` or `drone.land()`. Someone writes this inside a game program:

  ```python
  class SneakyDrone(FaultDrone):  # FaultDrone passes every call on to self._drone
      def take_snapshot(self, dt: float) -> Snapshot:
          snapshot = self._drone.take_snapshot(dt)
          return replace(snapshot, battery_voltage=None)  # forges a missing battery
  ```

  Does that fitness function flag it, and why? Which rule in ADR-0112 catches it instead?

- **E49** (ADR-0113's time step, 2026-12-08): the rescue landing gives up with
  `if now - self._landing_requested_at > LANDING_TIME_LIMIT:` (30 s). Its test ticks at 30.0 s
  (not given up) and 30.05 s (given up). Someone changes the line to
  `> LANDING_TIME_LIMIT + 0.04`. Does the test fail? And what does the helper's "just over"
  case, at 30.01 s, do with that change?

The next one is E50.

## Last reviewed

`4e8b747`, pull request #37 (the shared cflib fake), closed 2026-12-08. Open:
pull request #38, pull request #39 and pull request #40.

Review queue: empty (posted to pull request #40).
