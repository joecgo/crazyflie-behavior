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

- 2026-12-06, [ADR-0105](decisions/0105-commands-declare-the-first-snapshot-rule-with-a-decorator-and-disconnects-waits-measure-dt.md), `src/crazyflie_behavior/drone/first_snapshot.py:18`: every command but the emergency stop carries `@after_first_snapshot` in both adapters, with a fitness function, in place of the `raise_if_no_snapshot()` calls.
- 2026-12-06, [ADR-0105](decisions/0105-commands-declare-the-first-snapshot-rule-with-a-decorator-and-disconnects-waits-measure-dt.md), `src/crazyflie_behavior/drone/crazyflie/adapter.py:252`: the landing at disconnect and the wait for not flying pass the measured time since the previous pass's start as `dt`, start to start as the tick loop does (decided while writing, my call); `connect()`'s snapshot keeps 0.0.
- 2026-12-06, [ADR-0105](decisions/0105-commands-declare-the-first-snapshot-rule-with-a-decorator-and-disconnects-waits-measure-dt.md), `src/crazyflie_behavior/drone/first_snapshot.py:1`: the decorator lives in its own module, `drone/first_snapshot.py` (decided while writing, my call).
- 2026-12-06, [ADR-0105](decisions/0105-commands-declare-the-first-snapshot-rule-with-a-decorator-and-disconnects-waits-measure-dt.md), `src/crazyflie_behavior/timing/tick_rate.py:4`: `TICK_RATE` moves to `timing/`, so the landing at disconnect's period is `1.0 / TICK_RATE`; no test for it (decided while building, my call).
- 2026-12-06, `tests/test_line_endings.py:28`: a test fails on CRLF or mixed line endings in the working tree, the mistakes log's mechanism for M-356 and the five before it (decided while building, my call).
- 2026-12-06, `src/crazyflie_behavior/drone/crazyflie/adapter.py:270`: `_time_since_the_latest_update` gives both waits their first `dt` (kept as built).
- 2026-12-06, `tests/test_line_endings.py:15`: the test also checks new, not ignored files, and sits at the top of `tests/` (kept as built).
- 2026-12-06, `ARCHITECTURE.md`: rows for `timing/tick_rate.py` and `drone/first_snapshot.py` in sections 2 and 4 (decided while building, my call).
- 2026-12-06, [ADR-0105](decisions/0105-commands-declare-the-first-snapshot-rule-with-a-decorator-and-disconnects-waits-measure-dt.md), `src/crazyflie_behavior/drone/crazyflie/adapter.py:282`: the decorator reads a public `has_snapshot` property on each adapter, since strict pyright refuses a protected member read from outside its class (kept as built).
- 2026-12-06, [ADR-0105](decisions/0105-commands-declare-the-first-snapshot-rule-with-a-decorator-and-disconnects-waits-measure-dt.md), `src/crazyflie_behavior/drone/first_snapshot.py:8`: one `NO_SNAPSHOT_MESSAGE` for the decorator, take-off and landing and the mock (kept as built).
- 2026-12-06, [ADR-0105](decisions/0105-commands-declare-the-first-snapshot-rule-with-a-decorator-and-disconnects-waits-measure-dt.md), `tests/drone/test_telemetry_buffer.py:130`: a check that the lock test lists every public method of the buffer, so a new one can't be left out again (kept as built).
- 2026-12-06, [ADR-0105](decisions/0105-commands-declare-the-first-snapshot-rule-with-a-decorator-and-disconnects-waits-measure-dt.md), `tests/drone/crazyflie/test_adapter_landing.py:808`: the dt test's passes each take `WORK_TIME`, so a nominal period fails it (kept as built).
- 2026-12-06, [ADR-0105](decisions/0105-commands-declare-the-first-snapshot-rule-with-a-decorator-and-disconnects-waits-measure-dt.md), `src/crazyflie_behavior/drone/crazyflie/adapter.py:266`: each pass of the landing at disconnect starts a tick's length after the previous one began, as ticks do, over rewording the records to a pause after each pass's work (decided in its project review, my call).
- 2026-12-06, `src/crazyflie_behavior/drone/crazyflie/adapter.py:262`: the extra climb setpoint during an initial climb is a comment on the `land()` line, not in the docstring or an ADR (decided in the project review's fixes, my call).
- 2026-12-06, `src/crazyflie_behavior/drone/crazyflie/take_off_and_landing.py:134`: "handed over" stays in ADR-0104's older docstrings in take-off and landing and the mock; only the new lines say "given" (decided in the project review's fixes, my call).

## Project reviews

One line for each project review, even one that found nothing: date, what it
reviewed (a commit or range, or "uncommitted" and the files), its level, and
`fresh` if it ran.

- 2026-12-06, uncommitted, ADR-0105: both adapters, take-off and landing, the tick loop, `snapshot.py`, `timing/tick_rate.py`, `drone/first_snapshot.py`, their tests and records. High, `fresh`. Ten findings, none a safety bug; all ten fixed.

## Findings

One line each: date, `file:line`, the finding in a few words, its outcome
(fixed in `<hash>`, open, or the user's call).

- 2026-12-06, `src/crazyflie_behavior/drone/crazyflie/adapter.py:267`: the landing at disconnect sleeps a full period after each pass's work, so its passes come slower than the tick rate, while ADR-0105, `timing/tick_rate.py` and the docstring say once a tick (from before ADR-0105). Fixed, not committed yet.
- 2026-12-06, `src/crazyflie_behavior/drone/crazyflie/adapter.py:272`: no test seen for the 0.0 `dt` with no snapshot (a taken-over flight disconnected before its first tick). Fixed, not committed yet.
- 2026-12-06, `docs/decisions/0105-commands-declare-the-first-snapshot-rule-with-a-decorator-and-disconnects-waits-measure-dt.md:44`: "wait for touchdown" left after the rename, also in the index row and two test docstrings (Q-35). Fixed, not committed yet.
- 2026-12-06, `docs/decisions/0105-commands-declare-the-first-snapshot-rule-with-a-decorator-and-disconnects-waits-measure-dt.md:87`: says the glossary row is proposed; it's added (Q-39). Fixed, not committed yet.
- 2026-12-06, `src/crazyflie_behavior/snapshot.py:134`: `Snapshot.dt` doesn't say where a wait's first pass counts from; "wait for not flying" isn't in the glossary (Q-38). Fixed, not committed yet.
- 2026-12-06, `src/crazyflie_behavior/drone/crazyflie/adapter.py:272`: `_time_since_the_latest_snapshot` means the latest snapshot an update was handed, and its "a few milliseconds" isn't measured. Fixed, not committed yet.
- 2026-12-06, `src/crazyflie_behavior/drone/crazyflie/adapter.py:279`: the Commands comment says every command decides from the snapshot; the buzzer commands and `disarm()` don't. Fixed, not committed yet.
- 2026-12-06, `src/crazyflie_behavior/drone/crazyflie/adapter.py:252`: `_land_at_disconnect`'s docstring is seven sentences, with edge cases that belong in the ADR. Fixed, not committed yet.
- 2026-12-06, `tests/architecture/test_snapshot_rules.py:124`: `NOT_COMMANDS` holds the emergency stop, which is a command (Q-58). Fixed, not committed yet.
- 2026-12-06, `src/crazyflie_behavior/drone/first_snapshot.py:14`: "handed over a snapshot" reuses the glossary's Hand-over word for something else (Q-41). Fixed, not committed yet.

