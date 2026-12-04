# Next up

The project's state on one page, read first by a fresh work session.
`/wrap-up` rewrites it at the end of each work session.

**Keep it current.** When an item here finishes (a decision made, a pull
request merged, a step built), update this page in the same step: remove or
move the item, renumber "Next three", and update "Last commit" and
"Uncommitted".

- **Date:** 2026-12-04 (Pacific)
- **Last commit:** the records commit that sets Airworthy's tour at the
  overview and chapters 1 and 2. All pushed. Uncommitted: nothing.
- **The tour:** chapter 2 (the safety layer) is left for Airworthy, proposed
  after ADR-0101's build; chapter 3 (the tick) is in the next milestone.

## Done last

- **ADR-0101** (2026-12-04): the take-off rule refuses a velocity estimate
  that is missing, stale or not finite, with or without flow. Built, with a
  project review at high with `fresh` (8 findings, all fixed).
- **ADR-0102 and ADR-0103** (2026-12-03, evening): `connect()` raises while a
  link is open; a hover is a relative zero `go_to`. Built, with Joe's PR 32
  comment (`bitfield` is now `status_flags`), a project review at high with
  `fresh` (5 findings: 4 fixed, 1 left), M-329, M-330 and Q-58.
- **PR 31's review** (2026-12-03): its fixes built and pushed (`162dfd3` to
  `1c2feab`; ADR-0099, ADR-0100, ADR-0101), every comment answered, the pull
  request closed unmerged.
- A coding-style rule: no global data.
- Mistakes M-311 to M-328.

## In progress

- The time rule stays broken in `_update_initial_climb`, `_update_landing`,
  the take-off block's stop check and the mock adapter's update until #177 is
  built.
- `drafts/tour-fixes/`, `drafts/tour-overview-handoff.md`,
  `drafts/pr31-fixes-handoff.md` and `drafts/pr31-replies.md` are done and can
  go.
- The tour: the lambda note's title still names only the drone's lambda, which
  Joe left out (M-304). Chapter 1's old private preview
  (https://claude.ai/artifact/XWPWS3fCf52696zXq6ZkJp) is behind; republish it
  only if Joe asks.

## Next three

1. #177, the snapshot revision: its options with `/decide`, before any code
   (notes in `docs/decision-backlog/177.md`). Opus, high.
2. #158, one shared cflib fake for the adapter tests, after #177. Opus, high.

## Explain-backs waiting

- **E35** (ADR-0102): why does the check that refuses a second `connect()` sit before the `try` in `connect()`, and not just after it?
- **E36** (ADR-0103): after a velocity stream, what does the drone hold when `hover()` sends a relative zero `go_to`, and why is that better than a `go_to` to our position estimate?

The next one is E37.

## Last reviewed

`3b81729`, pull request #33, closed 2026-12-04. The next review covers what's
after it.

Review queue: empty (`docs/review-queue.md`).
