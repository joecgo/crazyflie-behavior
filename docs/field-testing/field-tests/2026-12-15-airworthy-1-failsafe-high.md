# 2026-12-15-airworthy-1-failsafe-high

- **Session:** [Airworthy 1](../sessions/2026-12-15-airworthy-1.md)
- **Test:** safety: Failsafe high
- **Environment:** [Kitchen](../environments/kitchen.md), center of the room, all lights on, at night: low light (Joe, 2026-12-14)
- **Git commit:** 843091f
- **Hardware:** Crazyflie 2.1+, decks: Flow / Multi-ranger / Buzzer
- **Firmware / cflib:** 2026.08 / 0.1.34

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

- [x] `.venv\Scripts\python -m crazyflie_behavior.programs.failsafe --crazyflie --fault-at hover`
- [x] After it lands: `.venv\Scripts\python -m crazyflie_behavior.programs.log_file_check`. It ticks this line when it says touchdown confirmed

## Flights

| # | What was run | Result | Data file | Notes |
|---|---|---|---|---|
| 1 | `failsafe --crazyflie --fault-at hover` | Battery voltage forged to 3.00 V at 15:56:25; the safety pre-check landed it (final descent from 0.116 m); touchdown confirmed; exit code 0; landed 7 cm back, 12 cm right (about 13.9 cm) | `logs/2026-12-15_15-56-17_failsafe.log`, `recordings/2026-12-15_15-56-17_failsafe.jsonl` | Flow deck image quality 13 (under 60) at take-off |

### Measured by Joe

- Landing from the mark, forward or back (cm): 7 back
- Landing from the mark, left or right (cm): 12 right
- Exit code (the field test app fills it when the run ends): 0

## Post-flight notes
*From the recording, at the debrief, not at the drone.*

- Battery at rest before the flight (V): 3.96 (the recording's first tick, before take-off)
## Observations

None from Joe.

## Analysis (Claude, 2026-12-15)

From the log (`drafts/a1/flights.py` and `drafts/a1/sideways.py`, not in the
repository). It hovered at 0.514 m (mean) for 3.0 s, within 7.4 cm of its
take-off point by the estimate. The landing then moved it 10 cm right by the
estimate; Joe measured 12 cm right. Image quality read 9-14 on the floor and
116 in the hover: normal (session doc, "Debrief").

## Next
- Code changes: none.
- Simulator model changes: none.
- ADRs to write or revisit: none.
- Next session's goal: see the session doc.
