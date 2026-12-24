# Choosing what to test

Read this before planning tests. The rules are firm. Everything after them is
advice for judging a test list. Existing tests don't have to be fixed,
changed or removed to match either.

## Rules

- **Joe approves a test list first.** For each test, list its name, the bug
  it catches, why that bug is likely, its kind and its check (both below).
  Joe cuts any they don't want. A safety-code test (see the glossary) isn't
  cut because its bug is unlikely: a failsafe that rarely changes still needs
  its test.
- **Prove every new test by bug planting** (see the glossary). Plant the bug
  the list names, and check that the test fails on its own, without hanging
  or stopping the whole run. In safety code, also break the rest of the
  behavior the test guards, one small change at a time. Then restore the
  code.
- **A new test must catch a planted bug no other test in its folder
  catches.** Run the folder under `tests/` that mirrors the source's against
  each plant. If every plant also fails some other test there, make the new
  one a parametrized case of an existing test, or drop it.
- **Test exact limits only in safety code.** There, test just under, at and
  just over the limit, with cases from `tests/limit_test_helpers.py`:
  `limit_cases_in_seconds` for a time limit, `limit_cases` with the test's
  own `step` for any other. Plant the other comparison (`>` for `>=`) and,
  for a time limit, the limit plus 0.8 of a tick period (`0.8 / TICK_RATE`).
  Outside safety code, no exact-edge tests and no limit plants: a costly limit
  gets a test of the decision it drives.
- **Compare computed floats with `pytest.approx`**, never `==`: `0.1 + 0.2 ==
  0.3` is false. `==` is fine for a value passed through unchanged, or for
  whole numbers, halves and quarters.
- **Assert a bool or a comparison**, not an object that's always true (a
  `Verdict` instead of its `is_approved`).
- **A test that compares a log line exactly** holds fixed every optional part
  the line can carry, such as a warning or a timing.
- **A fitness function gets a test that it reads real files,** so it can't pass
  by scanning nothing.

## What a good test is

It scores well on four things that pull against each other:

1. **Catches real bugs:** it fails when behavior someone relies on breaks.
2. **Survives refactoring:** it keeps passing when the code changes shape but
   behaves the same.
3. **Fast:** milliseconds, so it runs on every push.
4. **Cheap to keep:** short, and reads like the behavior it guards.

## What to test

Four kinds of test usually earn their place.

- **Contracts at boundaries between abstractions.** Test what a boundary
  promises, not how one side keeps the promise, with the same test on every
  implementation. That catches a mock drifting from the real thing.
  `tests/drone/test_commands_need_a_snapshot.py` runs on both adapters.
- **Invariants.** Something that must hold whatever happened before, such as
  "after the failsafe, the flight never resumes". Test every case at once, by
  parametrizing over every value of an enum or every method, so a new case
  can't slip by.
- **Costly decisions.** A choice where picking wrong is expensive: a crash, a
  landing that doesn't happen, a take-off refused that should have flown, bad
  data saved in a recording. Every decision in safety code is one.
- **Quiet failure points.** A spot where a bug gives a wrong but believable
  result and nothing fails: a fallback that hides a problem, data that can be
  dropped, a check that can switch itself off, units or frames that can mix.
  It counts only when it's likely to break, unseen if it breaks, and costly
  if missed; most changes have none. Make it loud first: raise, refuse, or
  write a flagged line that a check reads. Then test that it's loud. Where it
  can't be, pin the output with a golden file or a check of field data.

## What not to test

- **Internals behind a boundary:** private helpers, private fields, the order
  of calls inside a class, or a mocked part being called. If a likely, costly
  bug can only be tested there, raise it as a design question in the list.
- **Pass-through code:** one contract test that covers every method at once is
  enough. A new wrapper around the drone interface still gets that one.
- **What another check already catches:** pyright, a fitness function, ruff.
- **Other people's code:** cflib, the firmware, Python. Check facts about them
  in [`verified-facts.md`](verified-facts.md) or their source, and test only
  what this project does with them.

## Judging "likely to break"

More likely:

- The code is new, or changes often.
- The bug already happened once.
- It deals with time, threads, limits or ordering.
- Many callers depend on it.
- It rarely runs, like a fallback or the failsafe, so a test may be the only
  thing that runs it. A fault drone is a way to reach it.

Settled code, plain data records and pass-through code are the least likely.

## Which check fits which risk

Pick the cheapest check that can see the bug.

| Risk | Cheapest check |
|---|---|
| A wrong decision from given readings | Unit test |
| A change that plays out over several ticks | Unit test that ticks it with made-up snapshots at set times |
| A mock drifting from the real drone | Contract test on both adapters |
| A broken structural rule | Fitness function |
| Timing, ordering, a loop that never ends | Program test on the sim clock |
| A program wired up wrong on the commit that flies | Mock run at the desk |
| Physics, sensors, firmware, hardware | Field test |

## When to delete a test

Only when a change already touches it:

- The behavior it guards is gone.
- It breaks on refactors that keep the behavior, and has never found a bug.
- Another test in its folder catches every bug it catches.
- It's slow or flaky, and a faster check covers the same risk.

## Questions for a test list

1. Could the bug it names really happen here?
2. Does it test through a boundary, or reach inside one?
3. Would it still pass after a refactor that keeps the behavior?
4. Does another test, pyright or a fitness function already catch that bug?
5. Is this the cheapest check that can see it?
6. Could it be one more case of an existing parametrized test?
