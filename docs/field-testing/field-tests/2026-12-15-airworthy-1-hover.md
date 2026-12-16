# 2026-12-15-airworthy-1-hover

- **Session:** [Airworthy 1](../sessions/2026-12-15-airworthy-1.md)
- **Test:** flight: Hover, at 0.5 m for 5 s: flight 1 the hardware check, flight 2 the regression hover with chirps
- **Environment:** [Kitchen](../environments/kitchen.md), center of the room, all lights on, at night: low light (Joe, 2026-12-14)
- **Git commit:** 843091f
- **Hardware:** Crazyflie 2.1+, decks: Flow / Multi-ranger / Buzzer
- **Firmware / cflib:** 2026.08 / 0.1.34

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

- [x] Flight 1, the hardware check: `.venv\Scripts\python -m crazyflie_behavior.programs.hover --crazyflie --set hover_test.hover_duration=5 --take-off-log`
- [x] After flight 1 lands, the hardware check's answer: `.venv\Scripts\python -m crazyflie_behavior.programs.log_file_check`. It prints go on or wait, with the numbers, and ticks this line on go on. On wait, the measured flights wait
- [x] Flight 2, the regression hover, after both failsafes: `.venv\Scripts\python -m crazyflie_behavior.programs.hover --crazyflie --chirp --set hover_test.hover_duration=5`

The hover lasts 10 s unless `--set` says otherwise. Only the hardware
check runs `--take-off-log`; the regression hover flies without it, so
backlog #87's risk stays off the regression result (Joe, 2026-12-14).

## Flights

| # | What was run | Result | Data file | Notes |
|---|---|---|---|---|
| 1 | Hardware check: `hover --crazyflie --set hover_test.hover_duration=5 --take-off-log` | Hovered at 0.51 m for 5 s; touchdown confirmed; exit code 0; log file check: wait (M1 vs M3 -6.0%) | `logs/2026-12-15_15-50-01_hover.log`, `recordings/2026-12-15_15-50-01_hover.jsonl` | Joe flew on past the wait (session doc) |
| 2 | Regression hover: `hover --crazyflie --chirp --set hover_test.hover_duration=5` | Hovered at 0.51 m for 5 s; touchdown confirmed; exit code 0; landed about 25.5 cm from the mark, over the 15 cm criterion; log file check: wait (M1 vs M3 -9.5%) | `logs/2026-12-15_15-52-58_hover.log`, `recordings/2026-12-15_15-52-58_hover.jsonl` | First attempt, 2026-12-15 15:52: landed about 25.5 cm from the mark (18 cm back, 18 cm right, Joe's entry then). Joe thinks a battery adjustment threw it off, and reflew it (next row). |
| 2 (refly) | The same command | Hovered at 0.51 m for 5 s; touchdown confirmed (16:13:59.6); Joe's landing below: 4 cm back, 3 cm left, about 5 cm from the mark; log file check: hover thrust 43,531, M1 vs M3 -7.1%, wait | `logs/2026-12-15_16-13-42_hover.log`, `recordings/2026-12-15_16-13-42_hover.jsonl` | A start at 16:12:48 failed before take-off: the drone was locked after the e-stop (see the e-stop test log) |

### Measured by Joe, flight 1

- Landing from the mark, forward or back (cm): 5 forward
- Landing from the mark, left or right (cm): 0
- Exit code (the field test app fills it when the run ends): 0

### Measured by Joe, flight 2

- Landing from the mark, forward or back (cm): 4 back
- Landing from the mark, left or right (cm): 3 left
- Exit code (the field test app fills it when the run ends): 0

## Post-flight notes
*From the recordings, at the debrief, not at the drone.*

- Flight 1, battery at rest before the flight (V): 4.05 (the recording's first tick, before take-off)
- Flight 2, battery at rest before the flight (V): 3.77 for the refly (the same; 4.02 for the first attempt, `15-52-58`)
## Observations
What happened, especially anything surprising. Include numbers.

**Joe, 2026-12-15, after the refly (flight 2):** the power button wouldn't
turn the drone off after the last hover flight, although everything had worked
perfectly as far as he is aware. He had to unplug the battery again (it also
wouldn't turn off after the rescue landing flight; see that test log).

**Claude, from the refly's recording** (not observed): the last tick's status
reads armed yes, flying no, can arm no, crashed no, tumbled no, locked no. The
run's log ends "Hover test: done." with no error. Nothing in the log shows why
the power button didn't respond.

## Analysis (Claude, 2026-12-15)

From the logs, not observations. Scripts: `drafts/a1/flights.py` and
`drafts/a1/sideways.py` (not in the repository), on the three logs in the
Flights table. Hover means the whole hover, from "Hovering for 5 s" to the
landing.

| Flight | Height, mean (m) | Hover thrust | M1 vs M3 | Image quality: floor, hover | Furthest from the take-off point: climb, hover (cm, by the estimate) | Moved in the landing (cm, by the estimate) |
|---|---|---|---|---|---|---|
| 1 | 0.510 | 42,786 | -6.0% | 35, 123 | 10, 11 | 12 forward, 4 left |
| 2, first attempt | 0.512 | 42,870 | -9.5% | 26, 123 | 26, 15 | 10 back, 19 right |
| 2, refly | 0.509 | 43,531 | -7.1% | 34, 125 | 3, 4 | 3 back, 3 left |

- **The height is right.** This log first said 0.40 and 0.41 m: that's the
  program's line as the hover starts, with the drone still climbing. Corrected
  above.
- **The first attempt was off from the start,** not only at the landing: it
  slid furthest in the climb, hovered 10-15 cm from its take-off point, then
  moved back and right in the landing. It also has the session's largest
  M1-M3 difference. That fits Joe's battery change (a weight off center), but
  one flight can't show the cause.
- **The landing moves the drone,** as
  [ADR-0073](../../decisions/0073-landing-drift-accepted-25-cm-clearance.md)
  accepts with 25 cm of clearance. The first attempt's 25.5 cm is just past
  that.

## Next
- Code changes: the log file check warns past 8% between M1 and M3 and waits
  past 10%, instead of waiting past 5% (Joe, 2026-12-15).
- Simulator model changes: none.
- ADRs to write or revisit: none.
- Next session's goal: see the session doc.
