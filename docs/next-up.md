# Next up

The project's state on one page, read first by a fresh work session.
`/wrap-up` rewrites it at the end of each work session.

**Keep it current.** When an item here finishes (a decision made, a pull
request merged, a step built), update this page in the same step: remove or
move the item, renumber "Next three", and update "Last commit" and
"Uncommitted".

- **Date:** 2026-12-03 (Pacific)
- **Last commit:** the records commit after `b777fb7` (ADR-0102 `4d113df`,
  ADR-0103 `bef130b`, the status-flags rename `b777fb7`), then `de2b20c` and
  this page's own commit, all pushed. Uncommitted: nothing.

## Done last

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

- Pull request #32 (https://github.com/joecgo/crazyflie-behavior/pull/32,
  `acb0903..1c2feab`) is open for Joe to read, with no review packet.
- Pull request #33 (`review-base/2026-12-03-2..review/2026-12-03-2`, from
  `1c2feab` to this page's commit) holds what came after pull request #32:
  ADR-0102, ADR-0103, the fix for Joe's `bitfield` comment and the
  no-global-data rule. The review queue is posted as its comments; no review
  packet.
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
2. Build ADR-0101 (#171), the take-off request's velocity age check. Opus, max.
3. #158, one shared cflib fake for the adapter tests, after #177. Opus, high.

## Explain-backs waiting

- **E35** (ADR-0102): why does the check that refuses a second `connect()` sit before the `try` in `connect()`, and not just after it?
- **E36** (ADR-0103): after a velocity stream, what does the drone hold when `hover()` sends a relative zero `go_to`, and why is that better than a `go_to` to our position estimate?

The next one is E37.

## Last reviewed

`acb0903`, pull request #31, closed 2026-12-03. The next review, pull request
#32, covers what's after it.

Review queue: empty, posted on pull request #33 (`docs/review-queue.md`).
