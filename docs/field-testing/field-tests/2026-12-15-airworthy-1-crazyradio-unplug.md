# 2026-12-15-airworthy-1-crazyradio-unplug

- **Session:** [Airworthy 1](../sessions/2026-12-15-airworthy-1.md)
- **Test:** calibration: Bench, with no drone: the Crazyradio unplug probe (backlog #193)
- **Environment:** the desk, with only the Crazyradio plugged in and nothing else using the radio. Time of day / sunlight: not needed
- **Git commit:** 843091f
- **Hardware:** Crazyradio only; no drone
- **Firmware / cflib:** 2026.08 / 0.1.34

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

- [x] Only the Crazyradio plugged in; no program or PyCharm run using it
- [x] Pull 1: run `.venv\Scripts\python tools\crazyradio_unplug_probe.py` from the repository root, pull the dongle at "unplug now", plug it back in
- [x] Pull 2: the same
- [x] Pull 3, optional: the same

The phone app runs only the programs in `crazyflie_behavior.programs`, so this
one runs from PyCharm or a terminal.

## Flights

| # | What was run | Result | Data file | Notes |
|---|---|---|---|---|
| 1 | `tools\crazyradio_unplug_probe.py`, pull 1 | 3 `USBError`s, then every write returned 0 and every read returned 0 bytes; no call blocked | `logs/2026-12-15_15-42-38_crazyradio_unplug_probe.log` | |
| 2 | The same, pull 2 | The same | `logs/2026-12-15_15-43-13_crazyradio_unplug_probe.log` | |
| 3 | The same, pull 3 | The same | `logs/2026-12-15_15-43-36_crazyradio_unplug_probe.log` | |

### The probe's lines

Read at the debrief from each pull's probe log in `logs/`
(`<date>_<time>_crazyradio_unplug_probe.log`), not copied by hand.

| Pull | "unplug now" | First calls after it | Then | Slowest call |
|---|---|---|---|---|
| 1 | call 3928, t = 7.78 s | `USBError`: "A device attached to the system is not functioning" (read, write), then "The I/O operation has been aborted…" (read) | Writes returned 0, reads returned 0 bytes, to the log's end at 10.80 s | 16 ms |
| 2 | call 1355, t = 2.38 s | `USBError`: the same message (write, read), then the aborted one (write) | Same, to 5.38 s | 47 ms |
| 3 | call 1954, t = 3.45 s | `USBError`: the same message (read, write), then the aborted one (read) | Same, to 6.50 s | 172 ms |

The probe only wrote and read; it never closed the radio link, so the log
doesn't say whether closing it hangs (backlog #193).

## Observations

None from Joe.

## Analysis (Claude, 2026-12-15)

**Closing it hangs.** The 0-byte reads are the answer cflib doesn't catch.
With a fake dongle giving the probe's answers to cflib's real threads
(`drafts/a1/unplug_hang.py`, not in the repository), its Shared Radio thread
ended with an `IndexError`, the second command after the unplug took 2 s and
reported the lost link, and closing the radio link hadn't returned after 10 s.
Not tried with the real Crazyradio and the project's programs.

## Next
- Code changes: none.
- Simulator model changes: none.
- ADRs to write or revisit: [ADR-0119](../../decisions/0119-closing-only-the-radio-link-keeps-no-time-limit-and-an-unplug-means-ending-the-program-by-hand.md)
  (Joe, 2026-12-15): the close keeps no time limit, and the field-testing
  README says what to do after an unplug.
- Next session's goal: see the session doc.
