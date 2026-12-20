# 0126: The firmware's velocity cap limits a move's speed, and the safety layer only paces it

- **Status:** Accepted. Amends [ADR-0123](0123-move-to-mode-gets-a-speed-envelope-the-safety-layer-picks-each-moves-duration-inside-it.md): how the duration is worked out, the acceleration limit and the velocity estimate check go; the rest stands.
- **Date:** 2026-12-20
- **Origin:** Mixed. Questioning the curve math, and using the firmware's own speed limit in its place: mine. The simple duration formula: AI recommendation accepted (first suggested by another AI I asked). 0.5 m/s per axis: AI recommendation accepted; capping up and down too, over the AI's advice to leave it alone: mine. Added in the project review of PR #74 (2026-12-20): what the firmware does differently up and down, and keeping the cap there with the risk below, AI recommendation accepted.

## Context

ADR-0123's duration picker repeats the firmware's 7th-order curve in about
230 lines, to find the shortest duration that keeps a move inside a speed and
acceleration limit. That math has to be re-checked with every firmware
update. The firmware already limits how fast a `go_to` flies: its position
controller ignores the curve's own speed and asks for 2 times the position
error, clamped to `posCtlPid.xVelMax`, `yVelMax` and `zVelMax` times 1.1. All
are 1.0 m/s by default and can be written at connect. Up and down, it also
adds 0.5 times the error's integral, and a `zVelMax` under 0.5 counts as 0.5.

## Options considered

- **A. Keep the exact duration (ADR-0123):** the shortest moves, but the most
  code, and a copy of the firmware's curve.
- **B. The firmware's cap and a simple duration:** almost no math. The cap is
  per axis, and nothing holds acceleration to 1.0 m/s².
- **C. The simple duration alone:** no adapter change. A move that falls
  behind its curve could reach the default cap, 1.1 m/s per axis.

## Decision

**B.** The firmware already does this job, so the project doesn't repeat it.

- **The cap:** `connect()` writes all three = 0.5 (the drone profile's
  `velocity_cap`), as it writes the thrust base (ADR-0061): on every
  connection, not when taking over a flight, with the drone's report logged
  and a take-off warning when it isn't confirmed. The firmware keeps them until a reboot.
- **Up and down too:** one rule for all three axes. It also applies to the
  high-level moves in a take-off and a landing, whose curves (an average of
  0.3 m/s) peak at about 0.66 m/s, over the cap. They lag a little: in a
  simple model, landing from 2 m starts its final descent 0.2 to 0.6 s later,
  inside the landing approach's 1 s backup time. The initial climb and the level
  final descent are velocity setpoints, which the cap doesn't touch.
- **The duration:** the longer of the minimum move duration and
  2.5 × distance / `move_max_average_speed`, which is an average of 0.2 m/s at the
  default 0.5. From rest the curve then peaks at about 0.44 m/s, under the
  cap. A longer duration the behavior asks for is kept, as before.
- **Gone:** `move_envelope.py`, so the formula is written with the `MoveTo`
  rule that uses it (backlog #30); `move_max_acceleration`; and
  refusing a move for its velocity estimate, which the duration no longer uses.
- `move_max_average_speed`'s highest override drops from 1.0 to 0.5, so no move is
  paced faster than the cap; a fitness function checks it.

## Failure modes

- **Inputs:** a lost or refused write leaves the firmware's 1.0 m/s, so
  moves are still capped, at 1.1 m/s per axis; the log says so. The cap acts
  on the velocity estimate, so a wrong estimate makes the real speed off by
  that error.
- **Backups:** the pacing and the cap are separate: a wrong duration still
  flies under the cap, late. Both fail to hold the speed if the velocity
  estimate is wrong.
- **Never:** the cap is written while the drone may be flying.
- **Always eventually:** as in ADR-0123.

## Consequences

- **Risks I accept knowingly:**
  - The cap is per axis, so a diagonal move may reach about 0.78 m/s, or
    0.95 m/s with height changing too. A combined limit needs our own
    firmware (backlog #12). Only a move far behind its curve gets there.
  - It limits the speed asked for; the real speed can overshoot briefly.
  - It also slows corrections while hovering and in the position-controlled
    parts of take-off and landing: an error over about 0.28 m is closed no
    faster than 0.55 m/s.
  - Up and down, the integral builds up while the cap holds the speed down.
    In the same kind of model, with the speed following 0.2 s behind, a climb
    to 2 m overshoots 21 cm instead of 14, and a landing from 2 m reaches
    0.15 m at 0.54 m/s instead of 0.37. From 1 m: 10 cm instead of 9, and
    0.44 m/s instead of 0.41. At 0.5 m nothing changes
    (`drafts/velocity-cap/cap_model.py`, not in the repository).
  - Acceleration is held only by the pacing and the 20° tilt limit: a 10 cm
    move in the minimum 0.5 s peaks at about 3 m/s² on its curve. I kept 0.5 s
    over the AI's suggestion of 1 s.
- A move that replaces a running one may first swing the wrong way, possibly
  out of the flight box. ADR-0123's exact duration had this too, and worse:
  0.68 m against 0.34 m in one test move.
- Built here: the cap, and the curve math's removal. Follow-ups: the formula
  (backlog #30). The cap hasn't been checked in flight yet.
- Glossary: *Velocity cap* added; *Speed envelope* and *Move-to mode* reworded.

## Firmware sources (firmware 2026.08, `54f31e2`)

- The cap: `position_controller_pid.c` 193-233 (0.5 at least up and down:
  200), 593-597; `pid.c` 136-140; the defaults: `platform_defaults_cf2.h`
  152, 173-175; the gains: 158-171.
- A `go_to` sets position mode on all three axes:
  `crtp_commander_high_level.c` 345-390. The planner has no speed limit:
  `planner.c` 184-210.
