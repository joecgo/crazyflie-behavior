# Choosing what to test

A guideline, not an enforced rule. It adds the why to the Tests section of
[`coding-style.md`](coding-style.md),
[ADR-0108](decisions/0108-new-tests-come-from-an-approved-list-and-must-catch-their-planted-bug-alone-in-their-test-folder.md)
and
[ADR-0109](decisions/0109-boundary-checks-are-for-safety-code-only-and-no-bug-planting-tool-is-built.md):
what makes a test worth having, and how to judge a test list before Claude
writes it.

Existing tests don't have to be fixed, changed or removed to match this
guideline. It applies to new test lists.

## What a good test is

A test is worth having when it scores well on four things at once. They pull
against each other, so every test is a trade.

1. **Catches real bugs:** it fails when the behavior someone relies on
   breaks, and the bug it names could really happen here.
2. **Survives refactoring:** it keeps passing when the code changes shape but
   still behaves the same. A test that breaks on every rename costs time and
   teaches people to ignore red.
3. **Fast:** it runs in the normal suite in milliseconds, so it runs on every
   push. Program tests run on the sim clock for this
   ([ADR-0076](decisions/0076-program-tests-run-on-the-sim-clock.md)).
4. **Cheap to keep:** it is short, reads like the behavior it guards, and
   doesn't need edits each time nearby code changes.

These are close to the four pillars in Vladimir Khorikov's *Unit Testing
Principles, Practices, and Patterns*.

## What to test

Four kinds of test usually earn their place. Each example below is a real
test in this repo.

**Contracts at boundaries between abstractions.** Test what a boundary
promises, not how one side keeps the promise, and run the same test against
every implementation. That catches a mock drifting away from the real thing,
and it survives refactoring because it never looks inside.

- `tests/drone/test_commands_need_a_snapshot.py`: one test, run on both the
  Crazyflie adapter and the mock adapter, checks that every command but the
  emergency stop raises and sends nothing before the first snapshot
  ([ADR-0104](decisions/0104-take-off-and-landing-decides-from-the-ticks-snapshot-and-the-telemetry-buffer-is-read-only-through-snapshots.md)).
- `tests/programs/faults/test_fault_drone.py`: every method of the drone
  interface passes its arguments to the wrapped drone unchanged.
- `tests/architecture/test_adapter_rules.py`: a fitness function that the mock
  adapter forwards each command the way the Crazyflie adapter does
  ([ADR-0118](decisions/0118-the-mock-adapter-runs-the-crazyflie-adapters-take-off-and-landing-code.md)).

**Invariants.** Something that must hold whatever happened before. Test it
across every case at once, not one happy path, so a new case can't slip by.
The project does this by parametrizing over every value of an enum or every
method. Property-based testing (a tool such as Hypothesis makes up the
inputs) isn't used and would be one more way.

- `tests/safety/test_safety_layer.py`: once the flight ends, for every flight
  end reason, the safety layer lands once, stops behaviors and refuses every
  later request. After the failsafe, the flight never resumes, even if the
  readings turn fresh again.
- `tests/recording/test_encoding.py`: a tick with every field set comes back
  the same after writing and reading, whatever its flight end reason.

**Costly decisions.** A costly decision is a choice in the code where
picking wrong is expensive: a crash, a landing that doesn't happen, a take-off
refused that should have flown, or bad data saved in a recording. It earns a
test even when it isn't a contract or an invariant. Safety code (see the
glossary) always gets tests, even if it rarely changes (ADR-0108), and only
there do tests check just under, at and just over each limit (ADR-0109,
[ADR-0113](decisions/0113-safety-code-limit-tests-use-a-limit-cases-helper-and-the-time-limits-get-one-sweep.md)).
A wrong landing decision drops a drone; a wrong log line doesn't.

**Quiet failure points.** A quiet failure point is a spot where a bug gives a
wrong but believable result and nothing fails: no error, no failed check, no
crash. Signs of one: a fallback or default that hides a problem, data that
can be dropped, a check that can switch itself off, units or frames that can
mix (cflib uses degrees in some places and radians in others). A spot counts
only when all three hold:

- **Likely to break:** by the signs under "Judging "likely to break"" below.
- **Unseen if it breaks:** the result still looks right.
- **Costly if missed:** a skipped safety check, a wrong landing, bad data in
  a recording.

Most changes have none. When one does, make it loud first: raise, refuse, or
write a flagged line that a check reads. Then test that it is loud; often the
tests already there catch it once it is. Where it can't be loud, pin the
output instead, with a golden file or a check of field data such as the log
file check.

- `tests/safety/test_missing_value_table.py`: two safety checks once let a
  value that isn't finite through as safe (M-374).
  [ADR-0110](decisions/0110-every-non-finite-value-the-safety-layer-or-the-landing-reads-counts-as-missing-and-a-missing-value-table-lists-each-snapshot-value.md)
  made every such value count as missing, so the check fails, and the table
  has a row for every snapshot value, so a new field can't skip the question.
