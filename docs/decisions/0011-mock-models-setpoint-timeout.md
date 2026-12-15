# 0011: The mock adapter models the setpoint timeout

- **Status:** Accepted. Amended by [ADR-0048](0048-level-through-the-bad-flow-zone.md): take-off and landing stream setpoints in their level parts. Amended by [ADR-0055](0055-take-off-and-landing-update-each-tick.md) (2026-11-07): the mock moves its fake drone in `update_take_off_and_landing`, not `take_snapshot`. Amended by [ADR-0118](0118-the-mock-adapter-runs-the-crazyflie-adapters-take-off-and-landing-code.md) (2026-12-14): the motor cut also disarms the fake drone, so take-off and landing's next level setpoint can't start it again.
- **Date:** 2026-10-20
- **Origin:** AI recommendation accepted (from code review).

## Context

In steering mode, velocity is a setpoint stream: sent every tick (ADR-0005,
ADR-0008). A real Crazyflie stops following setpoints that stop arriving. The
first mock adapter kept moving at the last velocity forever, so a bug that
forgets to stream every tick would pass every test and only show up in the air.
Found in code review.

## Options considered

### A. Model both timeout stages
No new velocity for a short time: the drone stops following. For longer: the
motors are cut and it drops.
- **Pros:** a forgotten stream fails in tests as loudly as it would in flight.
- **Cons:** the mock carries timings that must match the real firmware.

### B. Model only "stops following"
- **Pros:** simpler.
- **Cons:** the failure is quiet: the drone just stops, with no crash to notice.

### C. Keep the mock simple; catch it in the simulator later
- **Pros:** the mock stays trivial.
- **Cons:** no protection until the simulator exists.

## Decision

Option A. The mock exists to catch logic bugs, and a forgotten stream is
exactly the kind of bug that's easy to write and dangerous to fly.

## Consequences

- Placeholder timings: stops following after 0.5 s, drops after 2 s. They're
  based on our understanding of the firmware; VERIFY in field testing.
  Checked in the firmware source (supervisor.c) on 2026-10-29: they match.
- The timeout only applies while streaming: take-off, `move_to`, `hover` and
  landing hand control to the drone and end the stream.
- The mock measures the gap on its own clock, so tests with a simulated clock
  control it exactly.
