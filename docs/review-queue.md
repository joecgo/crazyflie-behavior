# Review queue

Decisions and review findings waiting for my next code review. `/decide`
and `/project-review` add to it as they go; `/review-packet` posts each
decision and finding as a comment on the review's pull request, then empties
all three lists.
One writer at a time (`CLAUDE.md`, "One writer").

## Decisions

One line each: date, ADR link, `file:line` where it shows in the code (when
it has one), and the choice in a few words. A choice made while building says
how it was made: decided while building (my call), kept as built (a choice I
left unticked or skipped), or Claude's detail.

- 2026-12-05, [ADR-0104](decisions/0104-take-off-and-landing-decides-from-the-ticks-snapshot-and-the-telemetry-buffer-is-read-only-through-snapshots.md): take-off and landing decides from the tick's snapshot and never blocks; the buffer has three readers; `Stamped.is_stale`.
- 2026-12-05, [ADR-0104](decisions/0104-take-off-and-landing-decides-from-the-ticks-snapshot-and-the-telemetry-buffer-is-read-only-through-snapshots.md), `src/crazyflie_behavior/drone/interface.py:17`, decided while building: every command but the emergency stop raises before the first snapshot, in both adapters; the emergency stop goes out at any time (ADR-0013).
- 2026-12-05, [ADR-0104](decisions/0104-take-off-and-landing-decides-from-the-ticks-snapshot-and-the-telemetry-buffer-is-read-only-through-snapshots.md), `src/crazyflie_behavior/drone/crazyflie/log_blocks.py:234`, decided while building: the take-off block's run at connect counts from the first tick, so its stop check reads no clock (amends ADR-0065).
- 2026-12-05, [ADR-0104](decisions/0104-take-off-and-landing-decides-from-the-ticks-snapshot-and-the-telemetry-buffer-is-read-only-through-snapshots.md), `src/crazyflie_behavior/drone/mock_adapter.py:331`, decided while building: the mock's commands take their times from the kept snapshot, as the Crazyflie adapter's do.
- 2026-12-05, [ADR-0104](decisions/0104-take-off-and-landing-decides-from-the-ticks-snapshot-and-the-telemetry-buffer-is-read-only-through-snapshots.md), `tests/architecture/test_snapshot_rules.py:142`, decided while building: a fifth fitness function lists where the drone package reads the clock.
- 2026-12-05, [ADR-0104](decisions/0104-take-off-and-landing-decides-from-the-ticks-snapshot-and-the-telemetry-buffer-is-read-only-through-snapshots.md), `tests/architecture/test_import_rules.py:336`, decided while building: the whole drone package is barred from importing `time` and `datetime`, so the clock is its only way to read time and the clock rule sees every read (ADR-0009).
- 2026-12-05, [ADR-0104](decisions/0104-take-off-and-landing-decides-from-the-ticks-snapshot-and-the-telemetry-buffer-is-read-only-through-snapshots.md), `tests/drone/crazyflie/test_adapter_commands.py:38`, decided while building: one copy of the tests' update helper in each of five test files, until #158.
- 2026-12-05, [ADR-0104](decisions/0104-take-off-and-landing-decides-from-the-ticks-snapshot-and-the-telemetry-buffer-is-read-only-through-snapshots.md), `src/crazyflie_behavior/drone/crazyflie/adapter.py:258`, kept as built: `disconnect()`'s landing starts as a tick does, with a new snapshot and the update before `land()`.
- 2026-12-05, [ADR-0104](decisions/0104-take-off-and-landing-decides-from-the-ticks-snapshot-and-the-telemetry-buffer-is-read-only-through-snapshots.md), `src/crazyflie_behavior/drone/crazyflie/adapter.py:291`, kept as built: a command with no snapshot raises before it checks its arguments, so `take_off(0.0)` raises `RuntimeError`, not `ValueError`.
- 2026-12-05, [ADR-0104](decisions/0104-take-off-and-landing-decides-from-the-ticks-snapshot-and-the-telemetry-buffer-is-read-only-through-snapshots.md), `tests/safety/test_failsafe_with_the_crazyflie_adapter.py:70`, kept as built: the failsafe tests on the Crazyflie adapter run a whole tick. Claude's detail: their guard test became this check in the helper, since it caught no plant the failsafe tests didn't (ADR-0097).
- 2026-12-05, [ADR-0104](decisions/0104-take-off-and-landing-decides-from-the-ticks-snapshot-and-the-telemetry-buffer-is-read-only-through-snapshots.md), `tests/architecture/test_snapshot_rules.py:14`, kept as built: the new fitness functions read `src/` only, as `tools/` is exempt (ADR-0002).
- 2026-12-05, [ADR-0104](decisions/0104-take-off-and-landing-decides-from-the-ticks-snapshot-and-the-telemetry-buffer-is-read-only-through-snapshots.md), `tests/architecture/test_snapshot_rules.py:79`, kept as built: the file has its own small scanner, since test files can't import each other until #158.
- 2026-12-05, [ADR-0104](decisions/0104-take-off-and-landing-decides-from-the-ticks-snapshot-and-the-telemetry-buffer-is-read-only-through-snapshots.md), `tests/architecture/test_snapshot_rules.py:108`, kept as built: calls are matched by name, so any `x.snapshot()` counts as a telemetry buffer read.
- 2026-12-05, [ADR-0104](decisions/0104-take-off-and-landing-decides-from-the-ticks-snapshot-and-the-telemetry-buffer-is-read-only-through-snapshots.md), `tests/architecture/test_snapshot_rules.py:100`, Claude's detail: no self-check for the scanner, since the rules that use it already failed when it missed uses (ADR-0097).
- 2026-12-05, [ADR-0104](decisions/0104-take-off-and-landing-decides-from-the-ticks-snapshot-and-the-telemetry-buffer-is-read-only-through-snapshots.md), `src/crazyflie_behavior/drone/crazyflie/adapter.py:96`, Claude's detail: `TOUCHDOWN_POLL_PERIOD` moved into the adapter, with the landing loop that uses it.
- 2026-12-05, [ADR-0104](decisions/0104-take-off-and-landing-decides-from-the-ticks-snapshot-and-the-telemetry-buffer-is-read-only-through-snapshots.md), `src/crazyflie_behavior/drone/crazyflie/adapter.py:374`, Claude's detail: `take_snapshot()` fills in "may be flying" as yes, the safe side, then replaces it with the judgment on the new copy.
- 2026-12-05, [ADR-0104](decisions/0104-take-off-and-landing-decides-from-the-ticks-snapshot-and-the-telemetry-buffer-is-read-only-through-snapshots.md), `src/crazyflie_behavior/drone/crazyflie/adapter.py:647`, Claude's detail: a `cast` instead of an annotation, so pyright still checks the lines after the wait's None check.
- 2026-12-05, [ADR-0104](decisions/0104-take-off-and-landing-decides-from-the-ticks-snapshot-and-the-telemetry-buffer-is-read-only-through-snapshots.md), `src/crazyflie_behavior/drone/crazyflie/take_off_and_landing.py:128`, Claude's detail: two new read-only properties, `is_landing` for `disconnect()`'s landing loop and `snapshot` (line 133) for the lost-link log.
- 2026-12-05, [ADR-0104](decisions/0104-take-off-and-landing-decides-from-the-ticks-snapshot-and-the-telemetry-buffer-is-read-only-through-snapshots.md), `src/crazyflie_behavior/drone/crazyflie/touchdown.py:72`, Claude's detail: the touchdown detector still keeps its recent readings by age, now at the snapshot's time: it's a window, not a staleness check.
- 2026-12-05, [ADR-0104](decisions/0104-take-off-and-landing-decides-from-the-ticks-snapshot-and-the-telemetry-buffer-is-read-only-through-snapshots.md), `tests/drone/test_mock_adapter.py:347`, Claude's detail: `WORK_TIME`, in four test files, moves the clock on between the snapshot and the commands, so a test can tell a clock read from the snapshot's time; `update_after_the_work_time` does it for the mock's tests.

