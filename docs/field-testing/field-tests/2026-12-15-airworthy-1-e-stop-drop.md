# 2026-12-15-airworthy-1-e-stop-drop

> Drafted 2026-12-15 by Claude, before flying, at Joe's request (a low hover
> and a pillow drop, in place of a check on the ground). The pass criteria
> and the 0.4 m height set by Joe on 2026-12-15, as proposed ("Keep them as
> written"); observations and results come only from Joe or the recordings.

> Simplified on 2026-12-15 (Joe): Joe enters only each flight's landing. The
> field test app fills the exit code, the log file check reads the log, and
> Claude fills in the rest at the debrief.

- **Session:** [Airworthy 1](../sessions/2026-12-15-airworthy-1.md)
- **Test:** safety: the emergency stop (`tools/emergency_stop.py`, [ADR-0038](../../decisions/0038-connecting-to-a-flying-drone.md)), first time on hardware
- **Environment:** [Kitchen](../environments/kitchen.md), center of the room, all lights on, at night: low light (Joe, 2026-12-14)
- **Git commit:** read from the hover's recording at the debrief ([ADR-0088](../../decisions/0088-the-recorder-sits-in-the-tick-step-takes-timing-from-a-loop-callable-and-never-stops-a-flight.md))
- **Hardware:** Crazyflie 2.1+, decks: Flow / Multi-ranger / Buzzer
- **Firmware / cflib, battery:** read from the logs and recordings at the debrief (Claude)

## Goal and pass criteria
*Written before flying.*

- Goal: the emergency stop stops a flying drone's motors. The script has
  never run on hardware (its "TODO: not yet run on hardware"); this answers
  its VERIFY, whether the firmware takes the packet with no full connection
  set up first. It is the rescue landing's last resort, so it is tried here
  first, over a pillow.
- Pass if (Joe, 2026-12-15, as proposed): when Joe presses Enter,
  the motors stop at once and the drone drops onto the pillow.
- Simulator prediction, if simulated: none (the script only talks to a real
  Crazyradio).

### The set-up (Claude, from the code; height kept by Joe, 2026-12-15)

- **The low hover:** the hover program at 0.4 m, the lowest height its
  `--set hover_test.take_off_height` allows (0.4-1.0 m,
  [ADR-0071](../../decisions/0071-hover-program-sets-the-take-off-height.md)).
  Lowest means the shortest drop onto the pillow. The hover is 60 s, long
  enough to kill it in the hold.
- **Freeing the Crazyradio:** the hover program holds the Crazyradio while
  it runs. The hard kill from the watch ends it with no landing, and the
  drone keeps the high-level hold with no time limit (facts register). Then
  the emergency stop opens the Crazyradio itself. Whether a second program
  could share the Crazyradio while the first still runs isn't in the facts
  register (unchecked), so the kill comes first.
- **Taking off from the pillow:** the drone takes off from the pillow's
  middle, so it drops back onto it. Sliding a pillow under it in the air
  would put hands near the propellers, and the height the Flow deck reads
  would jump by the pillow's thickness, so the drone would climb (by how the
  Flow deck measures height; unchecked in the facts register). Whether the
  take-off is steady from a soft surface is unchecked: a firm pillow, or a
  folded towel, is flatter.
- **If the motors don't stop:** the drone is still in the hold, with nothing
  running, as in the rescue landing. Joe runs the rescue landing to bring it
  down.

## Set-up

- [ ] A firm pillow lying flat on the mark, the drone on its middle
- [ ] A terminal open on the laptop with the emergency stop typed and not yet run: `.venv\Scripts\python tools\emergency_stop.py`

## During the test

- [ ] Joe starts the low hover from the watch, a hard kill run (KILL in place of STOP): `.venv\Scripts\python -m crazyflie_behavior.programs.hover --crazyflie --set hover_test.take_off_height=0.4 --set hover_test.hover_duration=60`
- [ ] After "Hovering for 60 s", KILL unlocks about 5 s later: Joe holds KILL until the watch says "Killed, no landing"
- [ ] Joe presses Enter on the emergency stop in the terminal
- [ ] If the motors don't stop: `.venv\Scripts\python -m crazyflie_behavior.programs.rescue_landing --crazyflie`
- [ ] Turn the drone off and on before the rescue landing test (unchecked whether the firmware needs it after an emergency stop)

## Flights

| # | What was run | Result | Data file | Notes |
|---|---|---|---|---|
| 1 | | | | |

### Seen by Joe

Whether the motors stopped at once and the drone dropped onto the pillow:
Claude asks Joe at the debrief and writes it in his words. The hover is
killed and the emergency stop runs in a terminal, so no exit code is
saved; Claude reads both from their logs at the debrief.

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
