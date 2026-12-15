# 2026-12-15-airworthy-1-hover

> Drafted 2026-12-14 by Claude, before flying; the date is tentative. Goal and
> pass criteria set by Joe on 2026-12-14 ("as recommended"); observations and
> results come only from Joe or the recordings.

> Simplified on 2026-12-15 (Joe): Joe enters only each flight's landing. The
> field test app fills the exit code, the log file check reads the log, and
> Claude fills in the rest at the debrief.

- **Session:** [Airworthy 1](../sessions/2026-12-15-airworthy-1.md)
- **Test:** flight: Hover, at 0.5 m for 5 s: flight 1 the hardware check, flight 2 the regression hover with chirps
- **Environment:** [Kitchen](../environments/kitchen.md), center of the room, all lights on, at night: low light (Joe, 2026-12-14)
- **Git commit:** read from each flight's recording at the debrief ([ADR-0088](../../decisions/0088-the-recorder-sits-in-the-tick-step-takes-timing-from-a-loop-callable-and-never-stops-a-flight.md))
- **Hardware:** Crazyflie 2.1+, decks: Flow / Multi-ranger / Buzzer
- **Firmware / cflib, battery:** read from the logs and recordings at the debrief (Claude)

## Goal and pass criteria
*Written before flying.*

- Goal, flight 1 (#105): the hover thrust and the M1-M3 balance, read from
  its log by the log file check before the measured flights.
- Goal, flight 2 (*Airworthy* goal 5): no regression from First flight 6's
  hovers, which landed 8-10 cm from the mark at 0.3 m/s.
- Pass if (Joe, 2026-12-14, First flight 6's): flight 2
  takes off, hovers 5 s at 0.5 m, chirps, and lands within 15 cm of the mark,
  exit code 0. Flight 1 has no pass or fail: if the hover thrust is over about
  44,500 or M1 is more than about 5% above or below M3 (First flight 6's
  proposed limits, set by Joe on 2026-12-14), the measured flights wait.
- Simulator prediction, if simulated: none (the mock adapter has no physics).

## During the test

- [ ] Flight 1, the hardware check: `.venv\Scripts\python -m crazyflie_behavior.programs.hover --crazyflie --set hover_test.hover_duration=5 --take-off-log`
- [ ] After flight 1 lands, the hardware check's answer: `.venv\Scripts\python -m crazyflie_behavior.programs.log_file_check`. It prints go on or wait, with the numbers, and ticks this line on go on. On wait, the measured flights wait
- [ ] Flight 2, the regression hover, after both failsafes: `.venv\Scripts\python -m crazyflie_behavior.programs.hover --crazyflie --chirp --set hover_test.hover_duration=5`

The hover lasts 10 s unless `--set` says otherwise. Only the hardware
check runs `--take-off-log`; the regression hover flies without it, so
backlog #87's risk stays off the regression result (Joe, 2026-12-14).

## Flights

| # | What was run | Result | Data file | Notes |
|---|---|---|---|---|
| 1 | | | | |
| 2 | | | | |

### Measured by Joe, flight 1

- Landing from the mark, forward or back (cm): ___
- Landing from the mark, left or right (cm): ___
- Exit code (the field test app fills it when the run ends): ___

### Measured by Joe, flight 2

- Landing from the mark, forward or back (cm): ___
- Landing from the mark, left or right (cm): ___
- Exit code (the field test app fills it when the run ends): ___

## Post-flight notes
*From the recordings, at the debrief, not at the drone.*

- Flight 1, battery at rest before the flight (V):
- Flight 2, battery at rest before the flight (V):

## Observations
What happened, especially anything surprising. Include numbers.

## Next
- Code changes:
- Simulator model changes:
- ADRs to write or revisit:
- Next session's goal:
