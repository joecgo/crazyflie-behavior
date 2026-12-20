# 0118: The mock adapter runs the Crazyflie adapter's take-off and landing code

- **Status:** Accepted. Closes backlog #159, #64 and #122. Amends
  [ADR-0052](0052-the-mock-down-range-follows-its-height.md) (the mock no
  longer teleports on take-off and landing),
  [ADR-0055](0055-take-off-and-landing-update-each-tick.md) (the mock's
  update runs take-off and landing as well as moving the fake drone) and
  [ADR-0011](0011-mock-models-setpoint-timeout.md) (the motor cut also
  disarms the fake drone). To be amended by [ADR-0125](0125-behaviors-run-take-off-and-landing-as-pure-functions-and-the-snapshot-carries-the-flight-state.md), step 3 (2026-12-19): the mock no longer runs take-off and landing.
- **Date:** 2026-12-14
- **Origin:** AI recommendation accepted: Joe chose A with the straight line
  (2026-12-14). Taking #159 (closed) up now was Joe's; the choices made while
  building were Claude's, and Joe kept them all after the review of pull
  request #59 (2026-12-14), with the move on the floor and the known
  difference below.

## Context

The mock adapter copies take-off and landing by hand, and the copy has
drifted from the Crazyflie adapter's. It ignores a take-off while flying,
where the Crazyflie adapter climbs with a high-level move (#64, closed). It ends the
initial climb by its height, with no time limit, so a test that loses the
down range at take-off sees a hand-over where the real code keeps climbing
level until the 1.5 s time limit and lands (#122, closed,
[ADR-0077](0077-initial-climb-ends-at-a-fixed-0-15-m.md)). Its landing
approach teleports, so [ADR-0068](0068-landing-approach-aims-below-the-final-descent-height.md)'s
backup time never runs on it. Since
[ADR-0093](0093-the-crazyflie-adapter-splits-into-parts-with-take-off-and-landing-free-of-cflib.md),
take-off and landing is `TakeOffAndLanding`, free of cflib, sending through
`FlightCommands` (five sends), and [ADR-0117](0117-take-off-and-landing-holds-its-phase-as-one-frozen-object-per-phase.md)
gave it one phase object, so the mock can run the same code
(`ARCHITECTURE.md` section 7's last row).

## Options considered

What runs the take-off and landing:

- **A. The mock owns a `TakeOffAndLanding` and forwards to it as `adapter.py` does.**
  A fake drone in `mock_adapter.py` satisfies `FlightCommands`. Take-off,
  land, the commands ignored while crossing the bad-flow zone, the hover ignored
  when not flying, the estimate reset ignored when it may be flying, disarm, the emergency stop and the
  snapshot's two flags make the same calls as in `adapter.py`. Fixes #64 (closed) and
  #122 (closed) by running the real code. Costs a copy of about 60 lines of forwards,
  which hold no decisions; a fitness function checks that each interface
  method calls the same `TakeOffAndLanding` members in both adapters.
- **B. A, with the forwards moved into one cflib-free part both adapters call.**
  No copy at all. Costs a change to the Crazyflie adapter and its tests
  (safety code: a project review and ADR-0093's transcripts) to save 60 lines.
- **C. Leave it.** Write #64 (closed) and #122 (closed) into the mock's docstring as known
  differences. The hand copy stays, to update at each take-off or landing change.

How the fake drone flies a high-level move (`go_to` and `go_to_relative`, so
the mock's `move_to` and hover too):

- **1. A straight line at constant speed over the move's duration, then it holds the target.**
  The firmware plans a smooth curve that slows to a stop at the target and
  then holds it (`docs/verified-facts.md`); the straight line is the simple
  version. The landing approach then ends by the down range or its backup
  time, as on the drone.
- **2. It teleports, as the mock's `move_to` does now.** Fewer test changes,
  but every landing approach ends on its first tick and the climb after the
  hand-over is instant.

## Decision

**A with 1.** A, because B changes safety code to save a copy with no
decisions in it, and the fitness function catches the copy drifting; B can
come later if it does. 1, because the landing approach's timing and closed #64's
climb are what the mock should show.

Choices made while building, kept by Joe (2026-12-14):

- **The landing at disconnect** stays instant in the mock: it is
  `adapter.py`'s loop, not take-off and landing code. Whether to land is
  decided as `adapter.py` decides it, by take-off and landing's "airborne",
  and `connect()` refuses a drone still in the air, as `adapter.py` does
  (ADR-0038).
- **A relative move** starts from where the drone is. On the straight line
  that's where a move under way has got to, which is where the firmware
  starts one too: from the move's setpoint now (`docs/verified-facts.md`).
- **The setpoint timeout's motor cut disarms the fake drone**, so take-off
  and landing's next level setpoint can't start it again: the firmware's
  free-fall state, simplified.
- **The fitness function** compares the members of `TakeOffAndLanding` each
  drone interface method uses, through the private methods it calls. It
  skips `connect()` and `disconnect()`, whose waits and landing differ, and
  reads of the latest snapshot, which change nothing.
- **A move on the floor** (`move_to`, or take-off and landing's own
  moves) starts an armed fake drone's motors, as the firmware's `go_to`
  does (ADR-0039); a disarmed one stays put.
- **One known difference:** the fake drone's status stops saying flying the
  moment its motors stop, where the drone's keeps saying flying for about
  2 s (ADR-0032). It has a backlog row (#203, closed), needed only if something
  reads the status in those 2 s.
- **The firmware's vertical controller** (#84, closed, folded into #159, closed by PR #56)
  isn't built here. It would go in the fake drone's answer to a level
  setpoint, and has a backlog row of its own (#202, closed).

## Failure modes

The mock isn't flight code, but a mock run rehearses every session's programs.

- **A forward that drifts:** a test passes on the mock that would fail on
  the drone. Guarded by the fitness function in A, which compares the set of
  members each command uses: it can't see their order, a call made only on
  some branch, or which send reaches the fake drone.
- **A fake drone kinder than the drone:** the straight line arrives on time,
  where the drone trails its move. The real rules still run (the down range
  ends the landing approach; touchdown stops the motors); only their timing
  is approximate.
- **Never:** the mock decides a take-off or landing step the Crazyflie
  adapter's code wouldn't.

## Consequences

- `test_mock_adapter.py`'s take-off and landing tests pin the real code's
  steps on the fake drone; new tests cover #64 (closed) and #122 (closed), the straight line,
  and a final descent's relative move. A 0.5 m flight takes about 2 to 3 s
  more of simulated time on the mock (the climb after the hand-over and the
  landing approach). Program tests run on the sim clock
  ([ADR-0076](0076-program-tests-run-on-the-sim-clock.md)), so the test suite
  took about 3 s longer.
- Two fitness functions: the mock imports only `take_off_and_landing.py` and
  `adapter_tuning.py` from `drone/crazyflie/`, and both adapters call the
  same take-off and landing members for each command.
- `ARCHITECTURE.md`: section 2's mock row loses "no physics"; section 4's
  lets the mock import `drone/crazyflie/take_off_and_landing.py`; section 7's
  last row goes.
- Glossary: *Mock adapter* reworded.
