# 0114: The link close has a 5 s time limit, and past it is abandoned with a warning

- **Status:** Accepted. Extends [ADR-0029](0029-connecting-has-time-limits.md)'s time limits to the link close. Answers backlog #163 (closed).
- **Date:** 2026-12-08
- **Origin:** AI recommendation accepted: the time limit (C9 item 8 of the 2026-11-13 codebase review, which I kept on 2026-11-21), a warning past it, and 5 s. The race was found by the project review of #162 (closed) (2026-11-25). That a close counts as done however it ends: AI recommendation accepted, from the project review of the build (2026-12-08).

## Context

With the drone known to be on the floor, the link closes with cflib's
`SyncCrazyflie.close_link()` (ADR-0038). That call checks that the link is
open, then creates the event its `disconnected` callback sets, then waits on
it with no time limit. A lost link whose callback runs on cflib's radio thread
between those two steps leaves the wait with no end (facts register: read in
the source, never seen). The close's other waits are the zero-thrust send (up
to 2 s), the join of cflib's incoming packet handler (up to 1 s) and the
radio thread's join (no limit; whether it can hang isn't checked): see
`cflib/crazyflie/syncCrazyflie.py` 123-129, `cflib/crazyflie/__init__.py`
281-299 and `cflib/crtp/radiodriver.py` 365-374, 392-403 and 547-552.
`connect()`'s cleanup and `disconnect()` both reach it. In `disconnect()` the
interrupt signal is a stop request by then (ADR-0083); in `connect()`'s
cleanup it still raises KeyboardInterrupt, but on Windows it can't end the
wait (ADR-0029). So only killing the program ends it.

## Options considered

- **A. A time limit on the close:** run it through `run_with_time_limit`, as
  `connect()`'s waits do. Covers the race and every other wait in the close.
- **B. Skip SyncCrazyflie's wait:** call `Crazyflie.close_link()` directly. No
  race and no helper thread, but the radio thread's join keeps no limit.
- **C. Both:** covers everything, for more code.
- **D. Leave it:** a hang in a window of microseconds, with the drone on the
  floor.

## Decision

A. The close runs on a helper thread through `run_with_time_limit`, with a
time limit of 5 s (`CLOSE_LINK_TIME_LIMIT` in `link.py`): the send's 2 s,
plus the join's 1 s, plus a margin. A placeholder, measured with the others
(backlog #25, closed). Past the limit, the close is abandoned and a warning is
logged: the drone is on the floor, so the run keeps its own outcome and
shutting down goes on. Raising would bury the lost link's error that
`connect()` (ADR-0095) and `disconnect()` (ADR-0084) end with. Nothing runs
on abandon.

A close counts as done however it ends: in time, past the limit, cut short
by the interrupt signal (the time limit's wait now lets it through in
`connect()`'s cleanup), or with its own error, and closing only the radio
link too. So `disconnect()` never closes a link that `connect()`'s cleanup
closed.

## Failure modes

- **Inputs:** the close reads no telemetry. Which close runs, cflib's or only
  the radio link's, is decided as before (ADR-0038). A normal close slowed by
  radio trouble past 5 s gets the warning too, with the drone on the floor.
- **Backups:** the limit is checked on the calling thread, outside the cflib
  wait that may be stuck. The two share only the clock.
- **Never:** cflib's close runs while the drone may be flying (unchanged). A
  close is tried again, however it ended. A timed-out close is followed by
  `close_radio_link_only()`, which would join cflib's radio thread again with
  no time limit, on the calling thread, and hang there if the stuck close is
  in that join. The close catches anything but `TimeoutError`, so its own
  error, or a sim clock failing the test, still rises (backlog #132, closed).
- **Always eventually:** `connect()`'s cleanup and `disconnect()` finish the
  close within 5 s and one wait slice. The stuck helper thread doesn't keep
  the program alive (ADR-0029), and the Crazyradio is freed when the program
  exits.

## Consequences

- To build (backlog #192, closed): the constant, the close through
  `run_with_time_limit`, the warning, and tests that a close that never
  returns ends with the warning, in `connect()`'s cleanup and in
  `disconnect()`, and that a close's own error still rises. Crazyflie
  adapter code: Max effort and `/project-review max`.
- ADR-0095's "connect() raises within its time limits" now holds for a loss
  during the close too.
- A helper thread per close, and a stuck one stays until the program exits,
  as ADR-0029 already accepts for connecting.
- A close that fails with its own error isn't tried again by `disconnect()`,
  as it was before by accident: the run ends with that error.
- Glossary: *Abandoned call* added (Joe, 2026-12-09).
