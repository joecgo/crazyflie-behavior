# 2026-12-15-airworthy-1-failsafe-high

> Drafted 2026-12-14 by Claude, before flying; the date is tentative. Goal and
> pass criteria set by Joe on 2026-12-14 ("as recommended"); observations and
> results come only from Joe or the recordings.

> Simplified on 2026-12-15 (Joe): Joe enters only each flight's landing. The
> field test app fills the exit code, the log file check reads the log, and
> Claude fills in the rest at the debrief.

- **Session:** [Airworthy 1](../sessions/2026-12-15-airworthy-1.md)
- **Test:** safety: Failsafe high
- **Environment:** [Kitchen](../environments/kitchen.md), center of the room, all lights on, at night: low light (Joe, 2026-12-14)
- **Git commit:** read from each flight's recording at the debrief ([ADR-0088](../../decisions/0088-the-recorder-sits-in-the-tick-step-takes-timing-from-a-loop-callable-and-never-stops-a-flight.md))
- **Hardware:** Crazyflie 2.1+, decks: Flow / Multi-ranger / Buzzer
- **Firmware / cflib, battery:** read from the logs and recordings at the debrief (Claude)

## Goal and pass criteria
*Written before flying.*

- Goal: the failsafe lands the drone after a hover of about 3 s at 0.5 m. No regression from First flight 6, where it landed 7 cm from
  the mark.
- Pass if (Joe, 2026-12-14, First flight 6's): the fault
  fires, the drone lands and its motors stop, within 15 cm of the mark, exit
  code 0.
  Exit code 0 means the fault fired; the log file check confirms the
  touchdown; Claude reads the 15 cm from Joe's landing at the debrief.
- Simulator prediction, if simulated: none (the mock adapter has no physics).

## During the test

- [ ] `.venv\Scripts\python -m crazyflie_behavior.programs.failsafe --crazyflie --fault-at hover`
- [ ] After it lands: `.venv\Scripts\python -m crazyflie_behavior.programs.log_file_check`. It ticks this line when it says touchdown confirmed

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
