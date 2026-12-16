# 0103: `hover()` is always a relative zero `go_to`

- **Status:** Accepted
- **Date:** 2026-12-03
- **Origin:** Mixed: always sending the relative zero `go_to` was my idea
  ([PR 31 comment on `adapter.py`](https://github.com/joecgo/crazyflie-behavior/pull/31#discussion_r4781636470));
  the firmware check, and the options, were the AI's.

## Context

Backlog #178 (closed). The Crazyflie adapter's `hover()` sent a `go_to` to our
position estimate, or a relative zero `go_to` when there was none. In
firmware 2026.08 a relative `go_to` adds its offset to the high-level
commander's own starting point (facts register): while a move runs or
holds, the move's current setpoint; after a setpoint stream, the state
estimate the high-level commander copies on the drone at each of its steps.
Its yaw is relative too. No behavior requests a hover today: `hover()` is
for later behaviors and the operator's "hover" key (ADR-0027).

## Options considered

- **A. Always the relative zero `go_to`:** holds at the high-level
  commander's own setpoint, or at the drone's own estimate after a stream,
  with no radio delay, and keeps the current yaw. Drops the position
  estimate read and the branch.
- **B. Keep the `go_to` to our estimate:** a hover turns back to yaw 0, but
  holds where our estimate was a log packet and a radio trip ago.
- Not offered: a relative position with an absolute yaw, since the
  relative flag covers both, so it would need our yaw estimate again.

## Decision

A. A hover no longer depends on our estimate, which arrives late (focus
area 3) and can be missing or not finite (focus area 4). The branch and
its telemetry read go, so the snapshot revision (#177, closed) has one read fewer
to move. From reading the firmware, not tested: a hover requested every tick
replans from the setpoint it already holds, so the target stays put instead
of following our estimate's noise.

**Risk I accept:** a hover keeps the current yaw instead of turning back to
yaw 0. Nothing commands a yaw rate today (backlog #14, closed). No flight has flown
a hover through `hover()`.

## Failure modes

- **Inputs:** our estimate isn't one any more. A non-finite estimate on the
  drone makes the plan invalid, and the high-level commander disables its
  planner (facts register), as a non-finite `go_to` target did before.
- **Take-over:** the high-level commander starts wherever the earlier program
  left it; holding a move, the hover holds that move's point.
- **Never:** a hover spins up an armed drone on the floor: the "may be
  flying" check before it is unchanged (ADR-0039).
- **Always eventually:** the drone holds still near where it was.

## Consequences

- The facts register gains the relative `go_to`'s starting point.
- Backlog #14 (closed) notes that a hover keeps the yaw.
- The mock adapter's `hover()` is unchanged. Backlog #178 is removed. No
  glossary change.
