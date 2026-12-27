# Next up

The project's state on one page, read first by a fresh work session.
`/wrap-up` rewrites it at the end of each work session.

**Keep it current.** When an item here finishes (a decision made, a pull
request merged, a step built), update this page in the same step: remove or
move the item, renumber the list, and update "Last commit" and
"Uncommitted".

- **Date:** 2026-12-27 (Pacific)
- **Last commit:** `86bcd87`, the findings settled before the `MoveTo` build's
  review, then this page, on `main`. Uncommitted: the review queue, *Drone
  interface* in the glossary, and `judge_run` renamed to `report_run_result`.
- **Milestone:** *Fetch*, milestone 3 (Joe, 2026-12-16).

## Done last

- **#30 is built** (`ebbd4b9`, 2026-12-27): `MoveTo`, the safety rules' names,
  the three verdict types, recording format 7, and the take-off and landing phase
  in the flight state. A move is refused during the whole take-off and landing
  (Joe). Tests pass and each new one is proven by bug planting
  (`drafts/030-plants/plants.py`). Eight older tests it made unnecessary are gone.
  #210 is closed: the name stays. Not flown. Its project review found nothing
  that stands in the way of the Failsafe flights, and its fixes are in.
- **Pull request #93 is closed**, approved by Joe with no comments. The
  docstrings its project review found wrong are corrected (`3cbfca9`). The final
  descent's time limit stays as it is (Joe): it can still be too short when every
  recent down range reading is falsely low.
- **Pull request #92 is closed**, and its fixes are committed after a project
  review (high, with the fresh-context read). None of it has flown.
- **After a take-over, a first reading above 2.0 m counts at once** (`d63ede3`),
  so the final descent's time limit covers it. Known gap: a falsely low very
  first reading above about 2.6 m can still stop the motors in the air (#23
  covers taller spaces).
- **Recording format 6** (`15671fd`): `FlightState`'s field is
  `current_highest_down_distance`. A golden file is never edited in place, even
  before a recording uses its version (Joe).
- **The review tiers are gone** from `REVIEW.md` (`a2dbeb8`).
- **The log file check waits on a hover cut short** (`8524d3e`, finding 1 of pull
  request #84's simplicity review). It also shares the log lines' texts with the
  modules that log them, and the landing is a `Landing` enum.

## In progress

- **#216 is decided** (Joe, 2026-12-27), but its plan isn't in the docs yet: it's
  in `drafts/216-plan.md`. It goes in once the `MoveTo` build's pull request is closed (Joe).
- **A landing asked for in the middle of a move will hover for 1 s first** (Joe,
  2026-12-27), so it doesn't slide sideways into the final descent. It's in
  `drafts/216-plan.md` and built with #216.
- **The tour still says "may be flying"**: its excerpts and glossary pop-ups come
  from an older commit. The wording changes when the tour moves to a newer one.
- **Two texts for Joe to edit** still say every decision is recorded in the ADRs:
  README.md, lines 23-27, and the footers of the tour's pages.

## Next three

1. Pull request #94, the `MoveTo` build, open for Joe to read. Its project
   review is done, and none of its open findings stands in the way of the
   Failsafe flights. Once it's closed, copy #216's plan into the docs,
   following `drafts/216-record-edits.md` (docs only, no build; it also changes
   this page's order: #218 is built before #216). Opus, high.
2. The next field-test session (`/field-session`), the first on the new safety
   rules, the flight state and the `MoveTo` build, so Failsafe low and Failsafe
   high come first (#212). Then the velocity cap's first flight: look at the
   speed on a take-off to 1 m and its landing. The pause at about 0.28 m will
   still be there (#217 waits). Opus, high for `/debrief`.
3. #216: build ADR-0125's step 3 with ADR-0132's part (the tick step holds the
   flight state, and "battery low since" replaces the previous reading), then
   `/project-review`, and Hover, Failsafe low and Failsafe high flown. Before
   Fetch's first flight (Joe, 2026-12-20). Opus, Extra.

**Small, ready any time** (Sonnet, medium): the older wording listed in pull
request #90's review summary, part of it fixed in `c9d0054`.

## Then, in order

4. #218: build ADR-0128, ADR-0129 and ADR-0133, behaviors as pure decide
    functions and the tick logger, with #216, in its own pull request.
    Its open questions are settled. Read
    `docs/decision-backlog/218.md` first. Then `/project-review`. Before
    Fetch's first flight. Opus, Extra.
5. `/decide #217`, then build it: the climb's pause at the hand-over, and the
    landing. Read `docs/decision-backlog/217.md` first. Then
    `/project-review`. Opus, Extra.
6. `/decide` item 221 of #216's plan, then build what it changes: which of the base classes left
    after #216 go (`Behavior`, `TickStep`, `Clock` and `TuningGroup`). Each
    becomes a function, becomes a frozen dataclass of functions, or stays.
    Before the tour rebuild, since the tour shows some of them (Joe,
    2026-12-27). Its backlog row comes with #216's plan; until then it's in
    `drafts/216-record-edits.md`. Opus, high.
7. Rebuild the project tour (`/project-tour`) once #217 is built, reviewed and
    flown, and item 221 is settled with its changes in: the overview, chapters 1 to
    3 and the Flight Viewer, on a newer commit. Not earlier: #218 and #216
    change the tick, the safety layer and the adapter's parts, and #217 changes
    the climb and the landing that chapter 1 shows. Opus, high.
8. `/decide #213`: Fetch's states in one `match` or a table of transitions,
    before its first state is written. Opus, high.
9. `/decide #205`: the launch button, before Fetch's first flight. Opus,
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

`0657caf`, pull request #54 and pull request #55, approved and closed
2026-12-14. The next code review covers everything after it. Since then, pull
request #74, pull request #82, pull request #83, pull request #84, pull
request #85, pull request #86, pull request #90, pull request #91, pull request
#92 and pull request #93 were reviewed one at a time (`REVIEW.md`'s log).

Review queue: 2 findings, both settled
(`docs/review-queue.md`).
