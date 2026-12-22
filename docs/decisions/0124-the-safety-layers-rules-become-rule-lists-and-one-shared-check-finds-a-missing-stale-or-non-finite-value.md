# 0124: The safety layer's rules become rule lists, and one shared check finds a missing, stale or non-finite value

- **Status:** Accepted. Amends [ADR-0030](0030-minimal-safety-layer-for-first-flight.md) (how the safety pre-check's and the request judging's rules are written; they stay plain functions). Amended by [ADR-0130](0130-the-safety-rules-live-in-a-module-that-only-decides-and-the-safety-layer-acts-on-their-answers.md) (2026-12-22): the rules live in `safety/rules.py`, which only decides. Amended by [ADR-0131](0131-a-recording-names-each-broken-safety-rule-beside-its-reason-and-a-new-rule-needs-no-new-format-version.md) (2026-12-22, not built): a rule gives its name with the reason.
- **Date:** 2026-12-19
- **Origin:** Mixed. Rules in place of conditionals, after Rich Hickey's talk *Simple Made Easy*, and preferring them in the coding style and the review checklist: mine. Starting with the safety layer, a plain list instead of a rule engine, the shared check, and leaving behaviors on `match` for now: AI recommendations accepted. That a rule can carry its own outcome, not only pass or fail, came from Gemini.

## Context

The safety pre-check and the judging of command requests are chains of `if`s
that grow with each new rule. `MoveTo`'s rule (ADR-0123), a geofence and
severity levels (backlog #8) will add more. The same question, whether a value
is missing, stale or not finite, is also written out by hand each time: ten
finiteness checks in `safety_layer.py`, and two functions in the Crazyflie
adapter. Five logged mistakes let a NaN or an infinity past one of them
(M-032, M-177, M-348, M-374, M-376).

## Options considered

- **A. Rule lists in the safety layer, and one shared check** for a missing,
  stale or non-finite value, which the adapter uses too. A new rule is a
  function and a line in a list. Flown safety code changes.
- **B. Only the shared check.** Small, and it stops the repeated mistake, but
  the chains keep growing.
- **C. Leave it.** Flown code stays untouched, and `MoveTo`'s rule is written
  by hand.

Set aside: a rule engine, which pays off when rules feed each other (here a
function call does that); events inside the tick, since every part of a tick
decides from one snapshot (ADR-0007); and a table of transitions for
behaviors. Tried on the hover test, that table passes the same tests in about
the same length, but the work a step does on every tick, such as playing
"Charge", stays outside it.

## Decision

**A.** The rules are policy, and the code that acts on them shouldn't change
when one of them does.

- **A safety rule is a small function:** the snapshot and the limits in; why
  the snapshot breaks the rule, or None, out. It stores nothing, and its answer
  doesn't depend on the rules before it.
- **Each place has its own list, a plain tuple:** the pre-check on every tick,
  the pre-check in flight outside the initial climb, and each request type that
  has rules. The pre-check reports every broken rule; a request is refused with
  the first. So the order decides only which reason a refusal gives, never the
  verdict.
- **`judge` keeps its `match`** to pick the list, so pyright reports a request
  type without one.
- **One function beside `Stamped` in `snapshot.py`** says whether a value is
  missing, stale or not finite. The safety layer's rules use it, and so do the
  adapter's `has_fresh_flow` and `get_fresh_down_distance`.
- **Elsewhere, a rule list is preferred over conditionals when it keeps the
  rules apart from the code that uses them** (coding style, "Patterns to
  avoid"; `REVIEW.md` Q-62). `if` and `match` stay where the order of the
  checks matters (a landing), a check needs the answer of the one before
  (`--set`), or what a check means depends on the state. So behaviors keep
  ADR-0122's `match`, until Fetch's states are written both ways and compared
  (backlog #213).
- **Built before the rest of backlog #30,** so `MoveTo`'s rule is a list from
  the start.

## Failure modes

- **Inputs:** nothing changes for a missing, stale or non-finite value: it
  fails the pre-check, or the request is refused. The missing-value table
  (ADR-0110) checks that from outside, and is never built from the lists.
- **A rule that's written but not listed doesn't run.** Pyright reports one
  that's in no list. Only a test catches one missing from a single list: in a
  trial, dropping each of the 19 entries in turn failed a test for all but the
  estimate reset's in-flight rule. Its test is fixed with this ADR.
- **Backups (a risk I accept):** a bug in the shared check reaches the safety
  layer and the landing together, as one in `Stamped.is_stale` already would.
- **Never:** a rule that sends a command, keeps state or waits.
- **Always eventually:** a failed pre-check still ends with the drone landed
  and its motors off (ADR-0030).

## Consequences

- Easier: a rule is read, tested and added on its own. If severity levels come
  (backlog #8), each rule can name its response.
- Harder: a reader goes from the list to each function. The build changes
  flown safety code, so it needs a project review, and Failsafe low and
  Failsafe high flown again.
- Follow-ups: build it (backlog #212); Fetch's states both ways (#213);
  whether a recording names the broken rule (#214, closed by ADR-0131).
  Backlog #58 decides what a landing does with a position estimate the shared
  check rejects.
- Glossary: *Rule list* added, on my OK.
