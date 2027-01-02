# Next up

The project's state on one page, read first by a fresh work session.
`/wrap-up` rewrites it at the end of each work session.

**Keep it current.** When an item here finishes (a decision made, a pull
request merged, a step built), update this page in the same step: remove or
move the item, renumber the list, and update "Last commit" and
"Uncommitted".

- **Date:** 2027-01-02 (Pacific)
- **Last commit:** pull request #105, merged into `main`.
- **Milestone:** *Fetch*, milestone 3 (Joe, 2026-12-16).

## Done last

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

- **Pull request #104 is open** (#221's build): it conflicts with `main` in `safety/limits.py`, since pull request #105
  changed the comment on `move_max_average_speed`, and in this page and the backlog.
- **The tour still says "may be flying"**: its excerpts and glossary pop-ups come
  from an older commit. The wording changes when the tour moves to a newer one.
- **Two texts for Joe to edit** still say every decision is recorded in the ADRs:
  README.md, lines 23-27, and the footers of the tour's pages.

## Next three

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
   the new climb and landing, and #221's changes. So a problem in the air will be harder to trace to one change.
   **The new climb flies at 0.5 m first:** if the program hangs or the link is lost in the climb, the drone goes on up
   for about 2 s before its motors cut, to about 1.1 m then, and 1.6 m on a take-off to 1 m. From the recordings, look at:
   the slowest climb speed between 0.2 m and 2 cm below the height (model: 0.06 m/s, in the last centimeters only; if it
   stops earlier, change `climb_braking_distance` first); how far it goes past the height, and the time to within 5 cm
   (model: 0.7 s from 0.15 m, 1.1 s before); the sideways speed at 0.15 m on the way down (0.06 to 0.24 m/s before) and
   the drift from there; and how close the velocity uncertainty comes to its limit on the way down (89% at most on
   2026-12-15).
3. Rebuild the project tour (`/project-tour`) once the new climb and landing are
   flown, and #221 is built: the overview, chapters 1 to
   3 and the Flight Viewer, on a newer commit. Not earlier: chapter 1 shows
   the old climb and landing. Opus, high.

**Small, ready any time** (Sonnet, medium): the older wording listed in pull
request #90's review summary, part of it fixed in `c9d0054`.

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
