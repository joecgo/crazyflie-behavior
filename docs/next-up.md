# Next up

The project's state on one page, read first by a fresh work session.
`/wrap-up` rewrites it at the end of each work session.

**Keep it current.** When an item here finishes (a decision made, a pull
request merged, a step built), update this page in the same step: remove or
move the item, renumber "Next three", and update "Last commit" and
"Uncommitted".

- **Date:** 2026-12-09 (Pacific)
- **Last commit:** the tuning values' log lines and ADR-0115's phase 3
  change, after `2665656` (review queue emptied into pull request #42).
  Uncommitted: nothing.
- **The tour:** chapter 2 (the safety layer) is unscheduled (Joe, 2026-12-08;
  #170). Chapter 3 (the tick) is in the next milestone.

## Done last

- **Walked through ADR-0115 with Joe.** The log now gives each tuning value
  its own line. Phase 3 (per-run overrides) is next after phase 2, with its
  own ADR; ideas to vet are in `drafts/phase-3-ideas.md`.
- **ADR-0115's phase 1 built and reviewed** (high, 18 findings, all fixed):
  start-up logs the versions, the log file gets the tuning values, and the
  header keeps them (format version 2). The hover program records the height
  it flew. Glossary *Tuning value* and *Tuning group*. Five constants renamed;
  the tour's next pin move follows (#180).
- **ADR-0114 built and reviewed** (max, 17 findings, 16 fixed): the link close
  has a 5 s time limit through `run_with_time_limit`; a close counts as done
  however it ends. `OPEN_LINK_TIME_LIMIT`, `CLOSE_LINK_TIME_LIMIT`, glossary
  *Abandoned call*. The tour reads `LINK_TIME_LIMIT` at its pinned commit: when
  the adapter page's pin moves, `tools/tour_numbers.py` and the pages'
  `data-const` names become `OPEN_LINK_TIME_LIMIT`.
- **#193:** closing only the radio link has no time limit (checked in source);
  a bench probe of the Crazyradio's USB calls when unplugged is committed, and
  the unplug bench test joined #185.
- **Reviews:** pull requests #40 and #41 closed unmerged (Joe approved both
  as is).
- **#132, #176:** the test clocks call `pytest.fail`; `ARCHITECTURE.md`'s
  Threads bullet reworded.

## In progress

Joe's review of pull request #42: `dab4b21` to `86745ef`, ADR-0115's phase 1
and the Crazyradio unplug probe, which no project review has covered. Its
packet is `drafts/review-packets/2026-12-09-2.md`. The log's new one-value-per-line
format came after it. Phase 3's ADR waits for Joe's approval of phases 1 and 2.

## Next three

1. C7 phase 2: build the rest of ADR-0115 (#194). Phase 1 is built
   (2026-12-09): start-up logs the versions and tuning values,
   the header keeps them (format version 2), and the dump of today's values
   is committed. Phase 2 groups the values as dataclasses with their owners,
   passed in; the dump test must pass, then goes; project review at max.
   Opus, high; max for the review.

2. Phase 3's ADR, per-run overrides of tuning values (#195), once Joe has
   approved phases 1 and 2. Field testing will need it soon.

3. One state object per take-off and landing phase (#160), before the mock
   runs the real take-off and landing code (#159, needs an ADR; it also
   answers #64 and #122).

## The next milestone

- Last: C8, behavior building blocks and the tick's outcome (#112), with the
  first behaviors. Nothing about the plan changes, so no ADR for the move
  (Joe, 2026-12-04).
- #146, the adapter's events in recordings, before its first field session.

## The rest of Airworthy

After "Next three", in this order:

- Section 4's unenforced import rules (#183).
- The regression flights (#185), once, at the end, with the rescue landing
  flown on hardware (part of #105), and the Crazyradio unplug bench test
  (#193). Passing them reaches Airworthy. Their debrief checks the recordings
  and drops the snapshot line (#155).

Also in Airworthy, order not set:

- Yes-or-no renames, in one pass (#100).
- The clarity items from ADR-0077's fresh read: check which still hold, then
  Joe picks (#124).
- The reason ADR-0102 gives, and its comment in `connect()` (#187).
- ADR-0113's two untested spots (#190).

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

- **E50** (ADR-0114's close time limit, 2026-12-08): with the drone on the floor, `link.py`
  will close the link like this:

  ```python
  try:
      run_with_time_limit(  # the close on a helper thread; past the limit, raises TimeoutError
          "Closing the link", self._sync_crazyflie.close_link, CLOSE_LINK_TIME_LIMIT, ...
      )  # no on_abandon
  except TimeoutError:
      logger.warning(...)
  # close_radio_link_only() calls crazyflie.link.close(): cflib joins its radio thread, no time limit
  ```

  Why must a close past its limit not be followed by `close_radio_link_only()`? And why
  `except TimeoutError`, not `except Exception`?

- **E51** (the test clocks' `pytest.fail`, 2026-12-08): a test clock fails the test from its `sleep_until`
  when a wait never ends. In `connect()`:

  ```python
  try:
      ...  # the waits, which sleep on the test's clock
  except Exception:
      self._close_link()
      self._raise_if_lost_while_connecting()  # after a lost link: raises ConnectionError
      raise
  except BaseException:
      self._close_link()
      raise
  ```

  After a lost link, which error does the test see when the clock raises `AssertionError`, and which
  when it calls `pytest.fail()` (it raises a `BaseException` that isn't an `Exception`)? Why does that
  matter for a test that expects the lost link's error?

- **E52** (ADR-0115's required parameter, 2026-12-09): two ways to write the
  safety layer's constructor once tuning values are passed in:

  ```python
  def __init__(self, drone: DroneInterface, tuning: SafetyTuning) -> None:                  # 1: required
  def __init__(self, drone: DroneInterface, tuning: SafetyTuning = SafetyTuning()) -> None: # 2: a default
  ```

  Start-up logs the tuning values it built. What can go wrong with version 2 that version 1
  prevents? And why do the safety layer and the adapter get one `ReadingLimits` object
  (which holds `stale_after`), not one each?

- **E53** (ADR-0115's flown height, 2026-12-09): two ways to build the hover program's tuning group:

  ```python
  ("take_off_height", TAKE_OFF_HEIGHT)  # 1: the constant, 0.5
  ("take_off_height", take_off_height)  # 2: from --take-off-height, or 0.5 without it
  ```

  For a run with `--take-off-height 0.8`, what does each write in the header? The header also keeps
  the command-line arguments, so why does it still matter?

- **E54** (ADR-0115's format version 2, 2026-12-09): a version 1 header has no `tuning` field. In the reader:

  ```python
  if format_version != FORMAT_VERSION:  # was: format_version > FORMAT_VERSION
      raise ValueError(f"Format version {format_version} isn't the one this code reads ...")
  header = decode_header(first)  # raises "Expected the fields ..." unless the fields match exactly
  ```

  With the old `>`, which of the two errors does a version 1 recording give? What would you wrongly
  conclude about the file?

The next one is E55.

## Last reviewed

`dab4b21`, pull request #41 (ADR-0114), closed 2026-12-09. The next code
review covers everything after it.

Review queue: 2 decisions, 0 findings waiting (`docs/review-queue.md`).
