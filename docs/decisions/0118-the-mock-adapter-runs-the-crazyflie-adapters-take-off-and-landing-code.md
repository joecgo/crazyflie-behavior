# 0118: The mock adapter runs the Crazyflie adapter's take-off and landing code

- **Status:** Proposed. Would close backlog #159, #64 and #122. Would amend
  [ADR-0052](0052-the-mock-down-range-follows-its-height.md) (the mock no
  longer teleports on take-off and landing) and
  [ADR-0055](0055-take-off-and-landing-update-each-tick.md) (the mock's
  update runs take-off and landing as well as moving the fake drone).
- **Date:** 2026-12-14
- **Origin:** To fill in when Joe decides. Taking #159 up now was Joe's
  (2026-12-14); the options and the recommendation are Claude's.

## Context

The mock adapter copies take-off and landing by hand, and the copy has
drifted from the Crazyflie adapter's. It ignores a take-off while flying,
where the Crazyflie adapter climbs with a high-level move (#64). It ends the
initial climb by its height, with no time limit, so a test that loses the
down range at take-off sees a hand-over where the real code keeps climbing
level until the 1.5 s time limit and lands (#122,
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
  snapshot's two flags make the same calls as in `adapter.py`. Fixes #64 and
  #122 by running the real code. Costs a copy of about 60 lines of forwards,
  which hold no decisions; a fitness function checks that each interface
  method calls the same `TakeOffAndLanding` members in both adapters.
- **B. A, with the forwards moved into one cflib-free part both adapters call.**
  No copy at all. Costs a change to the Crazyflie adapter and its tests
  (safety code: a project review and ADR-0093's transcripts) to save 60 lines.
- **C. Leave it.** Write #64 and #122 into the mock's docstring as known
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

Proposed: **A with 1.** A, because B changes safety code to save a copy with
no decisions in it, and the fitness function catches the copy drifting; B can
come later if it does. 1, because the landing approach's timing and #64's
climb are what the mock should show.

Choices made while writing, for Joe to confirm:

- **The landing at disconnect** stays instant in the mock: it is
  `adapter.py`'s loop, not take-off and landing code.
- **A relative move** starts from the target of a move under way, else from
  the drone's position, as the firmware's does (`docs/verified-facts.md`).
- **The firmware's vertical controller** (#84, folded into #159 by PR #56)
  isn't built here. It would go in the fake drone's answer to a level
  setpoint, and gets a backlog row of its own when #159 closes.

## Failure modes

The mock isn't flight code, but a mock run rehearses every session's programs.

- **A forward that drifts:** a test passes on the mock that would fail on
  the drone. Guarded by the fitness function in A.
- **A fake drone kinder than the drone:** the straight line arrives on time,
  where the drone trails its move. The real rules still run (the down range
  ends the landing approach; touchdown stops the motors); only their timing
  is approximate.
- **Never:** the mock decides a take-off or landing step the Crazyflie
  adapter's code wouldn't.

## Consequences

- `test_mock_adapter.py`'s take-off and landing tests pin the real code's
  steps on the fake drone; new tests cover #64 and #122. A 0.5 m flight takes
  about 2 to 3 s more on the mock (the climb after the hand-over and the landing
  approach), so program tests' real-clock runs
  ([ADR-0076](0076-program-tests-run-on-the-sim-clock.md)) slow by that much.
- `ARCHITECTURE.md`: section 2's mock row loses "no physics"; section 4's
  lets the mock import `drone/crazyflie/take_off_and_landing.py`; section 7's
  last row goes.
- Glossary: *Mock adapter* reworded (proposed in the pull request).
