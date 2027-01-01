# Next up

The project's state on one page, read first by a fresh work session.
`/wrap-up` rewrites it at the end of each work session.

**Keep it current.** When an item here finishes (a decision made, a pull
request merged, a step built), update this page in the same step: remove or
move the item, renumber the list, and update "Last commit" and
"Uncommitted".

- **Date:** 2027-01-01 (Pacific)
- **Last commit:** `a09c7db`, pushed to `origin/main` on 2027-01-01, then the new flight order, not pushed. Uncommitted: nothing.
- **Milestone:** *Fetch*, milestone 3 (Joe, 2026-12-16).

## Done last

- **Simpler safety code, from Joe's reading of pull request #101** (2027-01-01): plain commands are the
  default case where a command is approved or recorded (`457fc48`, `630431e`), and every rule that
  needs a value reports it when it's missing (`3761e7f`). What's reported is the same.
  `count_movement_before_send` is merged into `add_movement` (`5d2f23c`). Reviewed, not flown, and not in pull request #101: it goes in the next review.
- **The project review's findings are fixed** (2026-12-31; `ed6c574`, `9da27a0`, `46e60a5`), all 18
  but the last, which stays (Joe). The review covered `e4abb18..d6007a5`. Two fixes change what the
  safety rules approve: a landing hover or approach that takes too long, and a final descent that's
  over, are refused. No behavior asks for either today. The full report is
  `drafts/project-review-2026-12-31.md` (not in the repository).
- **Two more changes, each reviewed** (2026-12-31): `is_command_needed` is
  `is_flight_request_needed` (`21537ff`), and the rule after a flight end is one check
  (`d6007a5`). No flight behavior changes.
- **Pull request #101 is reviewed and closed**, not merged (Joe, 2027-01-01), with its explain-backs
  done. So is pull request #99 (Joe, 2026-12-31).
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
- **The field-test session waits until after #217 and #221** (Joe, 2027-01-01).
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

- **The next review waits for Joe**: everything after `3c1e397`, for reading only, as a pull request
  from `review/2027-01-01` into `review-base/2027-01-01`. It has no review packet (Joe, 2027-01-01).
  Nothing in it has flown.
- **The tour still says "may be flying"**: its excerpts and glossary pop-ups come
  from an older commit. The wording changes when the tour moves to a newer one.
- **Two texts for Joe to edit** still say every decision is recorded in the ADRs:
  README.md, lines 23-27, and the footers of the tour's pages.

## Next three

1. Joe reads the pull request from `review/2027-01-01`. Then fix what comes up on `main`, close
   the pull request without merging it, and give it a row in `REVIEW.md`'s review log. Before the
   flights, since these commits change the safety layer and the tick loop. Opus, high.
2. `/decide #217`, what's still open in it, then build it: the climb's pause at the
   hand-over, and the landing. Option C is decided for both (Joe, 2026-12-29). Read
   `docs/decision-backlog/217.md` first. Then `/project-review`. Opus, Extra.
3. `/decide #221`, then build what it changes: which of the base classes left
   go (`Behavior`, `TickStep`, `Clock` and `TuningGroup`). Each
   becomes a function, becomes a frozen dataclass of functions, or stays.
   Before the flights (Joe, 2027-01-01) and the tour rebuild, since the tour shows some of
   them (Joe, 2026-12-27). With them, six more candidates that aren't base classes (Joe,
   2026-12-30): `FakeDrone`, `ForgedLowBattery`, `LogBlocks`, `CrazyflieCommands` (with #217
   or right after), `DroneInterface.emergency_stop` and `TickLogger` (low priority). The
   choices are prepared in `drafts/221-choices.md` (not in the repository). Opus, high.

**Small, ready any time** (Sonnet, medium): the older wording listed in pull
request #90's review summary, part of it fixed in `c9d0054`.

## Then, in order

4. The next field-test session (`/field-session`), after #217 and #221 (Joe, 2027-01-01). Before
    the first flight, restart the laptop, keep PyCharm closed, and fly about 20 mock hovers to
    compare with 5 failsafe endings in 98: a freeze stops the tick loop too. Hover first, then
    Failsafe low and Failsafe high (#212). Then a take-off to 1 m and its landing, to look at the
    speed under the velocity cap. Before Fetch's first flight (Joe, 2026-12-20). Sonnet, medium,
    then Opus, high for `/debrief`.
    **All of this flies for the first time together:** the safety rules, the flight state, the
    `MoveTo` build, the decision loop, the climb and landing build, the velocity cap,
    #217's new climb and landing, and #221's changes. The old order gave the velocity cap a
    flight before #217, and #221's `LogBlocks` change came after the flights, since it runs on
    the real drone. So a problem in the air will be harder to trace to one change.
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

`3c1e397`, 2027-01-01 (pull request #101): the last filled row of `REVIEW.md`'s review log.
Everything after it is in the next review, `review/2027-01-01`.

Review queue: the decisions and findings of 2027-01-01's commits, which belong to that review.
