# Next up

The project's state on one page, read first by a fresh work session.
`/wrap-up` rewrites it at the end of each work session.

**Keep it current.** When an item here finishes (a decision made, a pull
request merged, a step built), update this page in the same step: remove or
move the item, renumber "Next three", and update "Last commit" and
"Uncommitted".

- **Date:** 2026-12-07 (Pacific)
- **Last commit:** `13ca247`, ADR-0110's landing fix, then this day's records.
  Uncommitted: nothing. Not pushed yet.
- **The tour:** chapter 2 (the safety layer) is left for Airworthy. It can
  start now and run in the background beside other work (Joe, 2026-12-04).
  Chapter 3 (the tick) is in the next milestone.

## Done last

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

- The review of pull request #37 (`bc3faf0` onward: the shared cflib
  fake, ADR-0106 to ADR-0109): pending Joe's feedback.
- Joe's code review of ADR-0110 (`6d5a4e2`, `13ca247`): with pull request #37's or
  the next. The review queue holds its findings.

## Next three

1. C9, the rest of the small mechanisms Joe kept (#182):
   - the `Streak` helper
   - the `DroneWrapper` base class for fault drones (with #44)
   - the helper that tests just under, at and just over a limit
   - the time limit on closing the link (#163)

**Alongside, now:** tour chapter 2, the safety layer (`/project-tour`; #170
and #180 come with it). First bring the rest of the redesign's branch to
`main` (#189: the tour skill's rules, ADR-0096's amendment, its mistakes and
work log entries). A second work session's edits to the shared records go to
`drafts/` (the one-writer rule).

2. C7, both phases (#147, needs a decision and an ADR):
   - phase 1: log the tuning values, commit and versions at start-up
   - phase 2: group the values and pass them in (touches flight-critical code)
   - phase 3, per-run overrides, only when something needs it

## The next milestone

- Last: C8, behavior building blocks and the tick's outcome (#112), with the
  first behaviors. Nothing about the plan changes, so no ADR for the move
  (Joe, 2026-12-04).
- #146, the adapter's events in recordings, before its first field session.

## The rest of Airworthy

- The mock runs the real take-off and landing code (#159).
- The other open `ARCHITECTURE.md` section 7 rows are #147 and #159. Section
  4's unenforced import rules are #183.
- The regression flights (#185): the one after the take-off and landing
  refactor hasn't been flown. Not placed yet.

## Explain-backs waiting

- **E45** (ADR-0108's duplicate check, 2026-12-07): you add a test for the
  safety layer to `tests/safety/test_safety_layer.py` and plant the bug the
  approved list names for it. Which tests do you run with the plant in, and
  what result means the new test gets dropped or folded into another?

- **E46** (ADR-0110's floor check, 2026-12-07): the take-off rule's floor
  check was `if down.value.distance > TOUCHDOWN_DOWN_RANGE:` (refuse: not
  on the floor) and is now `if not down.value.distance <= TOUCHDOWN_DOWN_RANGE:`.
  What does each do with a NaN distance, and why?

The next one is E47.

## Last reviewed

`bc3faf0`, pull request #36 (ADR-0105), closed 2026-12-07. Open: pull
request #37.

Review queue: empty (posted to pull request #37).
