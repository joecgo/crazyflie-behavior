# 0105: Commands declare the first-snapshot rule with a decorator, and disconnect's waits measure dt

- **Status:** Accepted. Amends [ADR-0104](0104-take-off-and-landing-decides-from-the-ticks-snapshot-and-the-telemetry-buffer-is-read-only-through-snapshots.md) (how a command raises before the first snapshot, and the `dt` of the snapshots `disconnect()`'s waits take).
- **Date:** 2026-12-06
- **Origin:** Mixed. Mine (pull request #35's review, 2026-12-06): the concern that every command repeats the same call to raise without a snapshot, and that `disconnect()`'s snapshots pass a `dt` of 0. AI recommendations accepted: a decorator shared by both adapters with a fitness function, over only the commands that read the snapshot raising and a template method in `DroneInterface`; the measured time since the previous pass, over my `TOUCHDOWN_POLL_PERIOD` (now `LANDING_AT_DISCONNECT_PASS_PERIOD`) and over keeping 0.0. Decided while writing (2026-12-06). Mine: measured start to start, as the tick loop does. AI recommendation accepted: the decorator in its own module, `drone/first_snapshot.py`. Decided while building (2026-12-06). Mine: no test for the period of the landing at disconnect once it's computed. AI recommendation accepted: `TICK_RATE` moves to `timing/tick_rate.py`, so that period is computed from it, over keeping a copy with a test and over the program passing it in. Decided in its project review (2026-12-06), AI recommendation accepted: each pass of the landing at disconnect starts a tick's length after the previous one began, as ticks do, over rewording the records to a pause after each pass's work.

## Context

ADR-0104 made every command but the emergency stop raise before the first
snapshot. Commands that don't read the snapshot do it with a call whose result
is thrown away, `raise_if_no_snapshot()`, at the top of each: seven in the
Crazyflie adapter, eight in the mock. It's the second time this pattern has
come up; ADR-0086 removed a lost-link check from every call. Separately, the
snapshots `disconnect()`'s waits take pass `dt` 0.0, while `Snapshot.dt` says
"seconds since the previous tick".

## Options considered

- **The first-snapshot rule. A:** a decorator, `@after_first_snapshot`, on
  every command but the emergency stop in both adapters, and a fitness
  function that checks it's there. The rule sits on each `def` line; still one
  line per command. **B:** only commands that read the snapshot raise; the
  rest send before the first tick without a word. Reverses ADR-0104's "no
  exceptions". **C:** a template method: `DroneInterface`'s public commands
  check, then call abstract ones. One place, but twice the interface's methods,
  and the two wrapper drones would have to implement them too.
- **`dt` in `disconnect()`'s waits. A:** the measured time since the previous
  pass. **B:** `TOUCHDOWN_POLL_PERIOD`, the nominal one. **C:** keep 0.0 and
  document it.

## Decision

A and A.

- **The decorator.** Each command but `emergency_stop` carries
  `@after_first_snapshot`, in the Crazyflie adapter and the mock. It runs the
  adapter's own check before the command's body, so a command with no snapshot
  still raises before it checks its arguments or sends anything. The rule is
  declared where the command is, not hidden in a call that looks like it does
  nothing, and ADR-0104 keeps no exceptions. A fitness function fails if a
  command of either adapter lacks it, so a new command can't forget it.
  `get_snapshot_for_commands()` keeps its own raise: it's what turns
  `Snapshot | None` into `Snapshot` for the type checker.
- **`dt` outside the tick loop.** The landing at disconnect and the wait for
  not flying stand in for the tick loop, so they measure `dt` as it does,
  start to start: each pass reads the clock at its start and passes the time
  since the previous pass's start. The adapter never sees a tick's start, so
  the first pass counts from the time of the snapshot the latest update was
  given, taken just after that tick began. With none, 0.0. Nothing reads `dt` there today, but a
  rate computed later as a change over `dt` would divide by 0.0, and the
  nominal period would be off by each pass's work and sleep. `connect()`'s
  one snapshot keeps 0.0, as the tick loop's first tick does.
- **The tick rate.** The landing at disconnect passes once a tick, each pass
  starting a tick's length after the previous one began, as ticks do, so a
  pass's work doesn't stretch the gaps in the setpoint stream. Its period is
  `1.0 / TICK_RATE`. `TICK_RATE` moves from the tick loop to
  `timing/tick_rate.py`, which both import: the drone package can't import the
  loop, and `docs/coding-style.md` doesn't let a value be copied, even with a
  test keeping it equal.

## Failure modes

- **Inputs:** no snapshot yet: every decorated command raises
  `RuntimeError` and sends nothing. No earlier snapshot in a wait: `dt` is
  0.0, as on the first tick.
- **Backups:** the fitness function checks the decorator is there; the
  per-command tests from ADR-0104 check that each command raises. Either
  catches a command left out.
- **Never:** the emergency stop is decorated (the kill switch calls it at
  any time, ADR-0013); a decorated command sends before the check; the
  decorator catches or changes an exception.
- **Always eventually:** unchanged from ADR-0104.

## Consequences

- The `raise_if_no_snapshot()` calls and methods go from both adapters. The
  decorator lives in `drone/first_snapshot.py` and reads a `has_snapshot`
  property each adapter has, with the error message both share.
- A sixth fitness function, beside ADR-0104's five.
- `Snapshot.dt`'s docstring names the waits and `connect()`'s 0.0.
- The tour's numbers read `TICK_RATE` from `loop/tick_loop.py` at the commit
  they're pinned to, so `tools/tour_numbers.py` changes its path when the tour
  is pinned again.
- `docs/coding-style.md` gets a "Patterns to avoid" section, opening with
  "the same guard call at the top of many methods", and `REVIEW.md` a
  question pointing at it.
- Not part of this decision, from the same review: `_land_and_wait_for_touchdown`
  becomes `_land_at_disconnect`, and its docstring no longer says it finishes a
  take-off; it cuts a take-off short. Glossary: *Landing at disconnect*
  added.
- Built 2026-12-06. It changes the Crazyflie adapter, so
  `/project-review` before committing.
