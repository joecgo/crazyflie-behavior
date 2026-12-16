# 2026-12-15-airworthy-1-failsafe-low

- **Session:** [Airworthy 1](../sessions/2026-12-15-airworthy-1.md)
- **Test:** safety: Failsafe low
- **Environment:** [Kitchen](../environments/kitchen.md), center of the room, all lights on, at night: low light (Joe, 2026-12-14)
- **Git commit:** 843091f
- **Hardware:** Crazyflie 2.1+, decks: Flow / Multi-ranger / Buzzer
- **Firmware / cflib:** 2026.08 / 0.1.34

## Goal and pass criteria
*Written before flying.*

- Goal: the failsafe lands the drone from the initial climb. No regression from First flight 6, where it landed 7 cm from
  the mark.
- Pass if (Joe, 2026-12-14, First flight 6's): the fault
  fires, the drone lands and its motors stop, within 15 cm of the mark, exit
  code 0.
  Exit code 0 means the fault fired; the log file check confirms the
  touchdown; Claude reads the 15 cm from Joe's landing at the debrief.
- Simulator prediction, if simulated: none (the mock adapter has no physics).

## During the test

- [x] `.venv\Scripts\python -m crazyflie_behavior.programs.failsafe --crazyflie --fault-at climb`
- [x] After it lands: `.venv\Scripts\python -m crazyflie_behavior.programs.log_file_check`. It ticks this line when it says touchdown confirmed

## Flights

| # | What was run | Result | Data file | Notes |
|---|---|---|---|---|
| 1 | `failsafe --crazyflie --fault-at climb` | Battery voltage forged to 3.00 V at 15:55:18; the safety pre-check landed it (final descent from 0.089 m); touchdown confirmed; exit code 0; landed 9 cm back, 0 sideways | `logs/2026-12-15_15-55-14_failsafe.log`, `recordings/2026-12-15_15-55-14_failsafe.jsonl` | Flow deck image quality 12 (under 60) at take-off |

### Measured by Joe

- Landing from the mark, forward or back (cm): 9 back
- Landing from the mark, left or right (cm): 0
- Exit code (the field test app fills it when the run ends): 0

## Post-flight notes
*From the recording, at the debrief, not at the drone.*

- Battery at rest before the flight (V): 3.97 (the recording's first tick, before take-off)
## Observations

None from Joe.

## Analysis (Claude, 2026-12-15)

From the log (`drafts/a1/flights.py`, not in the repository). The fault fired
0.50 s after the take-off was sent, in the initial climb, and touchdown was
confirmed 1.05 s later. Image quality read 10-21 on the floor and 129-136 by
the end of the climb: normal (session doc, "Debrief").

## Next
- Code changes: none.
- Simulator model changes: none.
- ADRs to write or revisit: none.
- Next session's goal: see the session doc.
