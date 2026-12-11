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

## Last reviewed

`dab4b21`, pull request #41 (ADR-0114), closed 2026-12-09. The next code
review covers everything after it.

Review queue: 2 decisions, 0 findings waiting (`docs/review-queue.md`).
