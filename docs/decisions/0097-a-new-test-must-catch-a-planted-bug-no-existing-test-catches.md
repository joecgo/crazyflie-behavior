# 0097: A new test must catch a planted bug no existing test catches

- **Status:** Superseded by [0108](0108-new-tests-come-from-an-approved-list-and-must-catch-their-planted-bug-alone-in-their-test-folder.md) (2026-12-07): the duplicate check runs the new test's folder, not the whole suite, and one plant per test is enough outside safety code. The unique-catch rule and the two looks (backlog #174, closed) still hold.
- **Date:** 2026-11-29
- **Origin:** AI recommendation accepted (the question came from Joe, after an outside review called the suite bloated)

## Context

The suite has 1,265 tests (868 test functions) and 16.3k lines, against 6.7k
lines of source; it runs in 44 s. Bug planting proves each test fails on some
planted bug, but not that it fails on one no other test catches, so tests can
overlap. Refactors haven't been breaking tests, so brittleness isn't the
problem; overlap and the context the tests cost are.

## Options considered

- **A. Unique catch:** a new test must catch a planted bug the existing tests
  miss; otherwise it becomes a case of a parametrized test or is dropped.
- **B. Prefer parametrize:** a style rule only; proves nothing.
- **C. A budget** (a ratio of test lines to source): easy to check, says
  nothing about value, and pushes out safety tests first.

For the tests already written: two targeted looks (chosen), none, or a full
audit module by module (costly, and risks dropping safety tests).

## Decision

**A**, plus two targeted looks. When bug planting a new test, also run the
existing tests against each plant: the new test must be the only one to fail
on at least one. By hand this is a judgment call until the bug-planting tool
([ADR-0090](0090-a-bug-planting-tool-generates-plants-for-every-named-limit-and-runs-on-demand.md))
can report it.

The two looks: `tests/drone/crazyflie/test_adapter_connect.py` (80 tests) for
overlap, and `tests/docs/` (83 tests), whether it stays pytest tests or folds
into one checker tool. A test is removed only when every planted bug it
catches is still caught by another test. The safety, loop and behavior tests
aren't audited.

## Consequences

- Bug planting costs a little more per new test: one extra run of the suite
  per plant.
- A test that catches a bug alone stays, even if another covers more.
- Follow-ups: backlog #174 (closed) (the two looks) and #175 (closed) (the tool reports a
  test's unique catches).
- No glossary change: *Bug planting* and *Survivor* cover it.
