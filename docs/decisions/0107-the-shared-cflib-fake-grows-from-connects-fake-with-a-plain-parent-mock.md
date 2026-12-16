# 0107: The shared cflib fake grows from connect's fake, with a plain parent mock

- **Status:** Accepted
- **Date:** 2026-12-06
- **Origin:** Mixed: Joe questioned option A's cost and leaned to B. Claude first recommended A on two overstated costs (M-363); B with its exact wiring was then an AI recommendation accepted, checked by a fresh Opus pass that ran the tests.

## Context

Backlog #158 (closed) replaces the Crazyflie adapter tests' cflib fakes with one, so
the adapter's test-only forwarding properties can go
([ADR-0093](0093-the-crazyflie-adapter-splits-into-parts-with-take-off-and-landing-free-of-cflib.md)).
[ADR-0106](0106-shared-test-code-goes-in-a-plain-module-beside-its-tests-imported-by-its-path.md)
put it in `tests/fake_cflib.py`; this decides what it's built from. Connect's
`FakeCflib` can lose the link before any call, and has parameter writes,
silent blocks and a streaming thread. The transcripts' `FakeCflib` records
every call, constructors included, on one parent mock, and its `FakeDrone`
makes the samples. The other tests use bare mocks and call the adapter's
private callbacks.

## Options considered

- **A. Grow the transcripts' fake:** port connect's features into it, and
  rewrite about 165 lines of the connect tests onto its API.
- **B. Grow connect's fake, wired to a parent mock:** no connect test changes,
  and the transcripts move onto it with their stored files unchanged.
- **C. Share only the small pieces:** two fakes stay; #158 (closed) stays half done.

Under every option the forwarding properties' users change: 104 lines in 7
files (the fresh pass's count).

## Decision

B. The fake starts from connect's `FakeCflib`, wired so:

- the parent is a plain `MagicMock(name="cflib")`. `SyncCrazyflie()` returns
  `link`, `Crazyflie()` returns `link.cf` (one object, as in cflib), and
  `LogConfig` calls the fake's block maker;
- the log blocks stay attached to `link`, so `link.mock_calls` and the
  lost-link counting don't change;
- the transcripts' text function writes `SyncCrazyflie().cf.` as
  `Crazyflie().`, in three rules: two names of one object;
- the fake drone becomes a helper that writes the fake's samples.

Why: it changes the least, and the stored transcripts and the unchanged connect
tests check each other while the fakes merge. The fresh pass ran this wiring:
every connect test passed unchanged and both transcripts matched byte for byte.

**The pitfall:** the parent must stay a plain mock. A mock makes its children
from its own class, so a parent built from connect's call-counting class
counts calls that `link.mock_calls` doesn't hold. In the pass's experiment, all
71 lost-link cases then lost the link before the wrong call. Each case will
check that the link was lost before the call it names.

**What the build needs** (the pass's findings):

- One streaming clock that streams after each wait, as the transcripts' does,
  so their stored files stay byte for byte; the 2 connect tests that use
  `ValueArrivesAtTheDeadlineClock` change instead.
- A way to send one block's values at a given time and to mute one block, so
  a test can make a value stale.
- No `reset_mock()` after connect: it silently stops the fake losing the link.
  Tests mark where connect ended.
- After a real connect the position estimate is never empty again, so the four
  tests that need none (three landing, one commands) test take-off and landing
  directly.
- The same bugs planted by hand before and after (closed #152's tool isn't built).

## Consequences

- Easier: one fake for every test of the Crazyflie adapter, and the forwarding
  properties go.
- Harder: the landing and take-off tests connect first, and one state packet
  sets the position, velocity and status together.
- Built with #158 (closed); no new backlog row. No glossary change.
