# Next up

The project's state on one page, read first by a fresh work session.
`/wrap-up` rewrites it at the end of each work session.

**Keep it current.** When an item here finishes (a decision made, a pull
request merged, a step built), update this page in the same step: remove or
move the item, renumber the list, and update "Last commit" and
"Uncommitted".

- **Date:** 2026-12-27 (Pacific)
- **Last commit:** `3cbfca9`, docstrings corrected after pull request #93, then
  the records, all on `main`. Uncommitted: nothing.
- **Milestone:** *Fetch*, milestone 3 (Joe, 2026-12-16).

## Done last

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
- **#30 no longer waits for #212's flights** (`4791b5a`, Joe).

## In progress

- **Three of pull request #93's findings are still open**, in its comments: the
  accepted 8.67 s of motors running on the floor can be 15.3 s after one falsely
  high first reading of 4 m, two glossary rows hold the same list of tuning
  groups, and a landing test compares meters with seconds.
- **The tour still says "may be flying"**: its excerpts and glossary pop-ups come
  from an older commit. The wording changes when the tour moves to a newer one.
- **Two texts for Joe to edit** still say every decision is recorded in the ADRs:
  README.md, lines 23-27, and the footers of the tour's pages.

## Next three

1. #30: the `MoveTo` rule and the safety rules' names, with #210's wording and
   rename riding along. Read `docs/decision-backlog/030.md` first: it's the plan,
   with nothing left to settle. It doesn't wait for #212's flights (Joe,
   2026-12-27). Then `/project-review`. Opus, Extra.
2. The next field-test session (`/field-session`), the first on the new safety
   rules, the flight state and #30, so Failsafe low and Failsafe high come first,
   for #212 and #30 together. Then the velocity cap's first flight: look at the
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

## Explain-backs waiting

None. New ones come in the next review packet, in `drafts/review-packets/`.

Joe answers by number, such as "E76: ...", in any work session. Claude grades
from `drafts/explain-back-notes.md`; don't open it first.

## Last reviewed

`0657caf`, pull request #54 and pull request #55, approved and closed
2026-12-14. The next code review covers everything after it. Since then, pull
request #74, pull request #82, pull request #83, pull request #84, pull
request #85, pull request #86, pull request #90, pull request #91, pull request
#92 and pull request #93 were reviewed one at a time (`REVIEW.md`'s log).

Review queue: 1 decision, 1 finding waiting (`docs/review-queue.md`).
