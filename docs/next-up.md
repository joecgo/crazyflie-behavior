# Next up

The project's state on one page, read first by a fresh work session.
`/wrap-up` rewrites it at the end of each work session.

**Keep it current.** When an item here finishes (a decision made, a pull
request merged, a step built), update this page in the same step: remove or
move the item, renumber "Next three", and update "Last commit" and
"Uncommitted".

- **Date:** 2026-12-20 (Pacific)
- **Last commit:** this page's own, on `decide-0124-rule-lists` (stacked on
  pull request #74's branch, pushed, no pull request yet). Nothing uncommitted.
- **Milestone:** *Fetch*, milestone 3 (Joe, 2026-12-16).

## Done last

- **ADR-0126** (2026-12-20, pull request #74): the firmware's velocity cap,
  0.5 m/s on each axis, is written at connect and limits a move's speed.
  ADR-0123's curve math, its tests and the acceleration limit are removed.
  Not flown yet.
- **The stall at the hand-over explained**, from seven recorded flights of
  2026-12-15. Joe chose the fix: backlog #217.
- **ADR-0124 and ADR-0125 decided** (2026-12-19), neither built.

## In progress

- **Pull request #74** (a draft): the velocity cap's four commits,
  `91e5e2d..ae24dc4`, have had no project review. Packet:
  `drafts/review-packets/2026-12-18-pr-74.md`.

## Next three

1. `/project-review` of `91e5e2d..ae24dc4` on pull request #74: it changes
   the Crazyflie adapter and went up before its review. Opus, Extra.
2. #217: the climb above 0.15 m with velocity setpoints, starting with
   `/decide #217` for its ADR. Before the next field-test session. Opus,
   Extra. ADR-0125 rewrites the same climb, so settle which comes first.
3. #212, building ADR-0124: the safety layer's rule lists and the shared
   check. Opus, Extra.

Then #215 (ADR-0125's steps 1 and 2), #30 (the `MoveTo` rule, with ADR-0126's formula), and #205, the launch
button, which needs Joe's design decisions first (`/decide`).

The next field-test session flies the velocity cap for the first time: look
at the speed on a take-off to 1 m and its landing, and fly it apart from #217
if possible. Joe's converter run on the recordings (ADR-0121) also waits:
those of 2026-12-15 are still format version 2.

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
