# Next up

The project's state on one page, read first by a fresh work session.
`/wrap-up` rewrites it at the end of each work session.

**Keep it current.** When an item here finishes (a decision made, a pull
request merged, a step built), update this page in the same step: remove or
move the item, renumber the list, and update "Last commit" and
"Uncommitted".

- **Date:** 2027-01-01 (Pacific)
- **Last commit:** `a0725d8` Records: pull request #102 is reviewed, pushed to `origin/main`. Then #217's
  plan and this wrap-up's records, in commits of their own. Uncommitted: nothing.
- **Milestone:** *Fetch*, milestone 3 (Joe, 2026-12-16).

## Done last

- **#217 is decided** (Joe, 2027-01-01): a climb without the pause, and a landing that drifts less. Its plan is
  `docs/decision-backlog/217.md`. Nothing is built.
- **Pull requests #101 and #102 are reviewed and closed**, not merged (Joe, 2027-01-01). Out of them came simpler
  safety rules and plain commands, `add_movement` taking a take-off too, and tests that use only public names.
  Pull request #102's project review found no bug. Its eight wording findings are fixed, and four stay.
- **The flights wait until after #217 and #221** (Joe, 2027-01-01).
- **Built since the last flight, not flown:** the safety rules as rule lists, the flight state, `MoveTo`
  (`ebbd4b9`), the decision loop (`b514e7e`), and behaviors and the failsafe landing that ask for each step of a
  climb and a landing (`e8f2482`, then everything from `4e7b1f4` on).
- **Known gap:** after a take-over, a falsely low very first down range reading above about 2.6 m can still stop
  the motors in the air (#23 covers taller spaces). The final descent's time limit can also still be too short
  when every recent down range reading is falsely low (Joe keeps it as it is).
- **The laptop froze for 5 to 7 s several times** (2026-12-31), very likely because of PyCharm. Mock hovers ended by
  the failsafe: 5 of 98, then 0 of 60 with PyCharm closed after a restart.

## In progress

- **The tour still says "may be flying"**: its excerpts and glossary pop-ups come
  from an older commit. The wording changes when the tour moves to a newer one.
- **Two texts for Joe to edit** still say every decision is recorded in the ADRs:
  README.md, lines 23-27, and the footers of the tour's pages.

## Next three

1. Build #217 from its plan, `docs/decision-backlog/217.md`, in a fresh session. Joe has to say go first ("dont build 217
   yet", 2027-01-01), and OK three things in the plan: the test list, the glossary changes, and the choices under "For Joe
   to confirm". One of those is a new "never" line in ARCHITECTURE.md, section 6. First in the order since #221 and the
   flights wait for it. Opus, Extra. Then `/project-review` in another fresh session.
2. `/decide #221`, then build what it changes: which of the base classes left
   go (`Behavior`, `TickStep`, `Clock` and `TuningGroup`). Each
   becomes a function, becomes a frozen dataclass of functions, or stays.
   Before the flights (Joe, 2027-01-01) and the tour rebuild, since the tour shows some of
   them (Joe, 2026-12-27). With them, six more candidates that aren't base classes (Joe,
   2026-12-30): `FakeDrone`, `ForgedLowBattery`, `LogBlocks`, `CrazyflieCommands` (with #217
   or right after), `DroneInterface.emergency_stop` and `TickLogger` (low priority). The
   choices are prepared in `drafts/221-choices.md` (not in the repository). Opus, high.
3. The next field-test session (`/field-session`), after #217 and #221 (Joe, 2027-01-01). Before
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

**Small, ready any time** (Sonnet, medium): the older wording listed in pull
request #90's review summary, part of it fixed in `c9d0054`.

## Then, in order

4. Rebuild the project tour (`/project-tour`) once #217 is built, reviewed and
    flown, and #221 is settled with its changes in: the overview, chapters 1 to
    3 and the Flight Viewer, on a newer commit. Not earlier: #217 changes
    the climb and the landing that chapter 1 shows. Opus, high.
5. `/decide #213`: Fetch's states in one `match` or a table of transitions,
    before its first state is written. Opus, high.
6. `/decide #205`: the launch button, before Fetch's first flight. Opus,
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

`a09c7db`, 2027-01-01 (pull request #102): the last filled row of `REVIEW.md`'s review log.
Everything after it goes to the next review: the new flight order and the fixes of that pull
request's findings, and #217's plan, so far.

Review queue: its first paragraph says which entries were read in pull request #102. #217's decisions, #58's and
explain-back E101 are new.
