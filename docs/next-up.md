# Next up

The project's state on one page, read first by a fresh work session.
`/wrap-up` rewrites it at the end of each work session.

**Keep it current.** When an item here finishes (a decision made, a pull
request merged, a step built), update this page in the same step: remove or
move the item, renumber "Next three", and update "Last commit" and
"Uncommitted".

- **Date:** 2026-12-06 (Pacific)
- **Last commit:** `bc3faf0`, ADR-0105's project review records, pushed.
  Pull request #36 is open for its review. Uncommitted: the review queue
  emptied and this brief. Today's work-log row isn't written yet.
- **The tour:** chapter 2 (the safety layer) is left for Airworthy. It can
  start now and run in the background beside other work (Joe, 2026-12-04).
  Chapter 3 (the tick) is in the next milestone.

## Done last

- **ADR-0105** (2026-12-06), from Joe's comments on pull request #35:
  `@after_first_snapshot` on every command but the emergency stop, with a
  fitness function; the landing at disconnect and the wait for not flying
  measure `dt` start to start, passes a tick apart; `TICK_RATE` in
  `timing/`; a test for CRLF line endings; Q-59 and a coding-style pattern.
  Its project review (high, fresh) found ten, all fixed. M-355 to M-362.
- **Pull request #36** opened (`1523ba4..bc3faf0`): packet
  `drafts/review-packets/2026-12-06.md`, 17 comments at their lines.
- **ADR-0104** (2026-12-05): take-off and landing decides from the tick's
  snapshot; pull request #35.

## In progress

- Pull request #36 (ADR-0105): waiting for Joe's comments.
- `drafts/tour-fixes/`, `drafts/tour-overview-handoff.md`,
  `drafts/tour-failures-merge-handoff.md`,
  `drafts/tour-failures-merge-records.md`,
  `drafts/pr31-fixes-handoff.md` and `drafts/pr31-replies.md` are done and can
  go.
- The tour: the lambda note's title still names only the drone's lambda, which
  Joe left out (M-304). Chapter 1's old private preview is behind; republish
  it only if Joe asks.

## Next three

1. #158, one shared cflib fake for the adapter tests. Opus, high.
2. C9, every small mechanism Joe kept, the missing-value table first (#182):
   - the missing-value table for the pre-check and the take-off rule
   - the `Streak` helper
   - the `DroneWrapper` base class for fault drones (with #44)
   - the helper that tests just under, at and just over a limit
   - the time limit on closing the link (#163)

**Alongside, now:** tour chapter 2, the safety layer (`/project-tour`; #170
and #180 come with it). First bring the rest of the redesign's branch to
`main` (#189: the tour skill's rules, ADR-0096's amendment, its mistakes and
work log entries). A second work session's edits to the shared records go to
`drafts/` (the one-writer rule).

3. C7, both phases (#147, needs a decision and an ADR):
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
- **E40** (ADR-0104): in one tick, the safety layer sends a take-off, then
  an estimate reset:

  ```python
  if movement is not None:
      self._send_movement(movement)  # drone.take_off(height): now airborne, sent at snapshot.time
  ...
  if is_estimate_reset_requested:
      self._drone.reset_estimate()  # ignored while may_be_flying() is True
  ```

  At the tick's start the drone status said not flying, so
  `snapshot.may_be_flying` is False. Under ADR-0104, what does
  `may_be_flying()` answer inside `reset_estimate()`, and what would go
  wrong if it used `snapshot.may_be_flying` as is?
- **E39** (the tour's lost-link strip): the test loses the link before each of
  `connect()`'s 71 cflib calls. For calls 1 to 12 the adapter closes only the
  radio link; for 13 to 69 it uses cflib's own `close_link()`. What has
  happened by call 13, and why would cflib's close be wrong before it?

- **E41** (ADR-0104): every command but the emergency stop now carries a
  check:

  ```python
  @after_first_snapshot  # RuntimeError until the first update
  def chirp(self) -> None:
      self._commands.chirp()

  def emergency_stop(self) -> None:
      self._take_off_and_landing.emergency_stop()  # cuts the motors, with no check
  ```

  Why does the emergency stop skip the check? Name one moment when a check
  there would keep it from stopping the motors.

- **E42** (ADR-0105): every command will check for a snapshot through a
  decorator: a function that wraps a method, so its check runs before the
  method's body.

  ```python
  @after_first_snapshot  # raises RuntimeError until the first update
  def hover(self) -> None:
      snapshot = self._take_off_and_landing.snapshot_for_commands()
      ...

  def snapshot_for_commands(self) -> Snapshot:
      if self._snapshot is None:  # self._snapshot is typed Snapshot | None
          raise RuntimeError("No snapshot yet: ...")
      return self._snapshot
  ```

  The decorator has already raised before the first snapshot, so the `if` in
  `snapshot_for_commands()` never fires in `hover()`. Why keep it?

The next one is E43.

## Last reviewed

`1523ba4`, pull request #35 (ADR-0104), closed 2026-12-06. Open: pull
request #36 (`1523ba4..bc3faf0`, ADR-0105).

Review queue: empty, posted to pull request #36.
