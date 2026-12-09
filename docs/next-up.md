# Next up

The project's state on one page, read first by a fresh work session.
`/wrap-up` rewrites it at the end of each work session.

**Keep it current.** When an item here finishes (a decision made, a pull
request merged, a step built), update this page in the same step: remove or
move the item, renumber "Next three", and update "Last commit" and
"Uncommitted".

- **Date:** 2026-12-08 (Pacific)
- **Last commit:** the day's wrap-up records (2026-12-08), after `4543b34`.
  Uncommitted: nothing.
- **The tour:** chapter 2 (the safety layer) is unscheduled (Joe, 2026-12-08;
  #170). Chapter 3 (the tick) is in the next milestone.

## Done last

- **ADR-0113** decided and built (the limit helper, `1a5ed10`): limit tests in
  safety code take their cases from `tests/limit_test_helpers.py`. Two spots
  with no test are noted in #190. Working rule 12 added.
- **Reviews:** pull requests #37, #38 and #39 closed unmerged (Joe approved
  #39 as is). Pull request #40 opened.
- **Airworthy's scope:** the regression flights are flown once, at the end;
  tour chapter 2 left it.

## In progress

- Joe's review of pull request #40 (ADR-0113 and the fixes to pull request
  #39's findings, `30158b8..b1dd5e5`). No project review covers ADR-0113 or the
  helper file's rename. Its summary lists three findings open with no fix
  recommended: the forged low battery's saved take-off height, `FaultDrone`'s
  copied yaw-rate default, and `is_ignored_while_crossing_the_bad_flow_zone`'s
  name.

## Next three

1. C9, the rest of the small mechanisms Joe kept:
   - the time limit on closing the link (#163)
   - with it: can the adapter swallow a `BoundedSimClock` failure (#132), and
     reword `ARCHITECTURE.md`'s sentence on what crosses threads rather than
     move code (#176; Joe approves the wording first)

2. C7, both phases (#147, needs a decision and an ADR):
   - phase 1: log the tuning values, commit and versions at start-up
   - phase 2: group the values and pass them in (touches flight-critical code)
   - phase 3, per-run overrides, only when something needs it

3. One state object per take-off and landing phase (#160), before #159.

## The next milestone

- Last: C8, behavior building blocks and the tick's outcome (#112), with the
  first behaviors. Nothing about the plan changes, so no ADR for the move
  (Joe, 2026-12-04).
- #146, the adapter's events in recordings, before its first field session.

## The rest of Airworthy

After "Next three", in this order:

- The mock runs the real take-off and landing code (#159, needs an ADR). It
  also answers #64 and #122.
- Section 4's unenforced import rules (#183).
- The regression flights (#185), once, at the end, with the rescue landing
  flown on hardware (part of #105). Passing them reaches Airworthy. Their
  debrief checks the recordings and drops the snapshot line (#155).

Also in Airworthy, order not set:

- Yes-or-no renames, in one pass (#100).
- The clarity items from ADR-0077's fresh read: check which still hold, then
  Joe picks (#124).
- The reason ADR-0102 gives, and its comment in `connect()` (#187).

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

`30158b8`, pull request #39 (ADR-0111, ADR-0112), closed 2026-12-08. Open:
pull request #40.

Review queue: empty (posted to pull request #40).
