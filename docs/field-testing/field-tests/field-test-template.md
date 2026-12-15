# YYYY-MM-DD-{milestone}-{session#}-{test-name}

- **Session:** [{milestone} {session#}](../sessions/YYYY-MM-DD-{milestone}-{session#}.md)
- **Test:** calibration: Bench | Sensor characterization · safety: Failsafe low | Failsafe high | Safety validation · flight: Hover | Mapping run | Hide-and-seek
- **Environment:** [{environment}](../environments/{environment}.md), {location}, {lighting setup}
- **Git commit:** read from each flight's recording at the debrief ([ADR-0088](../../decisions/0088-the-recorder-sits-in-the-tick-step-takes-timing-from-a-loop-callable-and-never-stops-a-flight.md))
- **Hardware:** Crazyflie 2.1+, decks: Flow / Multi-ranger
- **Firmware / cflib, battery:** read from the logs and recordings at the debrief (Claude)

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
and records every run by itself. Nothing for the operator to read in a log
or the console (Joe, 2026-12-15): where a log has to answer something before
the next flight, a step runs `.venv\Scripts\python -m crazyflie_behavior.programs.log_file_check`,
which prints go on or wait.*

- [ ]

## Flights

| # | What was run | Result | Data file | Notes |
|---|---|---|---|---|
| 1 | | | | |

### Measured by Joe

*The landing is the operator's only entry. The field test app fills the exit
code when the run ends; Claude fills one it can't (a killed run, a terminal
run) from the log at the debrief.*

- Landing from the mark, forward or back (cm): ___
- Landing from the mark, left or right (cm): ___
- Exit code (the field test app fills it when the run ends): ___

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
