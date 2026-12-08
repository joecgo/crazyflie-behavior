# 0112: Fault drones go in `programs/faults/`, on a `FaultDrone` base class

- **Status:** Accepted. Amends [ADR-0041](0041-failsafe-tests-inject-a-fault-into-the-pre-check.md):
  the commands exemption and the import rule cover the `faults/` folder, not
  `failsafe_fault.py`.
- **Date:** 2026-12-07
- **Origin:** Mixed. The base class: an AI recommendation (C9 of the
  2026-11-13 codebase review) that Joe kept on 2026-11-21. The `faults/`
  folder was already planned for the second fault (ADR-0041, backlog #44);
  making it now, with the base class, was an AI recommendation accepted, and
  so was a list of the programs allowed to import it. The name `FaultDrone`,
  after its purpose rather than how it works: Joe's call. Leaving the Flow cut
  parameter question open: an AI recommendation accepted.

## Context

The forged low battery drone overrides two drone interface methods
(`take_snapshot`, which forges the fault, and `take_off`) and copies the other
14 by hand, each passing the call on. Backlog #44 planned a `faults/` folder
once a second fault drone (Flow cut, ADR-0054) exists. A base class removes
the copies, but the copies are also a tripwire: they call `self._drone.arm()`
and so on, so "only the safety layer sends commands" sees them. A subclass of
a base class that overrides only `take_snapshot` sends no command at all and
would pass every fitness function, from a game program too.

## Options considered

- **A. `programs/faults/` now, with the base class:** one folder exemption
  and one import rule for the folder, which also guards the base class. Moves
  a file on the failsafe program's flying path now.
- **B. The base class now, no folder:** two one-file exemptions and a new
  import rule; both files move again with the second fault.
- **C. Wait for the second fault drone:** with one user, the base class mostly
  moves 14 one-line methods. C9's item stays open.

## Decision

A, so the files move once and the folder rule closes the gap the base class
opens.

- `programs/faults/fault_drone.py`: `FaultDrone(DroneInterface)` passes every
  drone interface method on to the drone it wraps, each written out, not
  forwarded through `__getattr__`, so the type checker sees them. A subclass
  overrides only the part it fakes.
- `programs/faults/forged_low_battery.py`: `ForgedLowBatteryDrone(FaultDrone)`,
  moved from `programs/failsafe_fault.py`, keeps `take_snapshot` and
  `take_off`.
- "Only the safety layer sends commands" exempts `programs/faults/` instead
  of the one file. Nothing imports from `faults/` but the modules in it and a
  listed set of programs: the failsafe program today. A test program that
  needs a fault adds itself to the list.
- A test calls each drone interface method on a `FaultDrone` around a mock
  and checks that it arrives, with the list taken from `DroneInterface`, so a
  new method is covered without editing the test.
- The name is for its purpose and stays. If the simulator (backlog #181) ever
  wraps a drone the same way, a general class goes above `FaultDrone`; it
  isn't renamed.
- How the Flow cut program reaches the Flow deck's `motion.disable`
  parameter without cflib outside the Crazyflie adapter stays open in #44.

## Failure modes

- **Inputs:** a fault drone passes the real snapshot and every command on. A
  pass-through that drops a call, such as `land()`, would keep the failsafe's
  landing from reaching the drone. The pass-through test guards each method.
- **Backups:** the failsafe test's own time-limit landing goes through the
  same `land()`, so a broken pass-through breaks both. The kill switch and the
  rescue landing stay the manual backups, as ADR-0041 accepted.
- **Never:** fault code reachable from a game program, a behavior or the
  safety layer; a fault on by default.
- **Always eventually:** the drone lands and its motors stop.

## Consequences

- A second fault drone overrides only what it fakes.
- Accepted risk: a method added to `DroneInterface` passes through silently.
  Today Python makes the fault drone's author write it; now whoever adds the
  method decides whether a fault drone should change it.
- The move touches `programs/failsafe.py`, `tests/programs/test_failsafe_fault.py`,
  the snapshot rule's list of `take_snapshot` users, and `ARCHITECTURE.md`'s
  `programs/` row and its rules 4 and 6.
- Built 2026-12-07. Plants: `drafts/191-plants/` (not in the repository). A
  second new test, that `take_snapshot` returns the wrapped drone's snapshot,
  was dropped (ADR-0108): 23 tests of the forged low battery drone caught its
  plant too, since that drone takes its snapshot through `FaultDrone`.
- Glossary: *Fault drone* is new; *Forged low battery drone* and *Safety
  layer* use it.
