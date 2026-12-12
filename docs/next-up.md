# Next up

The project's state on one page, read first by a fresh work session.
`/wrap-up` rewrites it at the end of each work session.

**Keep it current.** When an item here finishes (a decision made, a pull
request merged, a step built), update this page in the same step: remove or
move the item, renumber "Next three", and update "Last commit" and
"Uncommitted".

- **Date:** 2026-12-12 (Pacific)
- **Last commit:** the records of ADR-0117's review, after `415e72c`
  (ADR-0117 built, with the project review's fixes). Uncommitted: nothing.
- **The tour:** chapter 2 (the safety layer) is done, linked from chapter 1
  and the overview (closed, Joe, 2026-12-11). Chapter 3 (the tick) is in
  the next milestone.

## Done last

- **ADR-0117 built and reviewed** (high, not max, Joe's call; six findings,
  all fixed): take-off and landing holds its phase in one field, one frozen
  object per phase; the touchdown detector stays a field;
  `landing_approach_ends_at` for the tests. Glossary *Take-off and landing
  phase*.
- **ADR-0115's phase 2 and ADR-0116 built and reviewed** (high, 5 findings,
  all fixed): tuning groups are frozen dataclasses beside their owners,
  passed in; `--set GROUP.NAME=VALUE` overrides a value within its override
  range, with its unit in a refusal. The tour's numbers after phase 2: #198.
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

Joe's review of everything after `86745ef`, pull request #46:
ADR-0115's phase 2 and ADR-0116, built and reviewed (high, not max, Joe's
call; five findings, all fixed; no fresh-context read), the recording
reader's format version refusal, and tour chapter 2. Its packet is
`drafts/review-packets/2026-12-11.md`.

Joe's review of everything after `e9e8733` (branch `review/2026-12-12`):
ADR-0117, built and reviewed (high, not max; six findings, all fixed; no
fresh-context read). Its packet is `drafts/review-packets/2026-12-12.md`.

## Next three

1. The mock runs the real take-off and landing code (#159, needs an ADR;
   it also answers #64 and #122).

2. Section 4's unenforced import rules (#183).

## The next milestone

- Last: C8, behavior building blocks and the tick's outcome (#112), with the
  first behaviors. Nothing about the plan changes, so no ADR for the move
  (Joe, 2026-12-04).
- #146, the adapter's events in recordings, before its first field session.

## The rest of Airworthy

After "Next three", in this order:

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

`86745ef`, pull request #42 (ADR-0115's phase 1), closed 2026-12-11. The
next code review covers everything after it.

Review queue: 3 decisions and 6 findings (all fixed) waiting
(`docs/review-queue.md`).
