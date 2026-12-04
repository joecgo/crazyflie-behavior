# Next up

The project's state on one page, read first by a fresh work session.
`/wrap-up` rewrites it at the end of each work session.

**Keep it current.** When an item here finishes (a decision made, a pull
request merged, a step built), update this page in the same step: remove or
move the item, renumber "Next three", and update "Last commit" and
"Uncommitted".

- **Date:** 2026-12-04 (Pacific)
- **Last commit:** `1d0c018`, the day's records, pushed. Uncommitted:
  nothing.
- **The tour's redesign is live but not on `main`** (#189): don't copy
  `main`'s tour to the portfolio until it's merged.
- **The tour:** chapter 2 (the safety layer) is left for Airworthy. It can
  start now and run in the background beside other work (Joe, 2026-12-04).
  Chapter 3 (the tick) is in the next milestone.

## Done last

- **Tour chapter 1** (2026-12-04): one "Failures" section with a lost-link
  strip, written by `tools/tour_link_loss.py` (ADR-0098 amended), `c6281e6`
  and `b82ef92`; added on top of the live copy (`joecgo/portfolio` `a5c4653`).
  The strip isn't checked at phone width in the live design. M-336 to M-339.
- **ADR-0101** (2026-12-04): the take-off rule refuses a velocity estimate
  that is missing, stale or not finite, with or without flow (Joe's choice
  while building; ADR-0054 amended). Two tests, proven by bug planting; the
  `log_blocks.py` comment reworded; backlog #171 removed. A project review at
  high with `fresh`: 8 findings, all fixed; the glossary gains *Take-off rule*
  and a more specific *Safety pre-check*.
  M-333.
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
  `drafts/tour-failures-merge-handoff.md`,
  `drafts/tour-failures-merge-records.md`,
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
3. C9, every small mechanism Joe kept, the missing-value table first (#182):
   - the missing-value table for the pre-check and the take-off rule
   - the `Streak` helper
   - the `DroneWrapper` base class for fault drones (with #44)
   - the helper that tests just under, at and just over a limit
   - the time limit on closing the link (#163)

**Alongside, now:** tour chapter 2, the safety layer (`/project-tour`; #170
and #180 come with it). It's a second work session, so its edits to the
shared records go to `drafts/` (the one-writer rule).

## After those

4. C7, both phases (#147, needs a decision and an ADR):
   - phase 1: log the tuning values, commit and versions at start-up
   - phase 2: group the values and pass them in (touches flight-critical code)
   - phase 3, per-run overrides, only when something needs it

## The next milestone

- The C9 items put off past *Airworthy* (#186).
- Last: C8, behavior building blocks and the tick's outcome (#112), with the
  first behaviors. Nothing about the plan changes, so no ADR for the move
  (Joe, 2026-12-04).

## The rest of Airworthy

- The simulator and replay tests (#181), after the mock runs the real take-off
  and landing code (#159).
- The other open `ARCHITECTURE.md` section 7 rows are #147 and #159. Section
  4's unenforced import rules are #183.
- The regression flights (#185): the one after the take-off and landing
  refactor hasn't been flown. Not placed yet.
- Joe's line-by-line review of all the code (`REVIEW.md`'s review log).

## Explain-backs waiting

- **E35** (ADR-0102): the start of the Crazyflie adapter's `connect()`,
  trimmed:

  ```python
  def connect(self) -> None:
      if self._link.has_link_to_close:  # True from the start of open() until close()
          raise RuntimeError("Already connected: call disconnect() first, also after a lost link.")
      self._is_drone_state_unknown = True
      self._build_parts()  # builds new parts, among them: self._link = CrazyflieLink(...)
      try:
          self._link.open()
          ...  # the other connection steps
      except Exception:
          self._close_link()  # closes self._link
          raise
  ```

  Say the `if` and its `raise` moved to the first line inside the `try`. A
  program calls `connect()` a second time while its first link is open:
  what happens to that first link, and why?
- **E36** (ADR-0103): `hover()` used to send a `go_to` to our position
  estimate, which reaches the PC by radio in a log packet:

  ```python
  position_estimate = self._log_blocks.telemetry.latest_position_estimate()
  if position_estimate is None:
      self._commands.go_to_relative(Vector3.ZERO, HOVER_SETTLE_DURATION)
  else:
      self._commands.go_to(position_estimate.value, HOVER_SETTLE_DURATION)
  ```

  Now it always sends `go_to_relative(Vector3.ZERO, HOVER_SETTLE_DURATION)`.
  After a setpoint stream of velocities, the firmware adds a relative
  `go_to`'s offset to the drone's state estimate, which the high-level
  commander copies on the drone. Which of the two targets is closer to
  where the drone really is when the command arrives, and why?
- **E37** (ADR-0101): the position and velocity estimates arrive in the same packet, so how can the velocity estimate go stale while the position stays fresh? And why does the take-off rule check its age, and not the safety pre-check?
- **E39** (the tour's lost-link strip): the test loses the link before each of
  `connect()`'s 71 cflib calls. For calls 1 to 12 the adapter closes only the
  radio link; for 13 to 69 it uses cflib's own `close_link()`. What has
  happened by call 13, and why would cflib's close be wrong before it?

The next one is E40.

## Last reviewed

`bee4865`, pull request #34 (ADR-0101 alone), closed 2026-12-04. The next
review still covers `ad69e54` and the records after `3b81729` too.

Review queue: empty (`docs/review-queue.md`).
