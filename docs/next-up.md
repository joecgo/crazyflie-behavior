# Next up

The project's state on one page, read first by a fresh work session.
`/wrap-up` rewrites it at the end of each work session.

**Keep it current.** When an item here finishes (a decision made, a pull
request merged, a step built), update this page in the same step: remove or
move the item, renumber "Next three", and update "Last commit" and
"Uncommitted".

- **Date:** 2026-12-07 (Pacific)
- **Last commit:** `fca64f9`, the failsafe tests on the shared fake, not
  pushed; `a55c8b4` and before are pushed. Uncommitted: the shared cflib fake's last step
  (`adapter.py` and the tests in `tests/drone/crazyflie/`,
  `test_snapshot_rules.py`, `test_hover_test.py`) and records (backlog row 158 removed,
  ADR-0106 and ADR-0107 built, #190's hand plants, the review queue, M-368 to
  M-370, this brief). Pull request #36 is open for its review.
- **The tour:** chapter 2 (the safety layer) is left for Airworthy. It can
  start now and run in the background beside other work (Joe, 2026-12-04).
  Chapter 3 (the tick) is in the next milestone.

## Done last

- **#158 done** (2026-12-07, uncommitted): `adapter.py`'s test-only forwards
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
- **ADR-0106 and ADR-0107** (2026-12-06): #158 is decided. Shared test code
  goes in a plain module, imported by its path; the fake is
  `tests/fake_cflib.py`, fixtures in `tests/conftest.py`. It grows from
  connect's `FakeCflib` under a plain parent mock, so the connect tests and the
  stored transcripts don't change (checked by a fresh Opus pass). M-363,
  M-364. Joe skipped E44; M-367 (a second work session wrote this brief).
- **ADR-0105** (2026-12-06), from Joe's comments on pull request #35:
  `@after_first_snapshot` on every command but the emergency stop, with a
  fitness function; the landing at disconnect and the wait for not flying
  measure `dt` start to start, passes a tick apart; `TICK_RATE` in
  `timing/`; a test for CRLF line endings; Q-59 and a coding-style pattern.
  Its project review (high, fresh) found ten, all fixed. M-355 to M-362.
- **Pull request #36** opened (`1523ba4..bc3faf0`): packet
  `drafts/review-packets/2026-12-06.md`, 17 comments at their lines.
- **ADR-0104** (2026-12-05): take-off and landing decides from the tick's
  snapshot; pull request #35.

## In progress

- The shared cflib fake's last step waits to be committed (one commit, `Implements ADR-0106,
  ADR-0107`). `drafts/158-shared-cflib-fake-handoff.md` can go after it.
- Pull request #36 (ADR-0105): waiting for Joe's comments.
- `drafts/tour-fixes/`, `drafts/tour-overview-handoff.md`,
  `drafts/tour-failures-merge-handoff.md`,
  `drafts/tour-failures-merge-records.md`,
  `drafts/pr31-fixes-handoff.md` and `drafts/pr31-replies.md` are done and can
  go.
- The tour: the lambda note's title still names only the drone's lambda, which
  Joe left out (M-304). Chapter 1's old private preview is behind; republish
  it only if Joe asks.

## Next three

1. C9, every small mechanism Joe kept, the missing-value table first (#182):
   - the missing-value table for the pre-check and the take-off rule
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

- The C9 items put off past *Airworthy* (#186).
- Last: C8, behavior building blocks and the tick's outcome (#112), with the
  first behaviors. Nothing about the plan changes, so no ADR for the move
  (Joe, 2026-12-04).
- #146, the adapter's events in recordings, before its first field session.
  The simulator and replay tests (#181) have no milestone yet (Joe, 2026-12-06).

## The rest of Airworthy

- The mock runs the real take-off and landing code (#159).
- The other open `ARCHITECTURE.md` section 7 rows are #147 and #159. Section
  4's unenforced import rules are #183.
- The regression flights (#185): the one after the take-off and landing
  refactor hasn't been flown. Not placed yet.
- Joe's line-by-line review of all the code (`REVIEW.md`'s review log).

## Explain-backs waiting

None. The next one is E45.

## Last reviewed

`1523ba4`, pull request #35 (ADR-0104), closed 2026-12-06. Open: pull
request #36 (`1523ba4..bc3faf0`, ADR-0105).

Review queue: ADR-0106's and ADR-0107's decisions (the rest was posted to
pull request #36).
