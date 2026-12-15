# 2026-12-15-airworthy-1-rescue-landing

> Drafted 2026-12-14 by Claude, before flying; the date is tentative. Goal and
> pass criteria set by Joe on 2026-12-14 ("as recommended"); observations and
> results come only from Joe or the recordings.

- **Session:** [Airworthy 1](../sessions/2026-12-15-airworthy-1.md)
- **Test:** safety: Rescue landing ([ADR-0038](../../decisions/0038-connecting-to-a-flying-drone.md)), first time on hardware
- **Environment:** [Kitchen](../environments/kitchen.md), center of the room, all lights on, at night: low light (Joe, 2026-12-14). Time of day / sunlight: ___
- **Git commit:** `<hash>` (must be committed before flying)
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

- [ ] Code committed, hash recorded above, the same commit as the session doc's mock runs
- [ ] Propellers undamaged, battery charged (voltage: ___; below 3.62 V the take-off is refused, [ADR-0051](../../decisions/0051-battery-flight-limit-and-take-off-limit.md))
- [ ] Flight area clear of people and pets
- [ ] E-stop tested on the ground this session
- [ ] Recording on (telemetry + video)
- [ ] Something soft at hand to slide under the drone, for the emergency stop

## During the test

- [ ] Joe starts a long hover from a terminal, not a run button: `.venv\Scripts\python -m crazyflie_behavior.programs.hover --crazyflie --set hover_test.hover_duration=60`
- [ ] Claude, in a Claude Code session on the laptop, finds the hover program's process ids at once and tells Joe it's ready (see the session doc's "The rescue landing's set-up")
- [ ] Joe waits for "Hover test: at 0.50 m. Hovering for 60 s", then about 5 s more, so the drone is in the high-level hold, and says "kill the hover"
- [ ] Claude runs `taskkill /F` on those process ids only, and nothing else
- [ ] The drone still hovering, Joe runs the rescue landing: `.venv\Scripts\python -m crazyflie_behavior.programs.rescue_landing --crazyflie`
- [ ] Fallback, only if the kill can't be done: Joe pulls the Crazyradio during the hold, and the session doc's "Fallback: pulling the Crazyradio" says what comes next
- [ ] If it fails with "Still missing: position estimate" (or "velocity estimate"), or can't bring the drone down: something soft under it, then `.venv\Scripts\python tools\emergency_stop.py`

## Flights

| # | What was run | Result | Data file | Notes |
|---|---|---|---|---|
| 1 | | | | |

### Measured by Joe

- Landing from the mark, forward or back (cm): ___
- Landing from the mark, left or right (cm): ___
- Exit code (PyCharm's Run window): ___
- Seconds between stopping the hover program and starting the rescue landing: ___
- How the hover program was stopped (the kill, or the fallback's pulled Crazyradio): ___

## Observations
What happened, especially anything surprising. Include numbers.

## Next
- Code changes:
- Simulator model changes:
- ADRs to write or revisit:
- Next session's goal:
