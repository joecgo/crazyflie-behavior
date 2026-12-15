# YYYY-MM-DD-{milestone}-{session#}-{test-name}

- **Session:** [{milestone} {session#}](../sessions/YYYY-MM-DD-{milestone}-{session#}.md)
- **Test:** calibration: Bench | Sensor characterization · safety: Failsafe low | Failsafe high | Safety validation · flight: Hover | Mapping run | Hide-and-seek
- **Environment:** [{environment}](../environments/{environment}.md), {location}, {lighting setup}. Time of day / sunlight: ___
- **Git commit:** read from each flight's recording at the debrief ([ADR-0088](../../decisions/0088-the-recorder-sits-in-the-tick-step-takes-timing-from-a-loop-callable-and-never-stops-a-flight.md))
- **Hardware:** Crazyflie 2.1+, decks: Flow / Multi-ranger, battery #
- **Firmware / cflib:** {firmware version} / {cflib version}

## Goal and pass criteria
*Written before flying.*

- Goal:
- Pass if:
- Simulator prediction, if simulated:

## During the test
*The operator's steps, in order. A test that needs something ready first (a
soft surface, a terminal) lists it here as its first step. No every-flight
checks (Joe, 2026-12-15): the program refuses a take-off on a low battery
([ADR-0051](../../decisions/0051-battery-flight-limit-and-take-off-limit.md))
and records every run by itself.*

- [ ]

## Flights

| # | What was run | Result | Data file | Notes |
|---|---|---|---|---|
| 1 | | | | |

### Measured by Joe

- Landing from the mark, forward or back (cm): ___
- Landing from the mark, left or right (cm): ___
- Exit code (the watch offers it): ___

## Post-flight notes
*From the recording, at the debrief, not at the drone.*

- Battery at rest before the flight (V):

## Observations
What happened, especially anything surprising. Include numbers.

## Sim vs real
Where the prediction matched reality and where it didn't. Optional: remove this section if there was no simulator run.

## Next
- Code changes:
- Simulator model changes:
- ADRs to write or revisit:
- Next session's goal:
