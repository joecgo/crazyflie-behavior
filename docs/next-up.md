# Next up

The project's state on one page, read first by a fresh work session.
`/wrap-up` rewrites it at the end of each work session.

**Keep it current.** When an item here finishes (a decision made, a pull
request merged, a step built), update this page in the same step: remove or
move the item, renumber the list, and update "Last commit" and
"Uncommitted".

- **Date:** 2026-12-31 (Pacific)
- **Last commit:** `d6007a5`, pushed to `origin/main` on 2026-12-31, then these records, not pushed. Uncommitted: nothing.
- **Milestone:** *Fetch*, milestone 3 (Joe, 2026-12-16).

## Done last

- **The project review of `e4abb18..d6007a5` is done** (2026-12-31, high, fresh). Its findings are in
  `docs/review-queue.md`, all open, and the full report is
  `drafts/project-review-2026-12-31.md` (not in the repository). Two change which requests are
  approved: a landing step that takes too long, and a level descent that's over. No behavior asks
  for either today.
- **Two more changes, each reviewed** (2026-12-31): `is_command_needed` is
  `is_flight_request_needed` (`21537ff`), and the rule after a flight end is one check
  (`d6007a5`). No flight behavior changes.
- **Pull request #99 is reviewed and closed**, not merged (Joe, 2026-12-31).
- **Names and readability in #216's code** (2026-12-31, from `cab512c` on): among them
  `get_climb_progress`, `get_next_landing_request`, `_prepare_to_close_link`, `LinkClosure` and
  `failsafe_landing_request` (`7c23691`). A movement request
  is now an arm request or a flight request. `TickLogger.write` is five steps in one order, so a
  flight end's line always comes after the behavior's messages. A behavior has no status until it has finished a
  tick (`e1cbbe5`). `668aaf3` and `7a7cfa8` are docstrings. No flight behavior changes.
- **The laptop froze for 5 to 7 s several times** (2026-12-31), with PyCharm
  using most of the processor each time. Mock hovers ended by the failsafe: 5 of 98. With PyCharm
  closed, after a restart: 0 of 60, and no pause in 12 minutes. With a fresh PyCharm, pauses of up
  to 1.1 s came back, so it's very likely the cause. Why it does it isn't settled.
- **Three more changes to #216 are built** (2026-12-30), each a commit of its own. Behaviors make
  their commands and the safety layer only approves them (`c179deb`, recording format 12). A
  climb says how it is going (`641b55d`). The flight end lands a hover test whose take-off runs
  out of time (`dd993b0`). ruff, pyright and the tests pass at each.
- **#216's fixes from pull request #99's findings are built** (`4e7b1f4`, 2026-12-30):
  findings 1 to 8, 11 and 12, and one place that runs a request's safety rules. Findings 9
  and 10 are skipped (Joe). Recording format 11. ruff, pyright, the tests and bug planting
  pass. The plan, with each answer and what differs from it, is `drafts/216-fixes-plan.md`
  (not in the repository).
- **No commit from `4e7b1f4` on has flown.**
- **#216 is built** (`e8f2482`, 2026-12-29): behaviors and the failsafe landing ask for each
  step of a climb and a landing, the safety layer judges each one, and the tick step holds
  the flight state and is the only sender. The adapters decide nothing. Recording format
  10, with the 39 version-3 recordings converted. Its project review is done, and the bug
  it found is fixed: a behavior that's done on the tick it asks for a take-off is an error
  now (Joe). Not flown.
- **The field-test session waits until after #216** (Joe, 2026-12-29).
- **#218 is built** (`b514e7e`, 2026-12-28) and reviewed: behaviors are pure decide functions,
  and the decision loop lets one decide again after a refusal. Pull requests #96, #97 and #98
  are closed (2026-12-29).
- **Built since the last flight, not flown:** the safety rules as rule lists, the
  flight state, `MoveTo` (`ebbd4b9`), the decision loop (`b514e7e`) and #216
  (`e8f2482`, then everything from `4e7b1f4` on).
