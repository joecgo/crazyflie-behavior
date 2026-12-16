# 0102: `connect()` raises while a link is still open, in both adapters

- **Status:** Accepted
- **Date:** 2026-12-03
- **Origin:** Mixed: guarding against opening a link twice was my idea
  ([PR 31 comment on `link.py`](https://github.com/joecgo/crazyflie-behavior/pull/31#discussion_r4771744647)),
  as an early return; raising instead, and in both adapters, were AI
  recommendations accepted.

## Context

Backlog #164 (closed), from the project review of closed #157's D13 (2026-11-25). Nothing
stopped a second `connect()` before `disconnect()`. The Crazyflie adapter's
`connect()` builds fresh parts first, so the open link's part was replaced
without being closed: cflib's open link and its threads were left with
nothing to close them, with a drone that may be flying. No program connects
twice today. The link counts as open from the start of `open()` until
`close()`, so also after a lost link.

## Options considered

- **A. Raise while a link is open:** a second `connect()` fails loudly and
  touches nothing.
- **B. Return early while a link is open** (my first idea): after a lost
  link, it would look like a successful connect.
- **C. Close the old link first**, only its radio link if the drone may be
  flying: more code and more cases to test, for a call no program makes.
- **D. Accept it:** no program connects twice.

## Decision

A. `connect()` raises `RuntimeError` while a link is open, after a lost link
too: `disconnect()` comes first, and it closes a lost link without landing
(ADR-0084). The check is the first thing `connect()` does, before it builds
a new link part: a check after that would read the new, unopened link and
never raise (reason corrected 2026-12-14, M-334). The drone interface's
`connect()` docstring states it, and the mock adapter raises the same way, so
a program's tests on the mock catch a second connect without hardware.
`CrazyflieLink._init_drivers_once()` stays: a connect after `disconnect()`
still opens a new link part, and cflib's driver list is one for the program.

## Failure modes

- **Inputs:** whether the link is open (`has_link_to_close`), read on the
  calling thread. A lost link counts as open, so the program must
  disconnect before connecting again.
- **Never:** a second `connect()` closes, replaces or orphans the open link
  of a drone that may be flying.
- **Always eventually:** the open link is closed by `disconnect()`, as
  before.

## Consequences

- A test that connected again after a lost link without `disconnect()` now
  shuts the link down first.
- Backlog #164 is removed. No glossary change.
