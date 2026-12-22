# Next up

The project's state on one page, read first by a fresh work session.
`/wrap-up` rewrites it at the end of each work session.

**Keep it current.** When an item here finishes (a decision made, a pull
request merged, a step built), update this page in the same step: remove or
move the item, renumber the list, and update "Last commit" and
"Uncommitted".

- **Date:** 2026-12-21 (Pacific)
- **Last commit:** on `main`, `68482ac` (pull request #82's commits, pushed).
  On `decide-0124-rule-lists`: ADR-0125, ADR-0128 and their records.
- **Milestone:** *Fetch*, milestone 3 (Joe, 2026-12-16).

## Done last

- **Pull request #82** reviewed by Joe and closed (2026-12-21). ADR-0124's
  decision and the reworded Q-62 are on `main` (`68482ac`).
- **Pull request #81** merged into `main` (`426ff0e`, 2026-12-21, approved by
  Joe): one assignment per line in 16 places.
- **ADR-0126** (2026-12-20, on `main`): the firmware's velocity cap,
  0.5 m/s on each axis, is written at connect and limits a move's speed.
  ADR-0123's curve math, its tests and the acceleration limit are removed.
  Not flown yet.
- **The stall at the hand-over explained**, from seven recorded flights of
  2026-12-15. Joe chose the fix: backlog #217, expanded in `6825f51`.
- **ADR-0124 and ADR-0125 decided** (2026-12-19), neither built.

## In progress

- **ADR-0128 decided** (2026-12-21), not built, on
  `decide-0124-rule-lists`: a behavior is a pure decide function. Read
  `docs/decision-backlog/218.md` before building it. Backlog
  #218: its own pull request, after #212 is built.
- **`decide-0124-rule-lists`**: ADR-0125, ADR-0128 and backlog #217, none
  reviewed.

## Next three

1. Joe's review of the pull request for ADR-0125 and ADR-0128, from
   `decide-0124-rule-lists` into `main`. Decisions only, no code. Once it's
   merged, delete the branch. Opus, high.
2. `/decide #217`: the climb above 0.15 m with velocity setpoints, its ADR
   amending ADR-0048. Settle first whether it comes before or after #215,
   which rewrites the same climb. Opus, Extra.
3. Build #217, then `/project-review` (it changes the Crazyflie adapter) and
   Joe's code review before the field-test session. Opus, Extra.

## Then, in order

4. Joe's converter run on the recordings of 2026-12-15, still format version
   2 (ADR-0121).
5. The next field-test session (`/field-session`): the velocity cap's first
   flight. Look at the speed on a take-off to 1 m and its landing, flown
   apart from #217 if possible. Opus, high for `/debrief`.
6. #212: build ADR-0124, the safety layer's rule lists and the shared check,
   then `/project-review`, and Failsafe low and Failsafe high flown again.
   Opus, Extra.
7. #215: build ADR-0125's steps 1 and 2 (earlier if step 2 puts it before
    #217), then `/project-review`; Failsafe low and high flown in #212's
    session. Opus, Extra.
8. `/decide #214`: should a recording name the broken rule? Before #30
    changes the recording format. Opus, high.
9. #30: the `MoveTo` rule with ADR-0126's formula, with #210's wording and
    rename riding along. Opus, Extra.
10. #216: build ADR-0125's step 3, with #209 riding along (the hover test and
    failsafe test to one frozen object per state), then `/project-review`,
    and Hover, Failsafe low and Failsafe high flown. Before Fetch's first
    flight (Joe, 2026-12-20). Opus, Extra.
11. `/decide #213`: Fetch's states in one `match` or a table of transitions,
    before its first state is written. Opus, high.
12. `/decide #205`: the launch button, before Fetch's first flight. Opus,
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
2026-12-14. The next code review covers everything after it.

Review queue: see `docs/review-queue.md`.