- **Known gap:** after a take-over, a falsely low very first down range reading above
  about 2.6 m can still stop the motors in the air (#23 covers taller spaces). The
  final descent's time limit can also still be too short when every recent down range
  reading is falsely low (Joe keeps it as it is).

## In progress

- **The project review's findings wait for Joe's approval.** Fix none before it. Then the fixes, then
  the next review pull request (number 101 or later).
- **The tour still says "may be flying"**: its excerpts and glossary pop-ups come
  from an older commit. The wording changes when the tour moves to a newer one.
- **Two texts for Joe to edit** still say every decision is recorded in the ADRs:
  README.md, lines 23-27, and the footers of the tour's pages.

## Next three

1. Fix the project review's findings that Joe approves (`docs/review-queue.md`, "Findings").
   Then the next review pull request, `e4abb18` to `main`, once Joe says so, with a comment for
   each finding. It takes E87 to E92 and the new explain-backs. Fix
   `.claude/skills/review-packet/list_names.py` before its packet, if Joe approves that one. All
   before the flights, since these commits change the safety layer, the Crazyflie adapter and the
   tick loop. Opus, high.
2. The next field-test session (`/field-session`). Before the first flight, restart the laptop,
   keep PyCharm closed, and fly about 20 mock hovers to compare with 5 failsafe endings in 98: a
   freeze stops the tick loop too. Hover first, then Failsafe low and
   Failsafe high (#212). The first flights on the new safety rules, the flight state, the
   `MoveTo` build, the decision loop and the climb and landing build. Then the velocity
   cap's first flight: look at the speed on a take-off to 1 m and its landing. The pause
   at about 0.28 m will still be there (#217 waits). Before Fetch's first flight (Joe,
   2026-12-20). Sonnet, medium, then Opus, high for `/debrief`.
3. `/decide #217`, what's still open in it, then build it: the climb's pause at the
   hand-over, and the landing. Option C is decided for both (Joe, 2026-12-29). Read
   `docs/decision-backlog/217.md` first. Then `/project-review`. Opus, Extra.

**Small, ready any time** (Sonnet, medium): the older wording listed in pull
request #90's review summary, part of it fixed in `c9d0054`.

## Then, in order

4. `/decide #221`, then build what it changes: which of the base classes left
    go (`Behavior`, `TickStep`, `Clock` and `TuningGroup`). Each
    becomes a function, becomes a frozen dataclass of functions, or stays.
    Before the tour rebuild, since the tour shows some of them (Joe,
    2026-12-27). With them, six more candidates that aren't base classes (Joe,
    2026-12-30): `FakeDrone`, `ForgedLowBattery`, `LogBlocks` (after the
    next field tests), `CrazyflieCommands` (with #217 or right after),
    `DroneInterface.emergency_stop` and `TickLogger` (low priority). The choices are prepared in
    `drafts/221-choices.md` (not in the repository). Opus, high.
5. Rebuild the project tour (`/project-tour`) once #217 is built, reviewed and
    flown, and #221 is settled with its changes in: the overview, chapters 1 to
    3 and the Flight Viewer, on a newer commit. Not earlier: #217 changes
    the climb and the landing that chapter 1 shows. Opus, high.
6. `/decide #213`: Fetch's states in one `match` or a table of transitions,
    before its first state is written. Opus, high.
7. `/decide #205`: the launch button, before Fetch's first flight. Opus,
    high.

Later, when their time comes: #204 (replay tests, if Fetch needs them) and
#211 (steering mode, before it's built).

## Fetch

- **Goal:** an interactive behavior, with no spatial analysis or point clouds
  yet. The drone picks a location from a square grid of possible landing
  points, the player picks it up, it plays fanfare, the player puts it back
  down at the launch point, and the operator presses the launch button. It
  repeats until the battery runs out.
- **First:** ADR-0121's build (done 2026-12-18), then C8 (Joe, 2026-12-16; built 2026-12-17). Replay tests (#204)
  wait until Fetch turns out to need them.

## Last reviewed

`e4abb18`, 2026-12-31 (pull request #99): the last row of `REVIEW.md`'s review log.
Everything after it goes to the next review: the fixes to that pull request's findings
(`4e7b1f4`), `9158e22` and `f81bb2c` (merged from `origin/main`), `c179deb`, `641b55d`, `dd993b0` and 2026-12-31's
commits, from `cab512c` on.

Review queue: the decisions of those fixes and of the changes after them, the project review's
findings, and E92. The build's own decisions and its finding are comments on pull request #99.
