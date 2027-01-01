# 0122: A behavior holds its state as one frozen object per state, and its tick returns a status the tick step keeps

- **Status:** Accepted. Amends [ADR-0036](0036-game-logic-is-a-state-machine.md) (settles how states are written, and renames its outcome *Behavior status*) [ADR-0062](0062-hover-program-fails-when-the-hover-is-cut-short.md) (the hover program reads a status, not `has_failed`), and [ADR-0041](0041-failsafe-tests-inject-a-fault-into-the-pre-check.md) (the failsafe program's pass reads the failsafe test's status). Amended 2026-12-17, before its build merged, so edited in place: a fourth status, *interrupted*, which the tick step sets when the flight end cuts a running behavior off, so a program reads what happened instead of guessing it from "still running". Amended 2026-12-18, in the code review of PR #74, also before its build merged: the rescue landing program fails on interrupted, and the failsafe test ends failed at its first failure. Amended by [ADR-0127](0127-a-class-keeps-its-changing-state-in-one-frozen-object-the-tick-step-included.md) (2026-12-21): a value that changes every tick goes in a frozen object too, not a plain field. Amended by [ADR-0128](0128-a-behavior-is-a-pure-decide-function-the-tick-step-repeats-until-every-request-is-approved.md) (2026-12-21): a behavior returns a decision from a pure `decide`, the tick step keeps its state, and no `_start_<state>` methods. Amended by [ADR-0132](0132-behaviors-and-the-safety-rules-decide-from-one-tick-context-the-snapshot-the-flight-state-and-the-limits.md) (2026-12-22, not built): a move's deadline comes from the flight state, not the behavior's own state, and a newer movement command ends the wait for it. Amended 2026-12-31 (my call, in place rather than a new ADR): a behavior that never ran no longer stays running. Its status is None until it has finished a tick (commit `e1cbbe5`).
- **Date:** 2026-12-17
- **Origin:** Mixed. Modeling states on take-off and landing, the *Behavior* prefix on the status's name, and general names (a point, `is_above_point` with a maximum distance), were mine. Flying to a point and landing as two states, over my one `_LandAtPoint`, *status* in place of *outcome*, the status kept by the tick step, the existing behaviors moving to a status first, a deadline and a unit test per waiting state, and a time limit on waits for a person: AI recommendations accepted. Added 2026-12-17: ending a cut-off behavior with a status of its own, not leaving it running, and the hover program failing on any interrupt, even after its own landing, were mine; the name *interrupted* and the tick step setting it: AI recommendations accepted. Added 2026-12-18: the rescue landing program failing on interrupted, mine; the failsafe test ending failed at its first failure: AI recommendation accepted.

## Context

ADR-0036 left open how a game's states are written: an enum and `match`, like
the hover test, or a class per state with enter, tick and exit. Fetch, the
first game behavior, needs it decided. Backlog #112: `tick` returns a bool, and
the hover test, failsafe test and rescue landing each report failure through
their own `has_failed`. ADR-0117 already moved take-off and landing to one
frozen object per phase.

## Options considered

- **A. One frozen object per state:** a union of frozen dataclasses, each
  holding only its own values, and one `match` in `tick`, as in ADR-0117. Data
  used across states is copied into the next state; there are no enter or
  exit hooks.
- **B. A class per state with enter, tick and exit,** run by a small runner
  that could check every state's time limit. A framework before a second game
  exists, mutable states that keep leftover values, and a second style.
- **C. An enum and loose fields:** the least change, but it keeps the leftover
  values ADR-0117 removed, and Fetch's states carry more data than the hover
  test's.

## Decision

**A**, the take-off and landing pattern: every state's handling sits side by
side in one `match`, and a transition replaces the whole object, so no value
outlives its state.

- **States:** `_state` is a union such as `_FlyingToLandingPoint |
  _Landing | ...`, each a frozen dataclass. A position is a `Vector3`
  (`point`), not a grid-specific type, so the names fit another game.
- **Enter work** goes in a `_start_<state>` method that makes the request and,
  if it's approved, assigns the new state, like `_start_final_descent`. A
  frozen object's constructor never makes requests. Values that change every
  tick (a round count, a tune's next note) stay plain fields.
- **Behavior status:** `tick` returns `BehaviorStatus.RUNNING`,
  `SUCCEEDED` or `FAILED`, ADR-0036's outcome under a new name, since
  running isn't a result yet (UE's StateTree calls it a run status).
  `has_failed` goes away. The tick step keeps the behavior's last status, and
  the program reads it for its exit code.
- **Interrupted** (amended 2026-12-17): when the flight end (a failed safety
  pre-check or a stop request) cuts off a behavior that was running, the tick
  step sets its status to `INTERRUPTED`, as UE's behavior tree aborts a task.
  Neither the behavior nor the safety layer sets it, and a behavior that
  reports it raises. A behavior that never ran stays running. It's logged,
  not recorded. The failsafe program passes on it; the hover program fails on
  it at any step, even after the hover test's own landing; the rescue landing
  program fails on it too, since the flight end, not the rescue, landed the
  drone. A rescue that never ran exits 0. The tick loop doesn't change
  (ADR-0026): `TickStep.run` still returns done.
- **Time limits:** every state that waits on the world carries a `deadline`
  (a snapshot time) and checks it in its `case`, with one unit test per
  waiting state. No fitness function. Waits on a person while landed (the
  launch button, the pickup) get one too, a long one.
- **Failure path:** each waiting state names its own (retry, land, or end).
  The default is to end the behavior `FAILED`, with the reason logged as an
  error (ADR-0020).
- **Existing behaviors:** all three move to a status now. The hover test and
  failsafe test keep their `_Step` enum until a backlog row converts them;
  the rescue landing has no states to convert. The hover test's "its own
  landing ended" fact (ADR-0062) goes away: an interrupt after its landing
  fails the test too. The failsafe test ends failed at its first failure,
  its time limits included, and leaves the landing to the flight end, so a
  fault that fires during that landing can't turn a failure into a pass.

## Failure modes

- **A status other than running while the drone may be flying:** sets the flight
  end as a done behavior does today (ADR-0083), so the safety layer lands it
  and refuses every later request.
- **A behavior that reports interrupted itself:** a bug; the tick step
  raises, so the run ends with an error.
- **A waiting state without a deadline:** waits forever on the floor, or
  until the safety layer's limits in flight. Guarded by its unit test and
  review, not by code.
- **Never:** a status other than running, in flight, without a flight end.
- **Always eventually:** a behavior that fails in flight ends with the drone
  landed and its motors stopped.

## Consequences

- Easier: Fetch's states read like `TakeOffAndLanding`; programs share one
  exit-code rule: `FAILED` exits 1. The failsafe program's pass (ADR-0041)
  becomes "interrupted by the flight end".
- Harder: data a state hands on is copied explicitly; the two field-test
  behaviors keep the old shape for a while.
- Follow-ups: build this (backlog #112); convert the hover test and failsafe
  test (backlog #209). Fetch's flight to a point needs `MoveTo`, which the
  safety layer refuses until the speed envelope exists (backlog #30).
- Not recorded: the status stays out of recordings, since adding it changes
  the format (ADR-0121 changes it now). The flight end reason is recorded already.
- Glossary: *Outcome* renamed *Behavior status* (not kept as deprecated,
  since no code used it), and *Behavior state* added, both on my OK.
