# 2026-12-15-airworthy-1-rescue-landing

> Drafted 2026-12-14 by Claude, before flying; the date is tentative. Goal and
> pass criteria set by Joe on 2026-12-14 ("as recommended"); observations and
> results come only from Joe or the recordings.

- **Session:** [Airworthy 1](../sessions/2026-12-15-airworthy-1.md)
- **Test:** safety: Rescue landing ([ADR-0038](../../decisions/0038-connecting-to-a-flying-drone.md)), first time on hardware
- **Environment:** [Kitchen](../environments/kitchen.md), center of the room, all lights on, at night: low light (Joe, 2026-12-14). Time of day / sunlight: ___
- **Git commit:** read from each flight's recording at the debrief ([ADR-0088](../../decisions/0088-the-recorder-sits-in-the-tick-step-takes-timing-from-a-loop-callable-and-never-stops-a-flight.md))
- **Hardware:** Crazyflie 2.1+, decks: Flow / Multi-ranger / Buzzer, battery #: ___
- **Firmware / cflib:** ___ / 0.1.34

## Goal and pass criteria
*Written before flying.*

- Goal (#105): the rescue landing lands a drone a stopped program left
  hovering. Built, never flown (planned in sessions 4 to 6).
- Pass if (Joe, 2026-12-14): the program connects to the
  flying drone, lands it with the normal landing and its motors stop, exit
  code 0. The landing distance is recorded, with no pass or fail on it.
- Simulator prediction, if simulated: none (the mock adapter has no physics).

## Pre-flight checklist

- [ ] Propellers undamaged, battery charged (below 3.62 V the take-off is refused, [ADR-0051](../../decisions/0051-battery-flight-limit-and-take-off-limit.md))
- [ ] Recording on (telemetry + video)
- [ ] Something soft at hand to slide under the drone, for the emergency stop

## During the test

- [ ] Joe starts the long hover from the watch, a hard kill run (KILL in place of STOP): `.venv\Scripts\python -m crazyflie_behavior.programs.hover --crazyflie --set hover_test.hover_duration=60`
- [ ] After "Hover test: at 0.50 m. Hovering for 60 s", KILL unlocks about 5 s later, with the drone in the high-level hold: Joe holds KILL until the watch says "Killed, no landing"
- [ ] The drone still hovering, Joe runs the rescue landing: `.venv\Scripts\python -m crazyflie_behavior.programs.rescue_landing --crazyflie`

- [ ] If it fails with "Still missing: position estimate" (or "velocity estimate"), or can't bring the drone down: something soft under it, then `.venv\Scripts\python tools\emergency_stop.py`

Only if the watch's kill fails: Claude's kill, then the pulled Crazyradio
(the session doc's "Fallback 1" and "Fallback 2").

## Flights

| # | What was run | Result | Data file | Notes |
|---|---|---|---|---|
| 1 | | | | |

### Measured by Joe

- Landing from the mark, forward or back (cm): ___
- Landing from the mark, left or right (cm): ___
- Exit code (PyCharm's Run window): ___
- Seconds between stopping the hover program and starting the rescue landing: ___
- How the hover program was stopped (the watch's kill, Claude's kill, or the pulled Crazyradio): ___

## Post-flight notes
*From the recording, at the debrief, not at the drone.*

- Battery at rest before the flight (V):

## Observations
What happened, especially anything surprising. Include numbers.

## Next
- Code changes:
- Simulator model changes:
- ADRs to write or revisit:
- Next session's goal:
