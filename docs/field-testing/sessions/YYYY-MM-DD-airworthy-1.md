# Airworthy 1

> Plan drafted 2026-12-14 by Claude from backlog #185, #105, #155 and #193 and
> *Airworthy* goal 5 (Joe's words, in `docs/worklog.md`). Not flown yet. The
> date in this doc's name and its test logs' names is a placeholder for Joe
> to set. Everything marked **Open** is Joe's to decide before flying.

Test logs: [Crazyradio unplug](../field-tests/YYYY-MM-DD-airworthy-1-crazyradio-unplug.md),
[Hover](../field-tests/YYYY-MM-DD-airworthy-1-hover.md) (the hardware check
and the regression hover),
[Failsafe low](../field-tests/YYYY-MM-DD-airworthy-1-failsafe-low.md),
[Failsafe high](../field-tests/YYYY-MM-DD-airworthy-1-failsafe-high.md),
[Rescue landing](../field-tests/YYYY-MM-DD-airworthy-1-rescue-landing.md).

- **Milestone:** Airworthy, session 1
- **Environment:** [Kitchen](../environments/kitchen.md), center of the room, all lights on, at night: First flight 6's setup for its passing flights (**Open:** see "Low light")

## Plan
*Written before flying. The tests in order, each linked to its log.*

**Joe's goal** (*Airworthy* goal 5, 2026-12-08): no flight regresses. The
baseline is [First flight 6](2026-11-14-first-flight-6.md) (2026-11-14). The
regression suite, failsafe low, failsafe high and a 0.5 m hover for 5 s with
chirps, is flown once, at the end. *Airworthy* is done when this session
passes. Also in this session: the Crazyradio unplug bench test (#193, Joe,
2026-12-09) and First flight 6's deferred items (#105).

1. [Crazyradio unplug](../field-tests/YYYY-MM-DD-airworthy-1-crazyradio-unplug.md),
   at the desk with no drone, before any flight (#193).
2. [Hover](../field-tests/YYYY-MM-DD-airworthy-1-hover.md), flight 1: the
   hardware check in the air, 0.5 m for 5 s (#105).
3. [Failsafe low](../field-tests/YYYY-MM-DD-airworthy-1-failsafe-low.md),
   one flight.
4. [Failsafe high](../field-tests/YYYY-MM-DD-airworthy-1-failsafe-high.md),
   one flight.
5. [Hover](../field-tests/YYYY-MM-DD-airworthy-1-hover.md), flight 2: the
   regression hover, 0.5 m for 5 s with chirps.
6. [Rescue landing](../field-tests/YYYY-MM-DD-airworthy-1-rescue-landing.md),
   last: it ends with a program stopped while the drone flies (#105,
   [ADR-0038](../../decisions/0038-connecting-to-a-flying-drone.md)).

Tests 3 to 5 are the regression suite. Each test needs the ones before it to
pass (README, "Sessions and test logs").

### Why this order (proposal, Claude)

- **The unplug test first:** if a pull leaves a call blocked, closing the
  radio link can hang (#193), and the rescue landing might not get the
  Crazyradio. Knowing that before flying lets Joe decide whether to fly the
  rescue landing at all.
- **The hardware check before the suite** (#105): First flight 6 proposed it
  and never decided it. Its flight 1 reads the hover thrust and the M1-M3
  balance before the measured flights: the diagnostic block logs each motor's
  power in every flight that isn't taken over (checked in `log_blocks.py`).
  First flight 6's proposed limits, never decided: the hover thrust over
  about 44,500, or M1 more than about 5% above or below M3, and the measured
  flights wait. **Open:** the limits, and whether the check is its own flight
  or the regression hover flown first. The same numbers feed #83 and #97 (the
  thrust base); they decide nothing there by themselves.
- **The rescue landing last,** as First flight 6 planned it.

### Pass criteria (**Open:** Joe sets them)

Proposed from First flight 6's, set by Joe on 2026-11-16:

- **Failsafe low and Failsafe high:** the fault fires, the drone lands and its
  motors stop, within 15 cm of the mark, exit code 0.
- **Hover (regression):** takes off, hovers 5 s at 0.5 m, chirps, lands within
  15 cm of the mark, exit code 0.
- **Hardware check:** no pass or fail; its limits only decide whether the
  measured flights go on.
- **Rescue landing:** the program connects to the flying drone, lands it with
  the normal landing and its motors stop, exit code 0. The landing distance is
  recorded, with no pass or fail on it (the drone may have drifted while
  nothing flew it).
- **Crazyradio unplug:** no pass or fail; it records what each pull returned.

### Low light

**Open (#105):** whether the kitchen at night with its four lights on counts
as low light. First flight 6's plan read the image quality in sessions 4 and
5's hovers: 124-126 at night with all four lights on, against 131-139 in
daylight. To the Flow deck, close to daylight. The living room, where hide-and-seek is played, has two
lights and is unmeasured. Proposed: fly the baseline's setup so the results
compare, and decide the low-light question on its own.

### What to record

- For every flight: where it landed from the mark on both axes (forward or
  back, left or right, in the drone's direction at the take-off), by the tape;
  the exit code from PyCharm's Run window; the battery at rest before it.
- Each flight's log file in `logs/` and its recording in `recordings/`
  (git-ignored): keep every recording for the debrief.
- Anything changed between flights (a propeller, the battery, the light),
  with the time.

### The debrief (#155)

This is the first field session that records. In its debrief, check each
flight's recording against its text log's snapshot lines: every tick there,
the same values. If they match, remove `logger.debug("Snapshot: %s", ...)`
from the tick step and the bench program, and ADR-0034's Built becomes Yes
([ADR-0092](../../decisions/0092-cited-analysis-scripts-are-committed-to-analysis-and-the-snapshot-line-goes-after-the-first-recorded-session.md)).
If they don't match, the line stays until the recorder is fixed.

## Before the session
*Done at the desk, not at the session. If any code changes after these runs, run them again.*

- **Commit to fly:** `<hash>`
- [ ] Mock adapter run of each test's program on that commit passed:
  - [ ] `.venv\Scripts\python -m crazyflie_behavior.programs.hover --set hover_test.hover_duration=5 --take-off-log`
  - [ ] `.venv\Scripts\python -m crazyflie_behavior.programs.failsafe --fault-at climb`
  - [ ] `.venv\Scripts\python -m crazyflie_behavior.programs.failsafe --fault-at hover`
  - [ ] `.venv\Scripts\python -m crazyflie_behavior.programs.hover --chirp --set hover_test.hover_duration=5`
  - [ ] `.venv\Scripts\python -m crazyflie_behavior.programs.rescue_landing`
- [ ] How PyCharm's Stop ends the hover program, checked with the mock adapter ([ADR-0027](../../decisions/0027-operator-controls.md) left it unchecked): a stop request and a landing in the log, or the log just ends. The rescue landing test needs a program that ends with no landing.
- [ ] Laptop on the charger, high-performance power plan (#70, as in First flight 6)
- [ ] Joe's code review of what's new since the last entry in `REVIEW.md`'s "My reviews", or his call to fly without one

## Results
*From the operator or the recordings, never from an AI. One line per test: passed, failed or not flown.*

## Next session
*What the results decide: another session, or the milestone is done.*
