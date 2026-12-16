# 0108: New tests come from an approved list and must catch their planted bug alone in their test folder

- **Status:** Accepted
- **Date:** 2026-12-07
- **Origin:** Mixed. Keeping only tests for what's likely to break: Joe's
  idea. Checking for duplicates within the module, not the whole suite: Joe's
  choice, narrowing an AI suggestion (the module first, the whole suite only if
  nothing in the module fails). The approved test list, the test folder as the
  module, and one plant per test everywhere: AI recommendations accepted. Joe
  had asked whether bug planting should be optional.

## Context

Bug planting each new test and running the whole suite (about 44 s, ADR-0097)
against every plant made adding a test slow, and changes added more tests than
Joe wanted. Supersedes
[ADR-0097](0097-a-new-test-must-catch-a-planted-bug-no-existing-test-catches.md)'s
whole-suite run; its unique-catch rule and its two looks (backlog #174, closed) still
hold.

## Options considered

- **Choosing tests:** Claude decides (as before), or Joe approves a list first.
- **Where the duplicate check looks:** the whole suite (ADR-0097); the module
  first and the whole suite only if nothing there fails; every test file for
  the source file; only the edited test file; or the test folder that mirrors
  the source's folder.
- **Where bug planting is required:** fully everywhere (as before); in safety
  code only; nowhere; or one plant everywhere and fully in safety code.

## Decision

1. **Joe approves a test list first.** Before writing tests, Claude lists each
   test's name, the bug it would catch, and why that's likely to break as the
   project grows; Joe cuts any test they don't want. New code counts as likely
   to break, and so does a bug that already happened (a field finding or a
   logged mistake). Safety code's tests aren't cut for being unlikely to
   break: a failsafe that rarely changes still needs its test.
2. **One plant per new test, everywhere:** the bug the list names for it. The
   test must fail on it, on its own, without hanging. In safety code, bug
   planting stays full: every small way to break the behavior the test
   guards, plus the boundary plants of
   [ADR-0109](0109-boundary-checks-are-for-safety-code-only-and-no-bug-planting-tool-is-built.md).
3. **The duplicate check runs the test's folder,** the folder under `tests/`
   that mirrors the source's (`tests/drone/crazyflie/` for the Crazyflie
   adapter: 403 tests in 8.4 s on 2026-12-07). The new test must be the only
   one there to fail on at least one plant; otherwise it becomes a
   parametrized case of an existing test or is dropped.

The folder is one command and needs no judgment about which test files belong
to a source file. One plant still shows a test that can't fail, which only
bug planting found in M-015 and M-201.

## Consequences

- Accepted risk: a new test is kept although a test in another folder already
  catches the same bug (a tick-loop test that catches an adapter bug), so some
  overlap gets through.
- Accepted risk: outside safety code, one plant shows the test can fail, not
  that it catches every way its behavior can break.
- Accepted risk: "likely to break" is a judgment, and code that seemed stable
  can still break.
- One more step for Joe in each change that adds tests.
- The check stays by hand: no tool reports a test's unique catches (ADR-0109).
- `docs/coding-style.md` ("Tests") says how. `CLAUDE.md`'s definition of done
  doesn't change: new tests are still proven by bug planting.
- Glossary: *Safety code* (new), *Bug planting* reworded.