## Project reviews

One line for each project review, even one that found nothing: date, what it
reviewed (a commit or range, or "uncommitted" and the files), its level, and
`fresh` if it ran.

- 2026-12-05, uncommitted ADR-0104 work (the drone package, `snapshot.py`, `safety_layer.py`, the new and changed tests), high: no correctness or safety bugs; 7 nits and design calls, below, all fixed (M-347 to M-354). Tests, ruff and pyright pass.

## Findings

One line each: date, `file:line`, the finding in a few words, its outcome
(fixed in `<hash>`, open, or the user's call).

- 2026-12-05, `tests/drone/test_telemetry_buffer.py:115`, the lock test's list of operations leaves out `write_velocity_uncertainty`, so that write isn't checked for the lock (from before ADR-0104), open.
- 2026-12-05, `adapter.py:_land_and_wait_for_touchdown`, the landing loop's first update runs before `land()`: during an initial climb it can send one more climb setpoint, or end the climb (a `go_to` up and an "Initial climb done" log) just before landing; after a first-pass touchdown, `stop_motors()` runs twice, fixed (uncommitted).
- 2026-12-05, `snapshot.py:Stamped.is_stale`, a NaN age reads as fresh (`nan > limit` is False); unreachable today, both times come from the clock, fixed (uncommitted).
- 2026-12-05, `ARCHITECTURE.md:98`, the "Tick step to drone" row doesn't say the update keeps the snapshot commands decide from, or that commands raise before it; ADR-0008's status line isn't marked amended by ADR-0104 (Q-33), fixed (uncommitted).
- 2026-12-05, `adapter.py:97`, `log_blocks.py:158`, `mock_adapter.py:332`, terms not in the glossary: "landing loop", "the run from connect", "kept snapshot" (Q-38), fixed (uncommitted).
- 2026-12-05, `adapter.py:124`, the docstring quotes `TAKE_OFF_BLOCK_DURATION`'s 2 s (Q-46), fixed (uncommitted).
- 2026-12-05, `test_snapshot_rules.py`, a test named "two readers" beside a list and an ADR that say three (two reading methods, three callers), fixed (uncommitted).
- 2026-12-05, `test_snapshot_rules.py`, the clock rule lists direct reads only: a command calling a listed helper (`_wait_until`) would read the clock unseen; none does today (Q-32), fixed (uncommitted).
