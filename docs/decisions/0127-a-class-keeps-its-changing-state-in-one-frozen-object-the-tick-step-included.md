# 0127: A class keeps its changing state in one frozen object, the tick step included

- **Status:** Accepted. The rule applies now; the tick step's phases are built with ADR-0125's step 3. Amends [ADR-0122](0122-a-behavior-holds-its-state-as-one-frozen-object-per-state-and-its-tick-returns-a-status-the-tick-step-keeps.md): a value that changes every tick goes in a frozen object too.
- **Date:** 2026-12-21
- **Origin:** Mixed. Mine: questioning the tick step's loose fields, the rule and its exception, and keeping *interrupted* as a behavior status. AI recommendations accepted: one frozen object per phase, and building the phases with ADR-0125's step 3.

## Context

The tick step keeps three loose fields, `_behavior_status`,
`_has_behavior_ticked` and `_flight_ended_at`. The first two together say one
thing, whether the behavior never ran, is running or ended, and nothing stops
them from disagreeing. ADR-0122 moved a behavior's states to frozen objects but
left values that change every tick, such as a round count, as plain fields. The
code inside the I/O boundary is moving to a functional style, where state is a
value that a step takes in and gives back.

## Options considered

- **A. One rule, no exception for counters (chosen).** One way to keep state,
  and no debate about which values are simple enough. A counter's update is a
  longer line.
- **B. Keep ADR-0122's exception** for values that change every tick.
- **C. Leave the tick step's three fields.**

I also tried taking *interrupted* out of `BehaviorStatus`, with three yes-or-no
properties on the tick step in its place, since the tick step writes it and the
behavior doesn't. I went back before it was committed: one status is easier to
read, and the real problem was a definition that didn't say what is interrupted.

## Decision

**A.** A class keeps the state that changes in one frozen dataclass, in one
field, and replaces the whole object. The exception, for now, is a reference to
an object that lives as long as the class does, passed in and never reassigned,
such as `self._drone`. I expect those to go too as the code gets more
functional.

- **Scope:** new classes, and state a change adds or rewrites. Older classes
  move when their code is next rewritten.
- **The tick step** gets one frozen object per phase, as in ADR-0117: not
  started, running, done with a status, and flight ending with the behavior's
  status and the time its limit counts from. `_flight_ended_at` moves into the
  last one. It stays unset until the first tick after the flight end on which
  the drone may be flying, as today (ADR-0083). ADR-0125's step 3 (decided on
  the `decide-0124-rule-lists` branch, with its backlog row) rewrites what runs
  after a flight end, so building the phases earlier means writing that one
  twice.
- ***Interrupted*** stays the status the tick step sets (ADR-0122). What's
  interrupted is the program's behavior, not the landing that follows.

## Consequences

- Easier: a state is one value to log, compare and test, and its parts can't
  disagree.
- Harder: longer updates (`replace(...)`), and two styles until older classes
  move.
- Guarded by review (`REVIEW.md` Q-63), not by a fitness function.
- Glossary: *Interrupted* reworded, and *Behavior* names the program's behavior,
  both on my OK.
