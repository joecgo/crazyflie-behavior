# 0101: The safety layer's answer to a take-off request checks the velocity estimate's age

- **Status:** Accepted. Amends [ADR-0054](0054-a-fresh-estimate-for-every-take-off.md): the take-off rule also checks the velocity estimate, with or without flow.
- **Date:** 2026-12-03
- **Origin:** Mixed. Mine: reviewing pull request #31 on 2026-11-27, I asked why the safety pre-check doesn't check the velocity estimate's age, and chose a check there; on 2026-12-03 I moved it to the take-off request's check alone. Checking it with or without flow was an AI recommendation I accepted while it was built (2026-12-04).

## Context

The safety pre-check doesn't check the velocity estimate's age. The take-off
rule (`_judge_take_off_estimate`, ADR-0054) reads the velocity estimate to
refuse a drone still moving on the floor, with no age check either. The state
block carries the position estimate, the velocity estimate and the drone
status in one packet, so the velocity normally goes stale with the position.
The exception: the Crazyflie adapter drops an estimate that isn't finite, and
when only the velocity isn't finite, it writes the position alone. The last
finite velocity then stays in the telemetry buffer and ages while the
position stays fresh, and a take-off could be judged on it. A comment in
`log_blocks.py` says the safety pre-check fails on a dropped estimate, which
isn't true for a velocity dropped alone.

## Options considered

- **A. The safety pre-check checks the velocity estimate's age** (my first
  choice, 2026-11-27): every tick fails on a velocity dropped alone, even in
  flight, where nothing reads the velocity yet.
- **B. Only the take-off rule does:** the one place that reads the velocity
  estimate.
- **C. No check:** a stale velocity can approve a take-off.

## Decision

B. The take-off rule refuses a velocity estimate that is missing, older
than `STALE_AFTER` or not finite, as it already refuses a stale velocity
uncertainty. It does so with or without flow: the values the adapter drops
are the drone's own estimate, so a velocity dropped alone means the drone's
velocity estimate is broken, which matters on a dark floor too. The safety
pre-check stays as it is. The Multi-ranger's readings
get no age check until a behavior steers by them (backlog #49).

## Failure modes

- **Inputs:** a velocity estimate dropped alone, which ages while the
  position estimate stays fresh.
- **Never:** a take-off approved on a stale or non-finite velocity estimate.
- **Always eventually:** a take-off refused this way can be approved once a
  fresh, finite velocity arrives, in the next state packet (every 20 ms) if
  the estimate has recovered.

## Consequences

- Backlog #171 (closed) builds it: the check, a test with a velocity dropped alone,
  and `/project-review` before committing.
- The comment in `log_blocks.py` is reworded with the build.
- In flight, a velocity dropped alone still goes unnoticed. A behavior that
  reads the velocity estimate adds the check in its own ADR.
- Once built, the project tour's sentence that the pre-check doesn't check
  the velocity estimate's age gains the take-off rule at its next pin move
  (#180, closed).
- The glossary gains *Take-off rule*, and *Safety pre-check* names the
  values it checks (2026-12-04, with the build).
