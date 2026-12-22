# Next up

The project's state on one page, read first by a fresh work session.
`/wrap-up` rewrites it at the end of each work session.

**Keep it current.** When an item here finishes (a decision made, a pull
request merged, a step built), update this page in the same step: remove or
move the item, renumber the list, and update "Last commit" and
"Uncommitted".

- **Date:** 2026-12-21 (Pacific)
- **Last commit:** the work log and this page, on `main`, after the converted
  recordings and #217's notes. No pull request is open.
- **Uncommitted:** nothing.
- **Milestone:** *Fetch*, milestone 3 (Joe, 2026-12-16).

## Done last

- **The version 2 recordings are converted to version 3** (2026-12-21,
  ADR-0121): all 39, from 2026-12-11 to 2026-12-15, mock runs included. Only
  the first recording, of 2026-11-26, stays at version 1.
- **Pull request #83** merged into `main` (2026-12-21, approved by Joe):
  ADR-0125 and ADR-0128, decisions only, neither built.
- **Pull request #82** reviewed by Joe and closed (2026-12-21). ADR-0124's
  decision and the reworded Q-62 are on `main` (`68482ac`).
- **Pull request #81** merged into `main` (`426ff0e`, 2026-12-21, approved by
  Joe): one assignment per line in 16 places.
- **ADR-0126** (2026-12-20, on `main`): the firmware's velocity cap,
  0.5 m/s on each axis, is written at connect and limits a move's speed.
  ADR-0123's curve math, its tests and the acceleration limit are removed.
  Not flown yet.
- **The pause at the hand-over: Joe chose to wait** (2026-12-21) until #215
  and #216 are built. He wants the landing changed too: quickly through the
  bad-flow zone, with no setpoint mode change on the way in. That reopens
  ADR-0073. The options are in `docs/decision-backlog/217.md`.
- **ADR-0124 and ADR-0125 decided** (2026-12-19), neither built.

## In progress

Nothing: no branch or pull request is under way.

## Next three

1. #212: build ADR-0124, the safety layer's rule lists and the shared check,
   then `/project-review`, and Failsafe low and Failsafe high flown again.
   Opus, Extra.
2. The next field-test session (`/field-session`): the velocity cap's first
   flight. Look at the speed on a take-off to 1 m and its landing. The pause
   at about 0.28 m will still be there (#217 waits). Opus, high for
   `/debrief`.
3. #215: build ADR-0125's steps 1 and 2, then `/project-review`; Failsafe low
    and high flown in #212's session. Opus, Extra.

## Then, in order

4. `/decide #214`: should a recording name the broken rule? Before #30
    changes the recording format. Opus, high.
5. #30: the `MoveTo` rule with ADR-0126's formula, with #210's wording and
    rename riding along. Opus, Extra.
6. #216: build ADR-0125's step 3, with #209 riding along (the hover test and
    failsafe test to one frozen object per state), then `/project-review`,
    and Hover, Failsafe low and Failsafe high flown. Before Fetch's first
    flight (Joe, 2026-12-20). Opus, Extra.
7. #218: build ADR-0128, behaviors as pure decide functions, with #209 and
    #216, in its own pull request. Read `docs/decision-backlog/218.md` first.
    Then `/project-review`. Before Fetch's first flight. Opus, Extra.
8. `/decide #217`, then build it: the climb's pause at the hand-over, and the
    landing. Read `docs/decision-backlog/217.md` first. Then
    `/project-review`. Opus, Extra.
9. `/decide #213`: Fetch's states in one `match` or a table of transitions,
    before its first state is written. Opus, high.
10. `/decide #205`: the launch button, before Fetch's first flight. Opus,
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
