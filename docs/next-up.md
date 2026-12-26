# Next up

The project's state on one page, read first by a fresh work session.
`/wrap-up` rewrites it at the end of each work session.

**Keep it current.** When an item here finishes (a decision made, a pull
request merged, a step built), update this page in the same step: remove or
move the item, renumber the list, and update "Last commit" and
"Uncommitted".

- **Date:** 2026-12-26 (Pacific)
- **Last commit:** `c9d0054`, the project review's wording fixes, then one
  commit of records, all on `main`. Uncommitted: nothing.
- **Milestone:** *Fetch*, milestone 3 (Joe, 2026-12-16).

## Done last

- **Joe's review of pull request #90** (the flight state) is done, and the pull
  request is closed. Its last change: a new flight no longer remembers the last
  motor stop (`82566d7`), so `disconnect()` never waits for "not flying" after an
  emergency stop.
- **The project review of everything since pull request #90** (2026-12-26, level
  high): 17 findings are fixed (`c9d0054`) and 8 are open. Each one is a comment
  on pull request #91.

## In progress

- **Joe's code review of pull request #91**, everything since pull request #90:
  open, not started, and none of its code has flown. Its packet is
  `drafts/review-packets/2026-12-26.md` (not in the repository).
- **Two of its open findings come first:** the final descent's time limit can
  stop the motors in the air, after a slide off a table, or in a rescue landing
  whose first down range reading is falsely low. The code that has flown has
  both gaps. Claude recommends one fix for both: a higher fresh distance during
  the final descent extends the time limit.
- **The tour still says "may be flying"**: its excerpts and glossary pop-ups come
  from an older commit. The wording changes when the tour moves to a newer one.
- **Two texts for Joe to edit** still say every decision is recorded in the ADRs:
  README.md, lines 23-27, and the footers of the tour's pages.

## Next three

1. Joe's review of pull request #91: answer questions and comments, starting with
   the two findings on the time limit, and fix on `main`. Then close it and add
   its row to `REVIEW.md`'s log. Opus, high. A change to the time limit is
   Crazyflie adapter code: Opus, Extra, then `/project-review`.
2. The next field-test session (`/field-session`), the first on the new safety
   rules and the flight state, so Failsafe low and Failsafe high come first
   (#212). Then the velocity cap's first flight: look at the speed on a take-off
   to 1 m and its landing. The pause at about 0.28 m will still be there (#217
   waits). Opus, high for `/debrief`.
3. #30: the `MoveTo` rule and the safety rules' names, with #210's wording and
   rename riding along. Read `docs/decision-backlog/030.md` first: it's the plan,
   with nothing left to settle. Then `/project-review`, and Failsafe low and high
   flown. Opus, Extra.

**Small, ready any time** (Sonnet, medium): finding 1 of pull request #84's simplicity review
(`drafts/2026-12-23-pr84-simplicity-review.md`, not in the repository).
`hover_test.py` owns the "hovered" and "touchdown confirmed" texts as
constants that `log_file_check.py` imports, and the landing is a `Landing`
enum, not a sentence. Joe decided (2026-12-23) that `read_hover_balance`
returns None when the log never shows the hover ending, with a test: a hover
log cut short by a stop request says "wait: can't check the hover". A TODO in
`_require_touchdown_confirmed` marks where the enum goes. Small too: the older
wording listed in pull request #90's review summary, part of it fixed in
`c9d0054`.

## Then, in order

4. #216: build ADR-0125's step 3 with ADR-0132's part (the tick step holds the
    flight state, and "battery low since" replaces the previous reading),
    then `/project-review`, and Hover, Failsafe low and Failsafe high
    flown. Before Fetch's first flight (Joe, 2026-12-20). Opus, Extra.
5. #218: build ADR-0128, ADR-0129 and ADR-0133, behaviors as pure decide
    functions and the tick logger, with #216, in its own pull request.
    Its open questions are settled. Read
    `docs/decision-backlog/218.md` first. Then `/project-review`. Before
    Fetch's first flight. Opus, Extra.
6. `/decide #217`, then build it: the climb's pause at the hand-over, and the
    landing. Read `docs/decision-backlog/217.md` first. Then
    `/project-review`. Opus, Extra.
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

## Explain-backs waiting

Each is in its packet in `drafts/review-packets/`: E75 and E76 in
`2026-12-26.md`, E65 and E69 in `2026-12-22.md`, E66 in `2026-12-18-pr-74.md`.

Joe answers by number, such as "E76: ...", in any work session. Claude grades
from `drafts/explain-back-notes.md`; don't open it first.

## Last reviewed

`0657caf`, pull request #54 and pull request #55, approved and closed
2026-12-14. The next code review covers everything after it. Since then, pull
request #74, pull request #82, pull request #83, pull request #84, pull
request #85, pull request #86 and pull request #90 were reviewed one at a time
(`REVIEW.md`'s log).

Review queue: 0 decisions, 0 findings waiting (`docs/review-queue.md`).
