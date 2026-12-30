# Next up

The project's state on one page, read first by a fresh work session.
`/wrap-up` rewrites it at the end of each work session.

**Keep it current.** When an item here finishes (a decision made, a pull
request merged, a step built), update this page in the same step: remove or
move the item, renumber the list, and update "Last commit" and
"Uncommitted".

- **Date:** 2026-12-29 (Pacific)
- **Last commit:** `e8f2482`, the climb and landing build, then the records, all on `main`.
  Uncommitted: nothing.
- **Milestone:** *Fetch*, milestone 3 (Joe, 2026-12-16).

## Done last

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
  flight state, `MoveTo` (`ebbd4b9`), the decision loop (`b514e7e`) and #216 (`e8f2482`).
- **Known gap:** after a take-over, a falsely low very first down range reading above
  about 2.6 m can still stop the motors in the air (#23 covers taller spaces). The
  final descent's time limit can also still be too short when every recent down range
  reading is falsely low (Joe keeps it as it is).

## In progress

- **The tour still says "may be flying"**: its excerpts and glossary pop-ups come
  from an older commit. The wording changes when the tour moves to a newer one.
- **Two texts for Joe to edit** still say every decision is recorded in the ADRs:
  README.md, lines 23-27, and the footers of the tour's pages.

## Next three

1. The review pull request of the climb and landing build (`e8f2482`), for Joe to read:
   `/review-packet`, then the pull request, once Joe says so. Its project review is done,
   with nothing left open. Before the flights, since it changes the safety layer, the
   Crazyflie adapter and the tick loop. Sonnet, medium.
2. The next field-test session (`/field-session`): Hover first, then Failsafe low and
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
    2026-12-27). The choices are prepared in `drafts/221-choices.md` (not in
    the repository). Opus, high.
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

`b96d1fb`, 2026-12-29 (pull request #98): the last row of `REVIEW.md`'s review log.
The next code review covers everything after it: the climb and landing build (`e8f2482`).

Review queue: that build's decisions, its project review and the finding it fixed
(`docs/review-queue.md`).
