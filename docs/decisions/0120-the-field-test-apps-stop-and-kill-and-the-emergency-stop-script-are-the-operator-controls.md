# 0120: The field test app's STOP and KILL and the emergency-stop script are the operator controls

- **Status:** Accepted. Partly supersedes [ADR-0013](0013-operator-kill-switch.md) (the kill switch inside the program) and [ADR-0027](0027-operator-controls.md) (the hotkeys, the PS5 controller, "land now", "hover" and the kill latch). Closes backlog #108 (closed) and #111 (closed).
- **Date:** 2026-12-16
- **Origin:** My idea: the field test app works and is built, so it replaces what ADR-0013 and ADR-0027 planned; no "hover" command.

## Context

ADR-0013 planned a kill switch inside the program, on its own thread, that
cuts the motors with one press. ADR-0027 planned Windows hotkeys, an
optional PS5 controller, "land now", "hover" and a kill latch. None of it was
built (backlog #108 (closed), #111 (closed)). Meanwhile the field test app,
on the watch, ran every Airworthy 1 test
([session](../field-testing/sessions/2026-12-15-airworthy-1.md)).

## Options considered

- **A. Build ADR-0013 and ADR-0027 as planned:** one-press kill and a hover
  command, but new code, a new dependency (pygame) and Windows-only hotkeys.
- **B. The field test app as built:** nothing to build; the kill takes two
  steps and there is no hover.

## Decision

Option B.

- **STOP** in the field test app stops the program, so a flying drone lands
  first (ADR-0083). It is the normal way to stop, in place of "land now".
- **KILL** (a hard kill run, held 1.5 s) ends the program's processes with no
  landing. The drone keeps its last hold until the rescue landing or
  `tools/emergency_stop.py` brings it down; the script cuts the motors at
  once. Together they are the kill switch.
- **No "hover" command, no hotkeys, no PS5 controller and no kill latch.**
  After an emergency stop the drone lock still refuses to fly until the drone
  restarts.
- **Still in force:** ADR-0013's narrow exception (`emergency_stop()` is the
  one command that bypasses the safety layer) and ADR-0027's `tools/` script
  and no dead-man mode.

## Failure modes

- **Inputs:** the watch, its bridge and the laptop. If the app can't reach
  the program, the fallbacks are a kill by Claude and pulling the Crazyradio
  ([Airworthy 1](../field-testing/sessions/2026-12-15-airworthy-1.md)).
- **Backups:** the kill shares the radio with everything else: with the link
  gone, nothing from the PC reaches the drone.
- **Never:** a flight after an emergency stop without a restart (the drone
  lock).
- **Always eventually:** STOP ends landed with the motors off; KILL followed
  by the script ends with the motors off and the drone locked.

## Consequences

- Risk accepted: a kill is two steps, so it is slower than ADR-0013's one
  press, and the drone hovers on its last hold in between.
- The glossary's *Operator controls*, *Kill switch* and *Kill latch* need
  updating to match.
