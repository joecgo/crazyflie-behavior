# 0123: Move-to mode gets a speed envelope, and the safety layer picks each move's duration inside it

- **Status:** Accepted. Amended by [ADR-0126](0126-the-firmwares-velocity-cap-limits-a-moves-speed-and-the-safety-layer-only-paces-it.md) (2026-12-20): the firmware's velocity cap limits the speed and a simple formula sets the duration, so the acceleration limit and the velocity estimate check go. Amends [ADR-0005](0005-control-modes-steering-and-fast.md): *Fast mode* is renamed *Move-to mode*, and its approval by visibility, latency, tightness and battery waits (backlog #10). Amends [ADR-0030](0030-minimal-safety-layer-for-first-flight.md): `MoveTo` is no longer always refused. Amended by [ADR-0132](0132-behaviors-and-the-safety-rules-decide-from-one-tick-context-the-snapshot-the-flight-state-and-the-limits.md) (2026-12-22, not built): a behavior takes a move's deadline from the flight state, not from the verdict.
- **Date:** 2026-12-17
- **Origin:** Mixed. Move-to mode only, renaming fast mode, never failing a behavior for speed, a new move replacing a running one, and an adjustable flight box for a 2 m by 2 m space launched from a corner, were mine. Peak speed and acceleration worked out from the firmware's curve, the safety layer picking the duration, the name *Move-to mode*, the box to the drone's left, and the default values: AI recommendations accepted. Added in the review of PR #74 (2026-12-17): refusing a move during the initial climb, my call; checking the velocity estimate in the `MoveTo` rule and the minimum duration, AI recommendations accepted. Added in the code review of PR #74's code (2026-12-18): picking a duration must not take milliseconds, and the fastest exact way, mine; working it out point by point, AI recommendation accepted.

## Context

Fetch flies to a point with `MoveTo`, which the safety layer refuses until
the speed envelope exists (backlog #30, ADR-0030). A `go_to` is a smooth
7th-order curve the drone flies from its current setpoint (position, velocity
and acceleration) to rest at the target. From rest, its top speed is 2.19
times the average speed (distance over duration), and its top acceleration
7.51 times distance over duration squared. Checked in crazyflie-firmware
2026.08 (`54f31e2`), the pinned release: `src/modules/src/planner.c`
(`plan_go_to_from`) and `pptraj.c` (`poly7_nojerk`), 2026-12-17.

## Options considered

- **A. Move-to mode only:** the safety layer approves `MoveTo` inside an
  envelope; `SetVelocity` stays refused. All Fetch needs.
- **B. Both control modes:** A plus steering mode, which also needs speed and
  acceleration limiting every tick (ADR-0005). Nothing uses it yet.
- **C. All of ADR-0005's fast-mode approval:** A plus visibility, latency and
  tightness, none of which has a measurable definition yet.

## Decision

**A.** A behavior asks where to go, and the safety layer makes the move fit.

- **Name:** *Fast mode* becomes *Move-to mode*: it moves to a point, at
  whatever speed the envelope allows, matching `MoveTo` and `move_to`.
- **The duration is the safety layer's.** `MoveTo(position, duration=None)`.
  The safety layer picks the shortest duration whose curve stays inside the
  envelope, and never less than the minimum move duration
  (`min_move_duration`): a target where the drone already is would give 0,
  which the adapter's `move_to` refuses with an error. A longer duration the
  behavior asks for is kept, since every longer duration fits too. The verdict is
  clamped, carrying the move as it will be sent, so the behavior sets its
  deadline from that duration. No move is refused for speed.
- **How the duration is worked out** (added 2026-12-18): at each point along
  the curve, the speed limit gives the shortest duration in closed form (the
  speed there is a quadratic in 1 / duration), and the acceleration limit as
  the largest root of a quartic, found by Newton's method, or by halving when
  the root lies where Newton's method can stop early. The move takes the
  longest of those, checked at 32 points and then narrowed to the peak around
  the worst one. That is the shortest duration from which every longer one
  fits, to about 1e-13 of the limit, with no search over durations: about
  0.1 to 0.2 ms a move in Python, where the first build's search over 400
  sampled points took about 4 to 5 ms.
- **A new move replaces a running one.** The curve then starts from the
  drone's current speed, so the duration is picked from the velocity
  estimate: the move never goes faster than the envelope, or than the drone
  is already going.
- **Refused only when it can't be made safe:** the drone may not be flying
  (on the floor, the adapter's `move_to` would spin up an armed drone's
  motors), or the target is outside the flight box, or isn't finite, or the
  initial climb is running (the adapter ignores a move until it ends,
  ADR-0056, so the behavior's deadline would run with the drone not moving;
  the behavior asks again on a later tick), or the velocity estimate is
  missing, stale or not finite.
- **Values,** tuning values with override ranges (ADR-0115, ADR-0116): peak
  speed 0.5 m/s, peak acceleration 1.0 m/s², the flight box x 0 to 2 m,
  y 0 to 2 m (the square to the left of a corner launch, facing along one
  edge), height 0.4 to 1.0 m. The box is in the estimate's frame, whose origin
  is the launch point (ADR-0054).

## Failure modes

- **Inputs:** a missing or stale position estimate fails the pre-check
  before a request is judged. The pre-check doesn't check the velocity
  estimate, so the `MoveTo` rule refuses one that is missing, stale or not
  finite itself, as the take-off rule does (ADR-0101). A drifting position estimate moves
  the box with it: the box shares the estimate and doesn't guard against
  drift; the pre-check's estimate checks do. A wrong velocity estimate makes
  a replacing move's speed off by that error. The old curve's acceleration
  isn't in the snapshot and is left out.
- **Backups:** none independent; the operator controls (ADR-0120).
- **Never:** a move approved on the floor, during the initial climb, or to a
  target outside the box; a move from rest planned faster than the envelope;
  a duration under the minimum move duration.
- **Always eventually:** a move ends at its target, or a landing or the flight
  end replaces it.

## Consequences

- Easier: a behavior names a point and never fails for speed; Fetch's states
  (ADR-0122) set deadlines from the verdict.
- Harder: the verdict and `MoveTo` change shape, so recordings change format,
  as ADR-0121 does now: build this after ADR-0121's build (#206) lands, with
  its own version bump.
- Follow-ups: build it (backlog #30, reworded); #30's adapter wording and
  renames (#210); steering mode and the rest of ADR-0005 (#211).
- Glossary, on my OK: *Fast mode* renamed *Move-to mode* (the old name
  deprecated, since code docstrings use it); *Flight box* added; *Command
  request*'s example updated.
