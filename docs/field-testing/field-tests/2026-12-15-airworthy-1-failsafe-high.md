# 2026-12-15-airworthy-1-failsafe-high

> Drafted 2026-12-14 by Claude, before flying; the date is tentative. Goal and
> pass criteria set by Joe on 2026-12-14 ("as recommended"); observations and
> results come only from Joe or the recordings.

- **Session:** [Airworthy 1](../sessions/2026-12-15-airworthy-1.md)
- **Test:** safety: Failsafe high
- **Environment:** [Kitchen](../environments/kitchen.md), center of the room, all lights on, at night: low light (Joe, 2026-12-14). Time of day / sunlight: ___
- **Git commit:** read from each flight's recording at the debrief ([ADR-0088](../../decisions/0088-the-recorder-sits-in-the-tick-step-takes-timing-from-a-loop-callable-and-never-stops-a-flight.md))
- **Hardware:** Crazyflie 2.1+, decks: Flow / Multi-ranger / Buzzer, battery #: ___
- **Firmware / cflib:** ___ / 0.1.34

## Goal and pass criteria
*Written before flying.*

- Goal: the failsafe lands the drone after a hover of about 3 s at 0.5 m. No regression from First flight 6, where it landed 7 cm from
  the mark.
- Pass if (Joe, 2026-12-14, First flight 6's): the fault
  fires, the drone lands and its motors stop, within 15 cm of the mark, exit
  code 0.
  - [ ] `FAULT INJECTED: battery voltage forged`
  - [ ] Touchdown confirmed; `The drone reports not flying and isn't locked`
  - [ ] Within 15 cm: ___ cm (Joe)
- Simulator prediction, if simulated: none (the mock adapter has no physics).

## Pre-flight checklist

- [ ] Propellers undamaged, battery charged (below 3.62 V the take-off is refused, [ADR-0051](../../decisions/0051-battery-flight-limit-and-take-off-limit.md))
- [ ] Recording on (telemetry + video)

## During the test

- [ ] `.venv\Scripts\python -m crazyflie_behavior.programs.failsafe --crazyflie --fault-at hover`

## Flights

| # | What was run | Result | Data file | Notes |
|---|---|---|---|---|
| 1 | | | | |

### Measured by Joe

- Landing from the mark, forward or back (cm): ___
- Landing from the mark, left or right (cm): ___
- Exit code (PyCharm's Run window): ___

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
