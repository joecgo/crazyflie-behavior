# Field testing

> **Status, updated 2027-01-01:** a vertical slice: two rooms (the living
> room and the kitchen), working toward hide-and-seek. Pass criteria are light for now. First
> hardware session on 2026-11-04 ([First flight 1](sessions/2026-11-04-first-flight-1.md)):
> the Bench; Failsafe high with the forged fault; a 60 s Hover through the
> project's own code. Touchdown was confirmed in every landing, but the drone
> slid near the floor, where the Flow deck's flow goes bad: take-off and
> landing now cross that bad-flow zone level
> ([ADR-0048](../decisions/0048-level-through-the-bad-flow-zone.md), not built
> yet). After dark the Flow deck needed a flashlight. Failsafe low still needs
> a run on a charged battery, and now fires its fault during the initial climb, not at 0.1 m
> ([ADR-0049](../decisions/0049-failsafe-low-fires-its-fault-during-the-initial-climb.md)). The rescue landing and the
> emergency-stop script are built
> ([ADR-0038](../decisions/0038-connecting-to-a-flying-drone.md)), and first
> flown in Airworthy 1. [First flight 3](sessions/2026-11-09-first-flight-3.md)
> (2026-11-09, low light): Failsafe low passed, and the drone re-armed with
> no power cycle. Failsafe high and the Hover failed. In Take-off speeds only
> 0.4 m/s climbed out of ground effect, and the two flights that reached
> 0.5 m were landed by the safety layer's velocity uncertainty limit about 1 s
> into the hover. Backlog #78 (closed) to #81 decide what comes next.
> [First flight 4](sessions/2026-11-12-first-flight-4.md) (2026-11-12; Bench,
> Window bench and the failsafes in daylight, the rest at night): the Bench
> passed (Joe). Failsafe low landed 20 cm from the mark and Failsafe high was landed at
> 0.26 m, 59 cm from it in the initial climb, so its fault never fired. A spare propeller on
> M1 and three propeller tests: M2 and M4 vibrate most (#83, closed). Take-off speeds:
> all three speeds (0.1, 0.2, 0.4 m/s) reached the hover and landed 3.5-9 cm from the mark,
> one flight each. The 60 s Hover completed, but the battery fell from 3.76 V
> to the 3.20 V landing limit. The Multi-ranger probably doesn't see window
> glass (Joe's assumption). Analysis of its logs (2026-11-13): the thrust base
> of 43,000 fixed the slow climbs, the new M1 propeller balanced the take-off,
> and the landing approach ends about 10 cm above the final descent height
> (backlog #93, closed). [First flight 5](sessions/2026-11-13-first-flight-5.md)
> (2026-11-13, daylight, no plan written before flying): eight Hover flights
> at 0.4 m/s, all hovered and landed, generally 7-15 cm from the mark; a fail
> (Joe: "propeller issues"). The motor balance changed from flight to flight,
> the hover took 3-7% more thrust than the thrust base, the climb pauses at
> about 0.3 m, and M4's propeller test vibration jumped (#83, closed). That puts the
> drone's hardware first: one time-boxed pass, new propellers on all four
> motors, before session 6's 5 cm flights (Joe, #83, closed). [First flight 6](sessions/2026-11-14-first-flight-6.md)
> (2026-11-14; daylight, then night): new propellers on M4 and M2 and the M1
> motor replaced balanced the sides. Hovers at 0.2 m/s final descent landed
> 7-16 cm from the mark, mostly toward the back; at 0.3 m/s both failsafes and
> hovers at 0.5, 0.75 and 1.0 m (one flight each) landed 7-10 cm back right.
> The final descent is now 0.3 m/s
> ([ADR-0072](../decisions/0072-final-descent-0-3-m-per-s.md)). The 5 cm goal
> was not met and is dropped, so First flight is done: the landings drift
> because the firmware restarts the controller's trim when the level final
> descent starts, and a landing target needs 25 cm clear in every direction
> ([ADR-0073](../decisions/0073-landing-drift-accepted-25-cm-clearance.md)).
> [Airworthy 1](sessions/2026-12-15-airworthy-1.md) (2026-12-15, night): both
> failsafes and the regression hover (on its refly; the first landed 25.5 cm
> out) met their criteria, the emergency stop dropped the drone onto a pillow,
> and the rescue landing landed a drone a killed program left hovering, so
> *Airworthy* passes (Joe). The recordings match the text logs. An unplugged
> Crazyradio hangs the program
> ([ADR-0119](../decisions/0119-closing-only-the-radio-link-keeps-no-time-limit-and-an-unplug-means-ending-the-program-by-hand.md)).
> From Airworthy 1 on, test logs have
> no every-flight checks: each flight notes its landing distance and exit
> code, and the battery and commit are read from its recording (Joe,
> 2026-12-15). The operator reads no log and fills no blank but the landing:
> the field test app fills the exit code, the log file check program reads a
> log when the next flight depends on it, and Claude fills in the rest at the
> debrief (Joe, 2026-12-15). Every climb and landing now streams setpoints all
> the way (#217, built 2027-01-01, not flown yet), so if the program hangs or the
> link is lost during one, the motors cut after about 2 s. Only a final descent
> without a down range distance goes on to the floor by itself.

Real flights are where the design gets proven or broken. This folder is the
record: every field test gets a test log and every session a session doc,
every test log ties back to an exact code version, and every surprise feeds
back into the design. That record, the
progression from "can it hover" to "it plays hide-and-seek in the living
room", is the portfolio story.

## The iteration loop

```
   ┌─► Plan ──► Rehearse ──► Fly ──► Record ──► Analyze ──┐
   │   (goal,    (mock run,    (follow    (recording,  (prediction vs
   │   steps)     sim if used) steps)      notes)       real, surprises)
   └──────────────── Change: code, sim model, or ADR ◄────┘
```

1. **Plan.** Write the test log's *Goal* and *Pass criteria* before flying.
2. **Rehearse.** The same code runs on the mock adapter first, so a plain bug
   fails on the desk, not in the air. These runs are done before the session,
   on the commit that will fly, and listed in the session doc's *Before the
   session*; if any code changes after them, they run again. A simulator run
   is optional.
3. **Fly.** Follow each test log's steps. One variable changes per session.
4. **Record.** The program writes each run's recording and log. Per flight,
   the operator enters only the landing distance from the mark, during the
   session; the field test app saves the exit code. The operator never reads
   a log or the console: a script (the log file check) or Claude does.
5. **Analyze.** Compare with what was predicted. When the simulator was used,
   the **sim-to-real gap** is the most interesting thing to write about.
6. **Change.** Fix code, improve the simulator's noise and drift model from the
   recorded data, or write an ADR if a design assumption was wrong. Then loop.

## Tests

Three kinds: calibration tests measure the drone, safety tests make its
failsafes fire on purpose, and flight tests fly it. The first time through,
each is passed once, in order. [ADR-0043](../decisions/0043-how-field-tests-are-organized.md)
records how the tests are organized, and why there is no gate between them.

### Calibration tests

| Test | Goal | Passed when |
|---|---|---|
| **Bench** | Connected, propellers on ([ADR-0044](../decisions/0044-the-bench-is-flown-with-propellers-on.md)). Telemetry and decks detected. | All sensors stream. |
| **Sensor characterization** | Measure noise and drift in the living room: range sensors against its walls and furniture, the flow deck over its floor, in its usual lighting. | Noise and drift numbers recorded and fed into the simulator. |

### Safety tests

| Test | Goal | Passed when |
|---|---|---|
| **Failsafe low** | A program takes off to 0.5 m and injects a fault into the safety pre-check during the initial climb (the down range at least 0.05 m for two readings in a row), so the failsafe lands the drone from the climb ([ADR-0041](../decisions/0041-failsafe-tests-inject-a-fault-into-the-pre-check.md), [ADR-0049](../decisions/0049-failsafe-low-fires-its-fault-during-the-initial-climb.md), [ADR-0057](../decisions/0057-failsafe-low-fires-at-5-cm.md)). | The drone stops climbing, descends and lands, and its motors stop. |
| **Failsafe high** | The same program, with the fault injected after a hover of about 3 s at 0.5 m (the Hover test's height). | The drone lands and its motors stop. |
| **Safety validation** | Deliberately trigger each failsafe: geofence breach, link loss, low battery, stale data, e-stop. | Every failsafe behaves as designed, in flight. |

### Flight tests

| Test | Goal | Passed when |
|---|---|---|
| **Hover** | Take off, hover at 0.5 m, land. | Any take-off and landing is a success. Drift over 60 s and the take-off-to-landing distance are recorded (no pass or fail on distance). |
| **Mapping run** | Map the living room in a mapping run. | Set when this test is planned. |
| **Hide-and-seek** | Play rounds of [hide-and-seek](../hide-and-seek.md) in the living room. | Set when this test is planned. |

## When to repeat a test

- **Calibration tests:** after a change to code that affects the sensor
  readings.
- **Safety tests:** after a change to the safety layer, the Crazyflie adapter
  or the tick loop.
- **Flight tests:** whenever the work on them needs it. Flying one never means
  flying the others again first.

## Test environment

Two so far, both static (nothing moves while the drone flies):

- [Living room](environments/living-room.md) (ID `living-room`), the
  hide-and-seek room.
- [Kitchen](environments/kitchen.md) (ID `kitchen`), used for the Hover in
  First flight 1 and for every test in First flight 4 and 5.

Flight quality depends on the room (the flow deck needs floor texture and
light, and range sensors struggle with glass, mirrors and dark surfaces), so
the first test log profiles it: size, ceiling height, floor surface,
lighting (including time of day and sunlight through windows), obstacles, and
anything reflective.

**First flights** (Bench, Failsafe low, Failsafe high, Hover) are flown in a
clear space of at least 1 x 1 x 1 m with a textured hard floor (the flow deck needs texture)
and one operator, with
nobody else in the room, no people and no pets.

**If a program dies with the drone in the air**
([ADR-0038](../decisions/0038-connecting-to-a-flying-drone.md)): what the
drone does depends on where the flight was.

- In the cruise it keeps hovering.
- In a climb or a landing it goes on for about 2 s, then its motors cut. If it
  isn't on the floor by then, it falls.
- In a final descent without a down range distance it goes on to the floor, and
  its motors keep running there.

If its motors are still running, run the rescue landing
(`crazyflie_behavior.programs.rescue_landing --crazyflie`), not the program that
was flying: that one refuses to connect to a flying drone.
If the rescue landing can't bring it down, slide something soft under the drone
and run `tools/emergency_stop.py`: the motors stop at once. The rescue landing
tells you when it is the estimate: if it fails with "Still missing: position
estimate" (or "velocity estimate") and "it can't land under control without
its estimate", go straight to the emergency stop
([ADR-0045](../decisions/0045-rescue-without-an-estimate-points-to-the-emergency-stop.md)).
Both use the radio link, so if the link is why the drone was lost, only the physical backup is
left: fly the early sessions low over a soft mat.

**If the Crazyradio comes out with the drone in the air**
([ADR-0119](../decisions/0119-closing-only-the-radio-link-keeps-no-time-limit-and-an-unplug-means-ending-the-program-by-hand.md)):
nothing reaches the drone, and the program hangs as it closes the radio link,
where Ctrl+C can't end it. The drone does the same as when a program dies
(above).

1. End the hung program: KILL in the field test app if the run shows it,
   otherwise end its `python.exe` processes in Task Manager.
2. Plug the Crazyradio back in.
3. Run the rescue landing, if the drone's motors are still running.

**After an emergency stop, or if the motors cut by themselves,** turn the drone
off and on before the next flight: the firmware locks it until it restarts
(facts register).

## Sessions and test logs

A **session** is one trip with one or more field tests, flown in order. It has
a doc in `sessions/` (`YYYY-MM-DD-<milestone>-<session#>.md`, from
[`sessions/session-template.md`](sessions/session-template.md)): the plan, the
results and what comes next.

Each **field test** has its own log in `field-tests/`
(`YYYY-MM-DD-<milestone>-<session#>-<test-name>.md`, from
[`field-tests/field-test-template.md`](field-tests/field-test-template.md)). A session of Bench,
Failsafe low, Failsafe high and Hover has four logs and one session doc, all
with the same date.

The observations and measurements in a log come from the operator or from
recorded data, never from an AI. Analysis is written apart from what was
observed.

Every session records the **git commit** (hash) that flew, so any result can be
traced to the exact code. Commit before flying, and never fly uncommitted code.

**Starting a program on the drone:** Joe starts it himself, with a **run
button**, from PyCharm's run configurations, or by typing the command into a
terminal. Claude gives the exact command line but doesn't start it. Claude's terminal tool sends Ctrl-C
if the shell doesn't confirm a command within 2 s, and connecting to the drone
takes longer, so the program is cancelled before it connects (2026-11-14, the
propeller test, twice). Mock runs at the desk aren't affected: Claude runs
those to completion.

After an abnormal end (a crash, an unexpected landing, a failsafe that fired
when it shouldn't have), no more flights that session. Write it up first.

## Recordings

Each run writes one *recording* (JSON Lines) to the `recordings/` folder,
which is committed, without Git LFS, for replay tests and as field-test
evidence ([ADR-0034](../decisions/0034-recorded-flights-as-json-lines.md),
amended 2026-12-17). A mock run from the repository root writes there too.
