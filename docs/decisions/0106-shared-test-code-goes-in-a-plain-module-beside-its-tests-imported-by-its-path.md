# 0106: Shared test code goes in a plain module beside its tests, imported by its path

- **Status:** Accepted
- **Date:** 2026-12-06
- **Origin:** AI recommendation accepted. Corrected before its first commit: the fake moved from `tests/drone/crazyflie/` to `tests/` once two more of its users turned up (M-364).

## Context

Backlog #158 (closed) replaces the adapter tests' fakes with one shared cflib fake
([ADR-0093](0093-the-crazyflie-adapter-splits-into-parts-with-take-off-and-landing-free-of-cflib.md)).
Today each test file keeps its own copy: two `FakeCflib`s (connect,
transcripts), three `fake_link` fixtures, two `StreamingSimClock`s, two
`BoundedSimClock`s, and `update_from_a_new_snapshot` in several files. Two
files outside that folder, `tests/drone/test_commands_need_a_snapshot.py` and
`tests/safety/test_failsafe_with_the_crazyflie_adapter.py`, keep bare mocks of
their own for the same adapter. Under
pytest's importlib mode ([ADR-0010](0010-code-foundations.md)) a test file
can't import another test file, so the question was where shared test code
lives.

## Options considered

- **A. A plain module beside its tests, imported by its path:** a file not
  named `test_*`, imported as `tests.<folder>.<module>`. The repository root
  is already on the import path (`pyproject.toml`'s `pythonpath`), which is
  how `tests/docs/` imports `tools/`. Fixtures that build it go in the
  folder's `conftest.py`. Keeps strict typing; makes `tests` importable.
- **B. Everything in a `conftest.py`:** no new import route, but nothing can
  import from a `conftest.py`, so test signatures can't name the fake's type,
  and helper functions become fixtures that return functions.
- **C. pytest's default import mode, with `__init__.py` in every test
  folder:** changes ADR-0010's configuration, makes test files with the same
  name clash, and lets test files depend on each other.

## Decision

A. Test code that two test files need goes in one plain module in the
nearest folder that holds both, imported by its path. The shared cflib fake's
users are in `tests/drone/crazyflie/`, `tests/drone/` and `tests/safety/`, so
it is `tests/fake_cflib.py`, imported as
`from tests.fake_cflib import FakeCflib`, and its fixtures go in the root
`tests/conftest.py` (a fixture runs only for a test that asks for it by
name). Every test signature can then name the fake's real type, and the
route is one the repo already uses.

ADR-0100's rule applies to test code too: one module per job, never a copy in
each file, never a catch-all. A fake is named for what it stands in for
(`fake_cflib.py`); shared helper functions go in a module ending in `helpers`.

The risk accepted: `tests` becomes importable by name. Two fitness functions
guard it.

## Consequences

- Easier: one copy of the fake, its clocks and its helpers, with full typing.
- Fitness functions: no file imports a `test_*` module; nothing in `src/`
  imports `tests`.
- Built with #158 (closed). What the fake is built from is
  [ADR-0107](0107-the-shared-cflib-fake-grows-from-connects-fake-with-a-plain-parent-mock.md).
- No glossary change.