- `tests/recording/golden/`: the golden file
  ([ADR-0089](decisions/0089-a-golden-file-of-the-current-format-version-makes-a-format-change-fail-the-tests-until-the-version-goes-up.md))
  makes any change to what a recording holds fail the tests until the format
  version goes up, so a reader never takes a new layout for an old one.

## What not to test

- **Internals behind a boundary:** private helpers, the order of calls inside
  a class, a value held in a private field. Test them through what the
  boundary promises; a direct test breaks on the next refactor and catches
  nothing the contract test misses.
- **Mocked internals:** don't mock a part inside a boundary and assert that
  it was called, how often or in what order. Test what the boundary promises
  instead.
- **Pass-through code:** a function that only hands its arguments on. One
  contract test that covers every method at once, like the fault drone's, is
  enough; one test per method is not. A new wrapper around the drone interface
  still gets that one test: pass-through doesn't mean skip it.
- **What another check already catches:** wrong types (pyright, strict), a
  forbidden import or a non-frozen dataclass (fitness functions), formatting
  (ruff). A unit test for these is a second guard on the same door.
- **Other people's code:** cflib, the firmware, Python. Check facts about them
  against their source and [`verified-facts.md`](verified-facts.md), and test
  only what this project does with them.
- **Exact edges outside safety code:** no just-under, at, just-over cases
  there (ADR-0109). A costly limit there still gets a test of the decision it
  drives. If it seems to need its edges tested, ask whether it belongs in
  safety code.

If a likely, costly bug can only be tested by reaching inside a boundary,
raise it as a design question in the test list instead of writing the fragile
test.

## Judging "likely to break"

ADR-0108 asks why each test's bug is likely. These signs make it more likely:

- The code is new, or changes often.
- The bug already happened once: a field finding or an entry in the
  [mistakes log](claude-mistakes.md).
- The code deals with time, threads, limits or ordering, where small slips
  hide.
- Many callers depend on it, as with the drone interface.
- The code rarely runs, like a fallback or a recovery path such as the
  failsafe. Normal flights seldom go through it, so a test may be the only
  thing that does. A fault drone, like the forged low battery drone that sets
  off the real failsafe, is a way to reach it.

Settled code, plain data records and pass-through code are the least likely.
Safety code gets its test either way, because the cost of a miss is what
counts there.

## Which check fits which risk

Pick the cheapest check that can see the bug. A bug a unit test can catch
shouldn't wait for a flight; a bug only the air can show shouldn't be faked
into a unit test.

| Risk | Cheapest check that can see it | Example |
|---|---|---|
| A wrong decision from given readings | Unit test | The safety layer's verdicts in `tests/safety/` |
| A change that plays out over several ticks: a hold, a wait, two readings in a row | Unit test that ticks it with made-up snapshots at set times | `tests/behaviors/test_rescue_landing.py` |
| A mock drifting from the real drone | Contract test on both adapters | `tests/drone/test_commands_need_a_snapshot.py` |
| A broken structural rule | Fitness function | `tests/architecture/` |
| Timing, ordering, a loop that never ends | Program test on the sim clock | The sim time limit ([ADR-0080](decisions/0080-sim-clock-program-tests-fail-after-120-s.md)) |
| A program wired up wrong on the commit that flies | Mock run at the desk | Before every session ([field testing](field-testing/README.md)) |
| Physics, sensors, firmware, hardware | Field test | Landing drift from the firmware's trim restart ([ADR-0073](decisions/0073-landing-drift-accepted-25-cm-clearance.md)); an unplugged Crazyradio hanging the program ([ADR-0119](decisions/0119-closing-only-the-radio-link-keeps-no-time-limit-and-an-unplug-means-ending-the-program-by-hand.md)) |

## When to delete a test

This applies only when a change already touches a test. Existing tests
aren't removed just to match this guideline.

- The behavior it guards is gone.
- It breaks on refactors that keep the behavior, without ever finding a real
  bug: it is testing internals.
- Every bug it catches, another test in its folder catches too (ADR-0108's
  duplicate check). Fold it into that test as a parametrized case, or drop
  it.
- It is slow or flaky and a faster check covers the same risk, as when
  program tests moved from the real clock to the sim clock (ADR-0076).

Deleting a test is a normal change, not a loss. Fewer, sharper tests are
easier to trust when one turns red.

## Questions for a test list

Ask these of the list Claude proposes before it writes any tests. Beside
ADR-0108's name, bug and why the bug is likely, each entry should name its
kind (contract, invariant, costly decision or quiet failure point) and its
check from the table above, so questions 2 and 5 can be answered from the
list.

1. What bug does this test catch, and could that bug really happen here?
2. Does it test through a boundary, or reach inside one?
3. Would it still pass after a refactor that keeps the behavior?
4. Does another test, pyright or a fitness function already catch that bug?
5. Is this the cheapest check that can see the bug, or does it need a mock
   run or a field test? For the tick loop's timing, does it run on the sim
   clock, not sleeps in real time?
6. Could it be one more case of an existing parametrized test?
7. In safety code: does it check just under, at and just over the limit?
