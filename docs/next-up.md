# Next up

The project's state on one page, read first by a fresh work session.
`/wrap-up` rewrites it at the end of each work session.

**Keep it current.** When an item here finishes (a decision made, a pull
request merged, a step built), update this page in the same step: remove or
move the item, renumber "Next three", and update "Last commit" and
"Uncommitted".

- **Date:** 2026-12-15 (Pacific)
- **Last commit:** pull request #59 merged (`5c27c8c`): ADR-0118 built. On
  pull request #66's branch: the review checks and this page.
  Uncommitted: none.
- **The tour:** chapters 1 to 3 are done and published, their pins on
  today's code (pull request #56). The portfolio site builds the tour from
  `docs/tour/` at the commit in its `crazyflie-project-tour.commit`, so
  publishing is changing that commit (pull request #61; portfolio pull
  request #4).

## Done last

- **ADR-0118 built** (pull request #59, merged 2026-12-15 as `5c27c8c`): the
  mock runs the Crazyflie adapter's take-off and landing on the fake drone,
  closing #159, #64 and #122; the vertical controller model is now #202, and
  the fake drone's 2 s status difference is #203. Joe kept the choices made
  while building. The fake drone has its own module, `drone/fake_drone.py`,
  with its `ARCHITECTURE.md` rows and an import fitness function, refuses a
  move of no duration, and has a glossary row.
- **Airworthy 1 made simpler for Joe** (pull requests #63, #64 and #65,
  2026-12-15): the rescue hover is started and hard-killed from the field
  test app's watch; the unplug probe writes its own log; a log file check
  prints "go on" or "wait" after each flight, so Joe enters only each
  flight's landing.
- **The Airworthy 1 session planned** (pull request #60, Joe, 2026-12-14):
  see "The rest of Airworthy".
- **Publishing the tour by a pinned commit** (pull request #61, Joe,
  2026-12-14): the tour-writing skill says so; no more hand copies.
- **Six "needed by" values** (pull request #57, Joe, 2026-12-14): every
  backlog row's "Needed by" is one of six, with its own trigger after a colon
  where it adds something; the backlog's intro names them.
- **Tour catch-up and backlog cleanup** (pull request #56, Joe, 2026-12-14):
  the pins moved to today's code (#180); `tools/tour_numbers.py` reads tuning
  fields by group name and the pop-ups show setting names (#198); the
  lost-link strip splits in two on a phone (#188); the old tour branch's
  leftovers brought to main (#189). Removed without fixing: #13, #14, #28,
  #62, #96, #107, #109, #118, #156, #173, #174, #197; #84 folded into #159;
  #8, #70 and #83 re-dated.
- **#183, the one-way imports out of `drone/` and `safety/`** (Joe,
  2026-12-14): an added line in ADR-0008, `ARCHITECTURE.md` rule 9 now
  [fitness], and two tests in `tests/architecture/test_import_rules.py`,
  `test_the_drone_package_never_imports_a_higher_layer` and
  `test_the_safety_package_never_imports_a_higher_layer`, each proven by a
  planted import (any form, `from crazyflie_behavior import safety` too).
- **Backlog row 190 closed, no new tests** (Joe, 2026-12-14). The 2026-12-14 rerun's
  plants that failed no test: 164, 167 and 180 are caught after all (the
  plant script misread them, M-433); the other ten need no test. The reasons
  are in its closing commit's message (Joe's choice).
- **The fix pass for pull request #49's 31 findings** (Joe: "All 31, your
  calls first"), and its project review (high, fresh, 25 findings: 21 fixed,
  2 kept as built by Joe's call, 2 open). Joe approved it as pull request #54 and pull request #55,
  with one packet `drafts/review-packets/2026-12-14.md`. The mock's level-out
  keeps the vertical speed until the motor cut; the floor stops a descent;
  every floor height is 1 cm. Glossary: Wait slice, Level-out (new),
  Zero-thrust setpoint, Streak, Drone lock, Log block, Diagnostic block. The fresh read's items in older
  code: its three false claims and the hard-to-read docstrings fixed, the rest
  dropped by Joe's rules, now in `docs/coding-style.md` (a name can leave
  detail to its docstring; everyday words keep their everyday sense).
- **#199, function names after the UE coding standard** (Joe, 2026-12-13):
  a function's name starts with a verb, from a list in `coding-style.md`
  where one fits (domain verbs need no approval; Joe checks names in his
  code reviews); `get_` plus the value for a getter, `compute_` for math,
  `make_` for a small struct. 44 functions in `src/` renamed; test helpers
  get renamed when a change touches them. The tour's pages use the new names.
- **ADR-0117 built and reviewed** (high, not max, Joe's call; six findings,
  all fixed): take-off and landing holds its phase in one field, one frozen
  object per phase; the touchdown detector stays a field;
  `landing_approach_ends_at` for the tests. Glossary *Take-off and landing
  phase*.
- **ADR-0115's phase 2 and ADR-0116 built and reviewed** (high, 5 findings,
  all fixed): tuning groups are frozen dataclasses beside their owners,
  passed in; `--set GROUP.NAME=VALUE` overrides a value within its override
  range, with its unit in a refusal. The tour names a field as `--set` does
  (`reading_limits.stale_after`).
- **Walked through ADR-0115 with Joe.** The log now gives each tuning value
  its own line. Phase 3 (per-run overrides) is next after phase 2, with its
  own ADR; ideas to vet are in `drafts/phase-3-ideas.md`.
- **ADR-0115's phase 1 built and reviewed** (high, 18 findings, all fixed):
  start-up logs the versions, the log file gets the tuning values, and the
  header keeps them (format version 2). The hover program records the height
  it flew. Glossary *Tuning value* and *Tuning group*. Five constants renamed;
  the tour follows them.
- **ADR-0114 built and reviewed** (max, 17 findings, 16 fixed): the link close
  has a 5 s time limit through `run_with_time_limit`; a close counts as done
  however it ends. `OPEN_LINK_TIME_LIMIT`, `CLOSE_LINK_TIME_LIMIT`, glossary
  *Abandoned call*. The tour reads it as `link.open_link_time_limit`.
- **#193:** closing only the radio link has no time limit (checked in source);
  a bench probe of the Crazyradio's USB calls when unplugged is committed, and
  the unplug bench test joined #185.
- **Reviews:** pull requests #46 and #47 closed unmerged (Joe: done; he
  approved #47); #40 and #41 closed unmerged (Joe approved both as is).
- **#132, #176:** the test clocks call `pytest.fail`; `ARCHITECTURE.md`'s
  Threads bullet reworded.

## In progress

Pull request #66 waits on Joe: review checks for a division by 0
(`docs/coding-style.md`, `REVIEW.md` Q-60), a new class that should be split
out (Q-61) and a new object's glossary row (Q-38), from the three things Joe
found in pull request #59 (M-439 to M-441).

Explain-backs E59, E60 and E61 are
unanswered (E61 is in pull request #54's packet), and pull request #48's two glossary
findings still wait for Joe's OK on the text. Two commits on main fail two
architecture tests each on their own (`995e57a`, `4464d89`; the next commits
pass): left as they are, Joe's call.

## Next three

1. The Airworthy 1 session: the regression flights and the bench test
   (below), which reach Airworthy.
2. Their debrief: the results, and the recordings checked against the text
   logs (#155).
3. The next milestone (below).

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
- Their session is planned as
  [Airworthy 1](field-testing/sessions/2026-12-15-airworthy-1.md), on
  2026-12-15 (tentative), with a test log per test. Joe set its pass criteria
  and choices on 2026-12-14; the commit to fly and the mock runs come next.

## Last reviewed

`0657caf`, pull request #54 and pull request #55, approved and closed 2026-12-14. The next code
review covers everything after it.

Review queue: see `docs/review-queue.md`.
