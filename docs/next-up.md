# Next up

The project's state on one page, read first by a fresh work session.
`/wrap-up` rewrites it at the end of each work session.

**Keep it current.** When an item here finishes (a decision made, a pull
request merged, a step built), update this page in the same step: remove or
move the item, renumber the list, and update "Last commit" and
"Uncommitted".

- **Date:** 2027-01-02 (Pacific)
- **Last commit:** `main` merged into `build-221-no-base-classes`, the no-base-class build's branch (pull request #104),
  pushed. `main` holds pull request #105 and its records. Uncommitted: nothing.
- **Milestone:** *Fetch*, milestone 3 (Joe, 2026-12-16).

## Done last

- **#221, the no-base-class build, is done** (2027-01-01), on its branch: no class of the project is a base class, the
  Crazyflie adapter's waits are plain loops, and five classes that tied things together are apart. Read its plan with
  `git show a33cffd:docs/decision-backlog/221.md`. Joe added the five classes while it was built. 25 tests that caught
  nothing of their own went. All tests pass, and random simulated flights send the drone the same calls as on `main`.
- **Its project review found no bug that would change a flight**, and ten findings (`docs/review-queue.md`). Joe had 6 to
  10 fixed and left 1 to 5: no test notices a program that loses its exit code, or a failsafe program that doesn't
  start; the crashed and tumbled flags could be swapped; the rule against behaviors that remember misses some forms; and
  a flight end can be recorded twice on the sim clock.
- **#217 is built** (2027-01-01), reviewed and committed: a climb without the pause, and a landing that
  drifts less. Read its plan with `git show 525a1ca:docs/decision-backlog/217.md`. Joe dropped the plan's step 3, the
  test double. All tests pass, each new one is proven by bug planting, and the mock runs of Hover, both failsafe tests
  and the rescue landing pass. The recording format is version 13.
- **Every landing approach now brakes for its first 0.5 s**, also without flow (Joe, 2027-01-01). The plan's decision 5
  braked only in the middle of a move, which our code had to guess, and the guess was often wrong.
- **The findings of its two project reviews are fixed** (2027-01-01, `docs/review-queue.md`), the second one's
  fresh-context read included. A third one, of the braking and a move's average speed, found no important issues.
- **Pull requests #101 and #102 are reviewed and closed**, not merged (Joe, 2027-01-01). Out of them came simpler
  safety rules and plain commands, `add_movement` taking a take-off too, and tests that use only public names.
  Pull request #102's project review found no bug. Its eight wording findings are fixed, and four stay.
- **Pull request #103 is reviewed and closed, and #105, its changes, is merged** (Joe, 2027-01-02): clearer names and
  docstrings. Its five explain-backs are closed. New in the backlog: #223 and #224. In a model, 0.5 s of braking
  stops up to about 1.1 m/s, twice the velocity cap, if the speed estimate is right. Without flow, the estimate's
  error decides.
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

- **The no-base-class build goes into `main` with pull request #104, which Joe reviews and merges** (Joe, 2027-01-01).
  It holds every finding and decision. The changes from pull request #103's review, merged with pull request #105
  (2027-01-02), are in its branch too.
- **The tour still says "may be flying"**: its excerpts and glossary pop-ups come
  from an older commit. The wording changes when the tour moves to a newer one.
- **Where pull request #104 stood on 2027-01-02** (`0256501`): open, with no comment of Joe's own on it. GitHub's checks
  passed, and it had no conflicts with `main`. That morning's review in Duet changed one name, `_count_reading` to
  `_wait_to_clear_the_floor` in `forged_low_battery.py`. Its findings are in the review queue on that branch.
- **Two texts for Joe to edit** still say every decision is recorded in the ADRs:
  README.md, lines 23-27, and the footers of the tour's pages.

## Next three
**Start here while pull request #104 is open:** Joe finishes reviewing it, and it's merged. It already holds the
build in item 1, and its branch has the list of what comes next.

1. Build #221: no class of the project is a base class, and the Crazyflie adapter's waits become plain
   loops. Read `docs/decision-backlog/221.md` first. Then `/project-review`.
   Before the flights (Joe, 2027-01-01) and the tour rebuild, since the tour shows some of
   these classes (Joe, 2026-12-27). Opus, high, and Extra for the tick loop and the adapter.
   Still to decide (`/decide #221`), and not in that plan: six more candidates that aren't base classes (Joe,
   2026-12-30): `FakeDrone`, `ForgedLowBattery`, `LogBlocks` (after the next field tests), `CrazyflieCommands`,
   `DroneInterface.emergency_stop` and `TickLogger` (low priority). They're sections 5 to 10 of
   `drafts/221-choices.md` (not in the repository).
2. The next field-test session (`/field-session`), after #221 (Joe, 2027-01-01). Before
   the first flight, restart the laptop, keep PyCharm closed, and fly about 20 mock hovers to
   compare with 5 failsafe endings in 98: a freeze stops the tick loop too. Hover first, then
   Failsafe low and Failsafe high (#212). Then a take-off to 1 m and its landing, to look at the
   speed under the velocity cap. Before Fetch's first flight (Joe, 2026-12-20). Sonnet, medium,
   then Opus, high for `/debrief`.
   **All of this flies for the first time together:** the safety rules, the flight state, the
   `MoveTo` build, the decision loop, the climb and landing build, the velocity cap,
   the new climb and landing, and the no-base-class build. So a problem in the air will be harder to trace to one change.
   **One stop request in the air** on one of these flights, from the console: how it reaches a flying drone
   changed.
   **The new climb flies at 0.5 m first:** if the program hangs or the link is lost in the climb, the drone goes on up
   for about 2 s before its motors cut, to about 1.1 m then, and 1.6 m on a take-off to 1 m. From the recordings, look at:
   the slowest climb speed between 0.2 m and 2 cm below the height (model: 0.06 m/s, in the last centimeters only; if it
   stops earlier, change `climb_braking_distance` first); how far it goes past the height, and the time to within 5 cm
   (model: 0.7 s from 0.15 m, 1.1 s before); the sideways speed at 0.15 m on the way down (0.06 to 0.24 m/s before) and
   the drift from there; and how close the velocity uncertainty comes to its limit on the way down (89% at most on
   2026-12-15).
3. Rebuild the project tour (`/project-tour`) once the new climb and landing are
   flown, and the no-base-class build is in `main`: the overview, chapters 1 to
   3 and the Flight Viewer, on a newer commit. Not earlier: chapter 1 shows
   the old climb and landing. Opus, high.

**Small, ready any time** (Sonnet, medium): the older wording listed in pull
request #90's review summary, part of it fixed in `c9d0054`.

**Small, once pull request #104 is merged** (Opus, high, with a project review, since it changes a safety rule): #225,
the shortest hover goes, and the shortest move's tuning value moves to the safety group.

## Then, in order

4. `/decide #213`: Fetch's states in one `match` or a table of transitions,
   before its first state is written. Opus, high.
5. `/decide #205`: the launch button, before Fetch's first flight. Opus,
    high.
6. Fly a landing in the middle of a move at 0.5 m (#224), in Fetch's next flight test, after the refactor's
    regression flights (#212) (Joe, 2027-01-02). It needs a program that flies a move first. It shows how much
    sideways speed is left after 0.5 s of braking.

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

`dc795c4`, 2027-01-02 (pull request #105, merged): the last filled row of `REVIEW.md`'s review log.

Review queue: empty. No explain-backs are waiting: E101 to E105 are closed (Joe, 2027-01-02).
