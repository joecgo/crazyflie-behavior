# 2026-12-15-airworthy-1-rescue-landing

- **Session:** [Airworthy 1](../sessions/2026-12-15-airworthy-1.md)
- **Test:** safety: Rescue landing ([ADR-0038](../../decisions/0038-connecting-to-a-flying-drone.md)), first time on hardware
- **Environment:** [Kitchen](../environments/kitchen.md), center of the room, all lights on, at night: low light (Joe, 2026-12-14)
- **Git commit:** 843091f
- **Hardware:** Crazyflie 2.1+, decks: Flow / Multi-ranger / Buzzer
- **Firmware / cflib:** 2026.08 / 0.1.34

## Goal and pass criteria
*Written before flying.*

- Goal (#105): the rescue landing lands a drone a stopped program left
  hovering. Built, never flown (planned in sessions 4 to 6).
- Pass if (Joe, 2026-12-14): the program connects to the
  flying drone, lands it with the normal landing and its motors stop, exit
  code 0. The landing distance is recorded, with no pass or fail on it.
- Simulator prediction, if simulated: none (the mock adapter has no physics).

## Set-up

- [x] Something soft at hand to slide under the drone, for the emergency stop

## During the test

- [x] Joe starts the long hover from the watch, a hard kill run (KILL in place of STOP): `.venv\Scripts\python -m crazyflie_behavior.programs.hover --crazyflie --set hover_test.hover_duration=60`
- [x] After "Hover test: at 0.50 m. Hovering for 60 s", KILL unlocks about 5 s later, with the drone in the high-level hold: Joe holds KILL until the watch says "Killed, no landing"
- [x] The drone still hovering, Joe runs the rescue landing: `.venv\Scripts\python -m crazyflie_behavior.programs.rescue_landing --crazyflie`
- [x] After it lands: `.venv\Scripts\python -m crazyflie_behavior.programs.log_file_check`. It ticks this line when it says touchdown confirmed

- [x] If the rescue landing ends with an error (the watch shows an exit code that isn't 0) or can't bring the drone down: something soft under it, then `.venv\Scripts\python tools\emergency_stop.py`

Only if the watch's kill fails: Claude's kill, then the pulled Crazyradio
(the session doc's "Fallback 1" and "Fallback 2").

## Flights

| # | What was run | Result | Data file | Notes |
|---|---|---|---|---|
| 1 | Hover `--set hover_test.take_off_height=0.4 --set hover_test.hover_duration=60`, hard-killed; rescue landing run twice | See Observations | `logs/2026-12-15_15-58-23_hover.log`, `logs/2026-12-15_15-58-55_rescue_landing.log`, `logs/2026-12-15_15-59-05_rescue_landing.log` (recordings of the same names in `recordings/`) | Joe: this is the flight he made for this test. An earlier hover at 15:57:55 was refused at take-off (estimate moving on the floor, 0.051 m/s against 0.05) and never flew |
| 2 | Reflight for the exit code: hover `--set hover_test.hover_duration=60`, hard-killed; rescue landing | Joe: worked, landed about 4 cm back, right; Claude from the logs: the rescue landing took over with no estimate reset, final descent from 0.143 m, touchdown confirmed at 16:25:17.8, no crash or tumble line | `logs/2026-12-15_16-24-49_hover.log`, `logs/2026-12-15_16-25-12_rescue_landing.log` (and recordings) | Flow deck image quality 27 at take-off; battery 3.19 V at the rescue landing, which also failed the safety pre-check ("battery at 3.19 V (land below 3.20 V)"), the landing already underway |
| 3 | The same, second reflight | Joe: worked, about the same landing; Claude from the logs: final descent from 0.146 m, touchdown confirmed at 16:26:07.7, no crash or tumble line | `logs/2026-12-15_16-25-41_hover.log`, `logs/2026-12-15_16-26-02_rescue_landing.log` (and recordings) | Flow deck image quality 24 at take-off; battery 3.21 V at the rescue landing |

### Measured by Joe

- Landing from the mark, first flight (the tumble): none taken (Joe, 2026-12-15). A pillow slid under the drone makes the Flow deck move it, so the landing's position means nothing there.
- Landing from the mark, reflights (rows 2 and 3): Joe, 2026-12-15, "4cm back right", about the same both times (he gave no separate right figure).
- Exit code (the field test app fills it when the run ends): 0. Joe flew the reflight twice because he forgot to check the code on the first; both worked and landed about the same.

## Post-flight notes
*From the recording, at the debrief, not at the drone.*

- Battery at rest before the flight (V): 3.93 (the recording's first tick, before take-off); reflights: 3.74 and 3.71

## Observations
What happened, especially anything surprising. Include numbers.

**Joe's account** (2026-12-15, in his words as told to Claude): the drone flew
off sideways on take-off, then wasn't landing, eventually landed and took a
small tumble off the side of the pillow. He couldn't turn the drone off after
and unplugged the battery. Exit code 0 came from a reflight (rows 2 and 3).

**Claude's analysis of the logs and recordings** (not observed by Claude; the
numbers are from the whole recording of the hover, 10.15 s, and the rescue
landing logs):

- **Before take-off:** at 15:58:25 the estimate reset warned the estimate was
  at (2.51, 0.28) m moving at (0.245, -0.405) m/s on the floor ("implausible
  on the floor"). At take-off the Flow deck's image quality was 33, under the
  low-light limit of 60. That's normal on the floor, in any light; the plan's
  124 to 126 is for the hover (session doc, "Debrief"). The code warned: "the take-off may drift sideways until flow
  arrives".
- **In the air:** the estimate stayed within about 0.2 m of the mark and held
  0.40 to 0.42 m from 5.4 s on. The range readings changed a lot during the
  1.5 s climb (left 0.17 m to 1.9 m, front 0.21 m to about 0.9 m). Whether
  that is sideways travel or rising above objects isn't settled by the
  recording. Battery: 3.93 V at rest, 3.39 V at take-off, about 3.46 V in the
  hover.
- **The kill:** the hover's log ends at 15:58:36 with no landing line, about
  9 s after "Hovering for 60 s" (15:58:27.6). The drone kept its high-level
  hold.
- **The first rescue landing** (15:58:55) was stopped by an interrupt signal
  before the tick loop started; it closed the radio link only and landed
  nothing. The field test app's Stop sent it, 2.2 s after the start (the app's
  `bridge.log`); Joe, 2026-12-15: an accident. The drone kept hovering until
  the second run, which fits Joe's "wasn't landing, eventually landed".
- **The second rescue landing** (15:59:05) took over with no estimate reset,
  sent Land at 15:59:08.8, began the final descent from 0.147 m, and confirmed
  touchdown at 15:59:10.7 (motors stopped). At 15:59:11.1 the safety pre-check
  failed: the drone reports a crash and a tumble.
- **The exit code** of the first flight's second run was 0 too (`bridge.log`).
- **The tumble** came 0.4 s after the touchdown was confirmed and the motors
  stopped, and fits Joe's "small tumble off the side of the pillow". No code
  change: the reflights, with no pillow, landed clean.

## Next
- Code changes: none.
- Simulator model changes: none.
- ADRs to write or revisit: none.
- Next session's goal: see the session doc.
