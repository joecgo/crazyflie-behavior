# 2026-12-15-airworthy-1-e-stop-drop

- **Session:** [Airworthy 1](../sessions/2026-12-15-airworthy-1.md)
- **Test:** safety: the emergency stop (`tools/emergency_stop.py`, [ADR-0038](../../decisions/0038-connecting-to-a-flying-drone.md)), first time on hardware
- **Environment:** [Kitchen](../environments/kitchen.md), center of the room, all lights on, at night: low light (Joe, 2026-12-14)
- **Git commit:** 843091f
- **Hardware:** Crazyflie 2.1+, decks: Flow / Multi-ranger / Buzzer
- **Firmware / cflib:** 2026.08 / 0.1.34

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

- [x] A firm pillow lying flat on the mark, the drone on its middle
- [x] A terminal open on the laptop with the emergency stop typed and not yet run: `.venv\Scripts\python tools\emergency_stop.py`

## During the test

- [x] Joe starts the low hover from the watch, a hard kill run (KILL in place of STOP): `.venv\Scripts\python -m crazyflie_behavior.programs.hover --crazyflie --set hover_test.take_off_height=0.4 --set hover_test.hover_duration=60`
- [x] After "Hovering for 60 s", KILL unlocks about 5 s later: Joe holds KILL until the watch says "Killed, no landing"
- [x] Joe presses Enter on the emergency stop in the terminal
- [x] If the motors don't stop: `.venv\Scripts\python -m crazyflie_behavior.programs.rescue_landing --crazyflie`
- [x] Turn the drone off and on before the rescue landing test (unchecked whether the firmware needs it after an emergency stop). Joe, 2026-12-15: he didn't restart it as a test, but after the e-stop the drone couldn't launch, so he is restarting it now. That suggests the firmware needs a restart after an emergency stop. It's his report of one drone, not a checked fact. Joe saw a chirp, then nothing. Claude found the failed launch in `logs/2026-12-15_16-12-48_hover.log` (a regression hover started after the e-stop): the drone's status read "locked yes", the arm request got `success=False, is_armed=False`, and the run ended with "the drone didn't report armed within 2 s". After the restart, `logs/2026-12-15_16-13-42_hover.log` read "locked no", arm `success=True`, and took off. Whether the emergency stop caused the lock isn't shown by the logs themselves

## Flights

| # | What was run | Result | Data file | Notes |
|---|---|---|---|---|
| 1 | Hover `--set hover_test.take_off_height=0.4 --set hover_test.hover_duration=60`, hard-killed; then `tools\emergency_stop.py` | Joe: the e-stop worked and dropped it onto the pillow | `logs/2026-12-15_16-07-56_hover.log`, `recordings/2026-12-15_16-07-56_hover.jsonl` | The emergency stop prints to the terminal only, with no log file |

### Seen by Joe

**No landing distance was taken** (Joe, 2026-12-15): sliding a pillow under the
drone makes its Flow deck move the drone, so where it ended up says nothing
about the flight. The pass criterion is only that the motors stop and the
drone drops onto the pillow.

Whether the motors stopped at once and the drone dropped onto the pillow:
Joe, 2026-12-15: "that worked, the e-stop dropped it onto the pillow". The
hover is killed and the emergency stop runs in a terminal, so no exit code is
saved; Claude reads both from their logs at the debrief.

## Post-flight notes
*From the recording, at the debrief, not at the drone.*

- Battery at rest before the flight (V): 3.83 (the recording's first tick, before take-off)

## Observations
What happened, especially anything surprising. Include numbers.

**Claude's analysis of the log and recording** (not observed by Claude):

- **The emergency stop's output** (copied from Joe's terminal): "Sending the
  emergency stop to radio://0/80/2M/E7E7E7E7E7: the drone's motors will stop at
  once. Sent: the radio took every packet. Check that the motors stopped." The
  script checks that the radio took the packets, not that the motors stopped;
  that is Joe's observation above. This answers its VERIFY: it ran with no
  full connection set up first, and the radio took every packet.
- **The hover:** the recording has 401 ticks over 20.0 s. The estimate at the
  last tick was (0.034, -0.033) m at 0.404 m, the down range 0.402 m; no
  landing line (the hard kill). The stop time isn't in any log, so the drop's
  height isn't known.
- **Before take-off:** the estimate reset warned the estimate was at
  (24.47, 19.52) m moving at (0.099, -0.535) m/s on the floor ("implausible on
  the floor"). The Flow deck's image quality was 33 (under 60), as in the
  rescue landing flight.

- **The lock is the firmware's design** (debrief, 2026-12-15): an emergency
  stop in flight ends in a locked state that only a restart clears (facts
  register). So turn the drone off and on after every emergency stop.
- **The power button:** while the drone is on, its firmware acts only on a
  short press and ignores a long one (facts register). Whether that's why it
  didn't turn off isn't known.

## Next
- Code changes: none (Joe, 2026-12-15: the lock goes in the docs only).
- Simulator model changes: none.
- ADRs to write or revisit: none.
- Next session's goal: see the session doc.
