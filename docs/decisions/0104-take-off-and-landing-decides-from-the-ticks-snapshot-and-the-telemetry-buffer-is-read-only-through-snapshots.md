# 0104: Take-off and landing decides from the tick's snapshot, and the telemetry buffer is read only through snapshots

- **Status:** Accepted. Amends [ADR-0007](0007-snapshot-blackboard-telemetry-buffer.md) (the buffer is read only by taking a snapshot, apart from `connect()`'s first-telemetry check), [ADR-0055](0055-take-off-and-landing-update-each-tick.md) (commands decide from the snapshot `update()` hands take-off and landing), [ADR-0065](0065-take-off-block-runs-from-connect-and-each-take-off.md) (the take-off block's run at connect counts from the first tick), [ADR-0086](0086-a-lost-link-raises-at-the-next-snapshot.md) (`land()` in flight no longer takes its own snapshot, so after a lost link it raises at the next tick's snapshot) and [ADR-0093](0093-the-crazyflie-adapter-splits-into-parts-with-take-off-and-landing-free-of-cflib.md) (take-off and landing gets no clock, telemetry buffer or `take_snapshot`; the wait for touchdown moves into the adapter). Closes backlog #66 and #177. Amended by [ADR-0105](0105-commands-declare-the-first-snapshot-rule-with-a-decorator-and-disconnects-waits-measure-dt.md) (commands declare the first-snapshot rule with a decorator; `disconnect()`'s waits measure `dt`).
- **Date:** 2026-12-05
- **Origin:** Mixed. Mine (pull request #31, 2026-12-03, and this decision): a snapshot only at the start of a tick or of what replaces one; the buffer read directly only for a real reason; "may be flying" decided from the tick's snapshot; times from the snapshot, `_take_off_sent_at` included; the wait for touchdown in the adapter; `arm()`'s log, the lost-link log, the wait for not flying and the estimate reset's log on snapshots, over the AI's list of exceptions; a fitness function holding the buffer to three readers; one staleness check, folded in here. AI recommendations accepted: keeping the snapshot from `update()`, re-judging "may be flying" within a tick, raising without a snapshot, deleting the buffer's per-value getters, the other three fitness functions, a method on `Stamped`, and image quality staying out of the snapshot. Decided while building (2026-12-05). Mine: the take-off block's run at connect counting from the first tick, and the mock's commands taking their times from the snapshot the latest update handed over as the Crazyflie adapter's do, over the AI's build, which kept the clock. AI recommendations accepted: every command but the emergency stop raising, in both adapters, after I asked for no exceptions; one copy of the tests' update helper in each test file until #158 (closed); a fifth fitness function for the drone package's clock reads, after bug planting found clock reads no test caught, and an import rule keeping `time` and `datetime` out of the drone package, so that function sees every read. Decided in its project review (2026-12-05), AI recommendations accepted: a NaN age counts as stale; the first pass of `disconnect()`'s wait for touchdown lands only if its update didn't stop the motors; the review's new terms reworded into existing ones.

## Context

Take-off and landing and the adapter read the telemetry buffer and the clock
in a dozen places while holding the tick's snapshot, against the coding
style's time rule, so one tick could decide from two different views of the
drone and replay couldn't reproduce it. `land()` and the wait for touchdown
took snapshots of their own. My comments and the inventory are in
[closed backlog #177's notes](../decision-backlog/177.md).

## Options considered

- **Q1, how a command gets the tick's snapshot. A:** take-off and landing
  keeps the one `update()` hands it. **B:** `take_snapshot()` keeps it (a
  query that changes state; misses the failsafe wrapper's forged values).
  **C:** every command takes it as a parameter (widens `DroneInterface`).
- **Q2, "may be flying" in a command. A:** re-judged from the tick's snapshot
  plus our own flight state. **B:** the snapshot's value as is.
- **Q4, a command with no snapshot yet. A:** raises. **B:** `connect()` hands
  one over.
- **The staleness check:** its own backlog row, or folded in here.

## Decision

A, A, A, folded in.

- **Snapshots** are taken at the start of a tick, and at the start of what
  replaces one: each pass of `disconnect()`'s wait for touchdown and of its wait for
  not flying, and once just before `connect()`'s estimate reset.
- **Take-off and landing** keeps a reference to the snapshot `update()` hands
  it (it's frozen, so nothing copies it), and every command decides from it.
  A command with none raises before sending anything. It isn't cleared at
  `disconnect()`. Take-off and landing reads no clock and no buffer and never
  blocks: `land_and_wait_for_touchdown()` becomes a loop in the adapter
  (snapshot, update, sleep).
- **No snapshot yet** (decided while building): every command but
  `emergency_stop` raises `RuntimeError` first thing, in both adapters, as
  `DroneInterface` says. The emergency stop goes out at any time: the kill
  switch calls it on its own thread (ADR-0013).
- **Every time** inside take-off and landing, the take-off block's stop check
  and the mock's update comes from the snapshot. `fresh_down_distance`,
  `has_fresh_flow` and the touchdown detector lose their `now`. The take-off
  block's run at connect counts from the first tick (decided while building),
  so its stop check needs no clock either, and the mock's commands take their
  times from the snapshot the latest update handed over, as the Crazyflie adapter's do (decided while
  building).
- **"May be flying"** is one function in take-off and landing, judged from a
  snapshot's status and time plus our own flight state, so a take-off sent
  earlier in the tick still blocks the estimate reset after it.
  `take_snapshot()` judges it on the new copy.
- **The buffer** loses its `latest_*()` getters. Only the two adapters'
  `take_snapshot()` and `connect()`'s first-telemetry wait read it.
  `send_estimate_reset` takes the snapshot as a parameter.
- **`Stamped.is_stale(time, stale_after)`** replaces the hand-written age
  checks. A NaN age counts as stale (decided in the review). Missing and
  non-finite values stay the caller's check.
- Image quality stays out of the snapshot (ADR-0050), with its age taken from
  the time of the snapshot the latest update handed
  over.

## Failure modes

- **Inputs:** a command decides on data from the tick's start, a few
  milliseconds old. Times count from the snapshot, not the send, so the take-off
  grace and the initial climb's time limit end early by the time between the
  two: a few milliseconds of the tick's work, more on an overrun.
- **Backups:** re-judging keeps the adapter's estimate reset guard from
  failing together with the safety layer's judgment of the same snapshot.
  `disconnect()`'s wait for touchdown shares nothing with the tick loop it backs
  up. It records nothing, which I accept: it's rare.
- **Never:** take-off and landing blocks; a command or an update reads the
  clock; the buffer is read outside its three readers; the motors stop before touchdown or the
  final descent's time limit.
- **Always eventually:** `disconnect()` lands a drone that may be flying; a
  lost link raises at the next snapshot, one tick later for `land()`.

## Consequences

- Five fitness functions: the buffer's three readers; take-off and
  landing, `touchdown.py` and `bad_flow_zone.py` import neither the clock nor
  the buffer; `take_snapshot()`'s callers listed; the status flags, image
  quality and thrust base confirmation read only where listed; and, added
  while building, the drone package reads the clock only where listed: the
  arrival stamps, the snapshot's own time, and `connect()`'s and
  `disconnect()`'s waits. Also added while building, an import rule keeps
  `time` and `datetime` out of the whole drone package, so the clock is its
  only way to read time (ADR-0009) and that last function sees every read.
- About 120 command calls in five adapter test files need a snapshot first,
  mostly through a helper. #158 (closed) comes after.
- It changes the safety layer (`is_stale`), so `/project-review` at the
  highest level before committing.
- Tests: each command of `DroneInterface` but the emergency stop raises
  before the first snapshot and sends nothing, in both adapters; connecting
  again drops the snapshot; each snapshot judges "may be flying" on its own
  status and time; `is_stale` at and just past its limit; commands and
  updates take their times from the snapshot with the clock moved on by a
  tick's work time.
- Built by backlog #190 (closed) (2026-12-05). The glossary's *Snapshot*, *Telemetry
  buffer*, *May be flying*, *Clock* and *Take-off block*, and
  `ARCHITECTURE.md`'s rows, change with it.
