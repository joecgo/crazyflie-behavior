# Next up

The project's state on one page, read first by a fresh work session.
`/wrap-up` rewrites it at the end of each work session.

**Keep it current.** When an item here finishes (a decision made, a pull
request merged, a step built), update this page in the same step: remove or
move the item, renumber "Next three", and update "Last commit" and
"Uncommitted".

- **Date:** 2026-12-15 (Pacific)
- **Last commit:** `843091f` Work log: 2026-12-15. Uncommitted: Airworthy 1's
  test logs, session doc and debrief; ADR-0119; the snapshot line's removal
  (the tick step, the bench program, their tests); the log file check's limit;
  the facts register, the
  field-testing README, the backlog, the review queue, the work log; this page.
- **The tour:** chapters 1 to 3 are done and published, their pins on
  today's code (pull request #56). The portfolio site builds the tour from
  `docs/tour/` at the commit in its `crazyflie-project-tour.commit`, so
  publishing is changing that commit (pull request #61; portfolio pull
  request #4).

## Done last

- **Airworthy 1 flown** (Joe, 2026-12-15, commit `843091f`, working tree not
  clean): the Crazyradio unplug probe, two hovers, both failsafes, the e-stop
  drop and the rescue landing. Joe called *Airworthy* passed: every flight met
  its criteria (the regression hover on its refly, 4 back and 3 left; the
  first try landed about 25.5 cm out after a battery change). The rescue
  landing's exit code is 0 on a reflight. A propeller test was run in the
  session too. All results are in the test logs and
  `docs/field-testing/sessions/2026-12-15-airworthy-1.md`.
- **Airworthy 1 debriefed** (2026-12-15): the recordings match the text logs
  in every run, so the snapshot line is gone (ADR-0092). The Flow deck's image
  quality was normal, the hovers held 0.51 m, and the drone's lock after an
  emergency stop is the firmware's design. An unplugged Crazyradio hangs the
  program; Joe left that as it is, with the steps in the field-testing README
  (ADR-0119). The log file check now warns past 8%
  between M1 and M3 and waits past 10% (Joe; it waited past 5%).
  *Airworthy* has no backlog row left.
- **ADR-0118 built** (pull request #59, `5c27c8c`) and the review checks
  (pull requests #66 and #68, merged).
- **Airworthy 1 made simpler for Joe** (pull requests #63 to #65): the rescue
  hover is started and killed from the field test app's watch; a log file
  check prints "go on" or "wait" after each flight.

## In progress

Explain-backs E59, E60 and E61 are unanswered (E61 is in pull request #54's
packet), and pull request #48's two glossary findings still wait for Joe's OK
on the text. Two commits on main fail two architecture tests each on their
own (`995e57a`, `4464d89`; the next commits pass): left as they are, Joe's
call.

## Next three

1. Commit the flights, the debrief and the code changes (low, Sonnet). No
   `/project-review` for the snapshot line's removal from the tick step (Joe,
   2026-12-15).
2. The next milestone (below).

## The next milestone

- Last: C8, behavior building blocks and the tick's outcome (#112), with the
  first behaviors. Nothing about the plan changes, so no ADR for the move
  (Joe, 2026-12-04).
- #146, the adapter's events in recordings, before its first field session.

## Last reviewed

`0657caf`, pull request #54 and pull request #55, approved and closed 2026-12-14. The next code
review covers everything after it.

Review queue: see `docs/review-queue.md`.
