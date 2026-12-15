# 2026-12-15-airworthy-1-crazyradio-unplug

> Drafted 2026-12-14 by Claude, before flying; the date is tentative. Goal and
> pass criteria set by Joe on 2026-12-14 ("as recommended"); observations and
> results come only from Joe or the recordings.

- **Session:** [Airworthy 1](../sessions/2026-12-15-airworthy-1.md)
- **Test:** calibration: Bench, with no drone: the Crazyradio unplug probe (backlog #193)
- **Environment:** the desk, with only the Crazyradio plugged in and nothing else using the radio. Time of day / sunlight: not needed
- **Git commit:** read from the first line of each pull's probe log at the debrief
- **Hardware:** Crazyradio only; no drone
- **Firmware / cflib:** read from the probe log at the debrief (Claude)

## Goal and pass criteria
*Written before flying.*

- Goal: settle what the Crazyradio's USB calls return when it's pulled out
  ([#193](../../decision-backlog.md), Joe, 2026-12-09): an empty read, which
  cflib doesn't catch and which can hang closing the radio link forever, or an
  error cflib catches.
- Pass if: no pass or fail. It records what each pull returned. An empty read
  or a blocked call means #193 needs a decision: whether closing only the
  radio link gets a time limit, and what runs past it.
- Simulator prediction, if simulated: none (no simulator for USB).

## During the test

- [ ] Only the Crazyradio plugged in; no program or PyCharm run using it
- [ ] Pull 1: run `.venv\Scripts\python tools\crazyradio_unplug_probe.py` from the repository root, pull the dongle at "unplug now", plug it back in
- [ ] Pull 2: the same
- [ ] Pull 3, optional: the same

The phone app runs only the programs in `crazyflie_behavior.programs`, so this
one runs from PyCharm or a terminal.

## Flights

| # | What was run | Result | Data file | Notes |
|---|---|---|---|---|
| 1 | | | | |

### The probe's lines

Read at the debrief from each pull's probe log in `logs/`
(`<date>_<time>_crazyradio_unplug_probe.log`), not copied by hand.

## Observations
What happened, especially anything surprising. Include numbers.

## Next
- Code changes:
- Simulator model changes:
- ADRs to write or revisit:
- Next session's goal:
