# 0109: Boundary checks are for safety code only, and no bug-planting tool is built

- **Status:** Accepted. Amended by [ADR-0113](0113-safety-code-limit-tests-use-a-limit-cases-helper-and-the-time-limits-get-one-sweep.md): a `limit_cases` helper and one sweep of the time limits
- **Date:** 2026-12-07
- **Origin:** Mixed. Boundary checks for safety code only: Joe's choice ("its
  too many tests"), going further than Claude's suggestion, which kept them
  for counts anywhere. What safety code covers: an AI recommendation accepted,
  widened at Claude's suggestion to the stale check and the rescue landing.
  Not building the tool: Joe's choice, against this work session's
  recommendation to build it for safety code only (the session before had
  recommended not building it).

## Context

[ADR-0090](0090-a-bug-planting-tool-generates-plants-for-every-named-limit-and-runs-on-demand.md)
asked for boundary plants at every named limit (the other comparison, and a
time limit plus 0.8 of a tick period), and `tools/plant_bugs.py` to generate
them. The tool was never built, and an exact-edge test at every limit adds
many tests. This supersedes ADR-0090.

## Options considered

- **Where boundary checks apply:** every limit (ADR-0090); counts anywhere
  plus safety code; or safety code only.
- **What safety code covers:** the safety layer plus the code in the
  Crazyflie adapter and the tick loop that decides when to land or stop the
  motors; or that, plus the stale check and the rescue landing.
- **The tool:** build it as planned; build it for safety code only, which
  keeps the mechanism the escalation ladder asked for; or don't build it.

## Decision

- **Safety code** is the safety layer, plus any code that decides when to
  land or stop the motors (in the Crazyflie adapter, the tick loop or the
  rescue landing) and the check of whether a reading is stale
  (`Stamped.is_stale` in `snapshot.py`). The stale check and the rescue
  landing's time limit decide what counts as unsafe and when a landing gives
  up, though they sit outside the other three.
- **In safety code,** each new test at a limit gets ADR-0090's boundary
  plants, by hand: the other comparison (`>` ↔ `>=`, `<` ↔ `<=`) and, for a
  time limit, the limit plus 0.8 of a tick period (`0.8 / TICK_RATE`, 0.04 s
  at 20 Hz).
- **Outside safety code,** no exact-edge tests and no limit plants.
- **No tool.** `tools/plant_bugs.py`, its known-survivors list and its review
  step aren't built.

## Consequences

- Accepted risk: an off-by-one outside safety code, such as in a count of
  samples, can go unnoticed.
- Accepted risk: the "limit plus 0.04 s" plant was missed twice (M-206,
  M-217), and the escalation ladder asked for a mechanism. The written rule in
  `docs/coding-style.md` is the only guard, and a written rule is what missed
  them.
- Accepted risk: a limit no test checks is found only when someone plants
  bugs at it by hand. Reading the code missed the 20 such limits the
  2026-11-21 boundary audit's script found.
- Backlog #152 (build the tool) and #175 (the tool reports unique catches)
  are removed.
- Glossary: *Safety code* (new); *Bug planting* and *Survivor* no longer
  mention the tool or its list of known survivors.
