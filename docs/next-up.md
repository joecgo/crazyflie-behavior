# Next up

The project's state on one page, read first by a fresh work session.
`/wrap-up` rewrites it at the end of each work session.

**Keep it current.** When an item here finishes (a decision made, a pull
request merged, a step built), update this page in the same step: remove or
move the item, renumber the list, and update "Last commit" and
"Uncommitted".

- **Date:** 2026-12-29 (Pacific)
- **Last commit:** `b96d1fb`, pull request #97's review, then the work log and this page, all
  on `main`. Uncommitted: nothing.
- **Milestone:** *Fetch*, milestone 3 (Joe, 2026-12-16).

## Done last

- **#218 is built** (`b514e7e`, 2026-12-28), and checked against the code before it: behaviors are
  pure decide functions, the decision loop lets one decide again after a refusal, and the
  tick logger writes a tick's messages. Recording format 8. 970 test functions, 32 fewer.
  Its project review found no bug, and its fixes are in (2026-12-29).
- **#216's plan has two more decisions** (Joe, 2026-12-28 and 2026-12-29): what both
  adapters answer the same way goes in `drone/connection_helpers.py`, and the adapters
  check no command's numbers, a tone's pitch included.
- **Pull requests #96 and #97 are closed** (2026-12-29): the decision loop's build, then what
  came out of its review. `Clamped`'s field is `move`, with recording format 9 (`77cb6e5`), and
  every `match` reads the fields from the object (`7f79162`, a coding-style rule).
- **#216's plan has three more** (Joe, 2026-12-29): the tick logger writes the flight end's
  lines, an interrupted behavior's line names its state, and the decision loop's result
  becomes `Decided` or `Raised`. It takes recording format 10.
- **Built since the last flight, not flown:** the safety rules as rule lists, the
  flight state, `MoveTo` (`ebbd4b9`) and the decision loop (`b514e7e`).
- **Known gap:** after a take-over, a falsely low very first down range reading above
  about 2.6 m can still stop the motors in the air (#23 covers taller spaces). The
  final descent's time limit can also still be too short when every recent down range
  reading is falsely low (Joe keeps it as it is).

## In progress

- **Pull request #98 waits for Joe's review**: every `match` reads the fields from the object
  (`7f79162`). No review packet, no explain-backs, and no project review.
- **The tour still says "may be flying"**: its excerpts and glossary pop-ups come
  from an older commit. The wording changes when the tour moves to a newer one.
- **Two texts for Joe to edit** still say every decision is recorded in the ADRs:
  README.md, lines 23-27, and the footers of the tour's pages.

## Next three

1. Joe reviews pull request #98. Then act on Joe's comments, close it, and add its row to
   `REVIEW.md`'s review log. Sonnet, medium.
2. The next field-test session (`/field-session`), the first on the new safety
   rules, the flight state, the `MoveTo` build and the decision loop, so Failsafe low
   and Failsafe high come first (#212). Then the velocity cap's first flight: look at the
   speed on a take-off to 1 m and its landing. The pause at about 0.28 m will
   still be there (#217 waits). Sonnet, medium, then Opus, high for `/debrief`.
3. #216: build `docs/decision-backlog/216.md`. Then `/project-review`, and Hover,
   Failsafe low and Failsafe high flown. Before Fetch's first flight (Joe,
   2026-12-20). Opus, Extra.

**Small, ready any time** (Sonnet, medium): the older wording listed in pull
request #90's review summary, part of it fixed in `c9d0054`.

## Then, in order

4. `/decide #217`, then build it: the climb's pause at the hand-over, and the
    landing. Read `docs/decision-backlog/217.md` first. Then
    `/project-review`. Opus, Extra.
5. `/decide #221`, then build what it changes: which of the base classes left
    after #216 go (`Behavior`, `TickStep`, `Clock` and `TuningGroup`). Each
    becomes a function, becomes a frozen dataclass of functions, or stays.
    Before the tour rebuild, since the tour shows some of them (Joe,
    2026-12-27). Opus, high.
6. Rebuild the project tour (`/project-tour`) once #217 is built, reviewed and
    flown, and #221 is settled with its changes in: the overview, chapters 1 to
    3 and the Flight Viewer, on a newer commit. Not earlier: #216
    changes the tick, the safety layer and the adapter's parts, and #217 changes
    the climb and the landing that chapter 1 shows. Opus, high.
7. `/decide #213`: Fetch's states in one `match` or a table of transitions,
    before its first state is written. Opus, high.
8. `/decide #205`: the launch button, before Fetch's first flight. Opus,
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

`8acedc4`, 2026-12-29 (pull request #97): the last row of `REVIEW.md`'s review log.
Pull request #98 covers what came after it, up to `b96d1fb`.

Review queue: empty (`docs/review-queue.md`).
