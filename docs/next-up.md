# Next up

The project's state on one page, read first by a fresh work session.
`/wrap-up` rewrites it at the end of each work session.

**Keep it current.** When an item here finishes (a decision made, a pull
request merged, a step built), update this page in the same step: remove or
move the item, renumber "Next three", and update "Last commit" and
"Uncommitted".

- **Date:** 2026-12-16 (Pacific)
- **Last commit:** `21c1667`, the merge of pull request #70 (the tour pinned to
  `f12d189`). Nothing uncommitted.
- **Milestone:** *Fetch*, milestone 3 (Joe, 2026-12-16). *Airworthy* was
  reached 2026-12-15 (`docs/worklog.md`).

## Done last

- **Airworthy done** (2026-12-16): pull request #69 deferred
  `ARCHITECTURE.md` section 7's two unbuilt rows to milestone 3, marked
  references to closed backlog rows "(closed)", amended ADR-0079 and
  replaced the connect tests' `reset_mock()` calls with marks (ADR-0107).
  Goal 2 checked and counted met, with rules as guidelines.
- **The tour** pinned to `f12d189` and brought up to date (pull request #70).

## In progress

Nothing.

## Next three

1. Joe runs the version 2 converter on the recordings folder and its mock
   runs (ADR-0121):
   `.venv\Scripts\python tools\convert_recordings_v2_to_v3.py recordings recordings\mock-runs`.
   The Nov 26 recording is format version 1, so it's left as it is and the
   run ends with status 1 for it.
2. #30, building ADR-0123: move-to mode's speed envelope, which Fetch's
   flight to a point needs. C8 is built (ADR-0122, 2026-12-17).
3. #205, the launch button: a person confirms each take-off is clear, before
   Fetch's first flight.

Item 3 needs Joe's design decisions first (`/decide`).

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
