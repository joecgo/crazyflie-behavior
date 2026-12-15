# 2026-12-15-airworthy-1-rescue-landing

> Drafted 2026-12-14 by Claude, before flying; the date is tentative. Goal and
> pass criteria set by Joe on 2026-12-14 ("as recommended"); observations and
> results come only from Joe or the recordings.

> Simplified on 2026-12-15 (Joe): Joe enters only each flight's landing. The
> field test app fills the exit code, the log file check reads the log, and
> Claude fills in the rest at the debrief.

- **Session:** [Airworthy 1](../sessions/2026-12-15-airworthy-1.md)
- **Test:** safety: Rescue landing ([ADR-0038](../../decisions/0038-connecting-to-a-flying-drone.md)), first time on hardware
- **Environment:** [Kitchen](../environments/kitchen.md), center of the room, all lights on, at night: low light (Joe, 2026-12-14)
- **Git commit:** read from each flight's recording at the debrief ([ADR-0088](../../decisions/0088-the-recorder-sits-in-the-tick-step-takes-timing-from-a-loop-callable-and-never-stops-a-flight.md))
- **Hardware:** Crazyflie 2.1+, decks: Flow / Multi-ranger / Buzzer
- **Firmware / cflib, battery:** read from the logs and recordings at the debrief (Claude)

## Goal and pass criteria
*Written before flying.*

- Goal (#105): the rescue landing lands a drone a stopped program left
  hovering. Built, never flown (planned in sessions 4 to 6).
- Pass if (Joe, 2026-12-14): the program connects to the
  flying drone, lands it with the normal landing and its motors stop, exit
  code 0. The landing distance is recorded, with no pass or fail on it.
- Simulator prediction, if simulated: none (the mock adapter has no physics).

## Set-up

- [ ] Something soft at hand to slide under the drone, for the emergency stop

## During the test

- [ ] Joe starts the long hover from the watch, a hard kill run (KILL in place of STOP): `.venv\Scripts\python -m crazyflie_behavior.programs.hover --crazyflie --set hover_test.hover_duration=60`
- [ ] After "Hover test: at 0.50 m. Hovering for 60 s", KILL unlocks about 5 s later, with the drone in the high-level hold: Joe holds KILL until the watch says "Killed, no landing"
- [ ] The drone still hovering, Joe runs the rescue landing: `.venv\Scripts\python -m crazyflie_behavior.programs.rescue_landing --crazyflie`
- [ ] After it lands: `.venv\Scripts\python -m crazyflie_behavior.programs.log_file_check`. It ticks this line when it says touchdown confirmed

- [ ] If the rescue landing ends with an error (the watch shows an exit code that isn't 0) or can't bring the drone down: something soft under it, then `.venv\Scripts\python tools\emergency_stop.py`

Only if the watch's kill fails: Claude's kill, then the pulled Crazyradio
(the session doc's "Fallback 1" and "Fallback 2").

## Flights

| # | What was run | Result | Data file | Notes |
|---|---|---|---|---|
| 1 | | | | |

### Measured by Joe

- Landing from the mark, forward or back (cm): ___
- Landing from the mark, left or right (cm): ___
- Exit code (the field test app fills it when the run ends): ___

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
