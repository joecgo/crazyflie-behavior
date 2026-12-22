# 0128: A behavior is a pure decide function, which the tick step repeats until every request is approved

- **Status:** Accepted, not built. Amends [ADR-0025](0025-safety-pre-check-and-command-slots.md) (requests are judged after the behavior decides, not one by one as it asks), [ADR-0088](0088-the-recorder-sits-in-the-tick-step-takes-timing-from-a-loop-callable-and-never-stops-a-flight.md) (no `ask` for the recorder to wrap) and [ADR-0122](0122-a-behavior-holds-its-state-as-one-frozen-object-per-state-and-its-tick-returns-a-status-the-tick-step-keeps.md) (what a behavior returns, who keeps its state, and no `_start_<state>` methods). Amended by [ADR-0129](0129-a-tick-logger-writes-a-ticks-messages-just-before-the-send-and-refusals-once-per-streak.md) (2026-12-22, not built): the tick step hands its log messages and refusals to the tick logger, which writes them. Amended by [ADR-0132](0132-behaviors-and-the-safety-rules-decide-from-one-tick-context-the-snapshot-the-flight-state-and-the-limits.md) (2026-12-22, not built): what `tick` holds. Amended by [ADR-0133](0133-a-decision-has-one-field-per-command-slot-so-no-request-replaces-another.md) (2026-12-22, not built): a decision's requests are fields, one for each command slot.
- **Date:** 2026-12-21
- **Origin:** Mixed. Mine: a behavior as a pure function with a frozen state, keeping a record of every judgment, a second choice in the same tick, the name `decide`, rejecting the generator and the option lists, and a refusal that says more than a sentence. From Gemini, which I asked: sending only the last attempt's requests, and an explicit end when the limit runs out. AI recommendations accepted: starting each attempt from the original state, every behavior using it, the attempt limit's range and default, and the tick step writing the log messages.

## Context

A behavior calls `ask` in the middle of deciding, gets a verdict and changes
its own fields. So deciding, judging and changing state are braided together,
and a behavior can't be tested as values in and out. The code inside the I/O
boundary is moving to pure functions on frozen state (ADR-0125). What makes it
hard is a refusal: the behavior may want something else instead, in the same
tick.

## Options considered

- **A. Decide, judge, and decide again from the start (chosen).** The behavior
  is a plain function. It may run several times in a tick.
- **B. Pass the judging function in.** The behavior carries the record of
  verdicts from call to call, and can lose it.
- **C. A generator** that hands out each request and is resumed with the
  verdict. It ties what the behavior wants to when it's paused and resumed.
- **D. Return options in order of preference,** each with its next state. No
  second run, but more types to learn, and no logic on why one was refused.
- **E. Handle a refusal on the next tick.** The simplest, but 50 ms late, and
  for one tick the state says "taking off" when the take-off was refused.

## Decision

**A.** Names are working names.

- **A behavior is a frozen object** with its tuning, a start state, and
  `decide(state, tick, refusals) -> Decision`, a pure function. `tick` holds
  this tick's facts: the snapshot and the operator's inputs. A `Decision` holds
  the status, the next state, the requests and the log messages.
- **The tick step runs the loop, once for every behavior:** decide, judge every
  request, and stop if all are approved. Otherwise it throws the attempt away
  and decides again with the refusals so far. Every attempt starts from the
  tick's original state. Only the last attempt's requests are sent and only its
  state is kept, as Clojure's `swap!` retries a function on the original value.
- **A refusal** holds the whole request, the rule that refused it, and the
  reason as a sentence. A refused move to one point says nothing about another,
  and the rule tells a behavior whether another point could help. Refusals last
  one tick.
- **The attempt limit** is a tuning value of the tick's, 10 by default, with an
  override range of 1-100. When it runs out, nothing from the behavior is sent
  and the behavior ends failed. It guards against a behavior that never
  settles; one that reaches it in normal play is fixed, not given a higher
  limit.
- **The tick step logs.** Only the final attempt's messages, and each refusal
  as a refusal, so an abandoned attempt never reads as something that happened.
- **The recording keeps every attempt,** with its verdicts.
- **Every behavior moves to it,** so the tick step has one way to run them. The
  hover test and failsafe test are rewritten before Fetch's first flight anyway
  (backlog #209 and #216).

## Failure modes

- **Inputs:** a missing or stale value is refused by the safety layer's rules
  as today, and the refusal says so. The safety pre-check still runs first, and
  a behavior never decides after it fails.
- **Backups:** the attempt limit runs on the tick loop's thread. It stops a
  behavior that never settles, not one that hangs inside `decide`, which only
  the hang watchdog reports (ADR-0026).
- **Never:** a request sent from an abandoned attempt; a state kept from one; a
  request sent without being judged.
- **Always eventually:** a tick ends its attempts. A behavior that ends failed
  while the drone may be flying sets the flight end, and the safety layer lands
  it (ADR-0083).

## Consequences

- Easier: a behavior is tested by comparing values, with no fake `ask`. A
  behavior tree fits later without changing the tick step: a leaf whose request
  was refused fails, and its selector tries the next one.
- Harder: `decide` may run several times in a tick, so it must be pure: no log,
  no counting its own calls, and time only from the snapshot.
- **All or nothing:** one refused request throws out the others beside it, so a
  behavior that ignores a refusal ends failed at the limit. Buzzer requests are
  always approved today, so a sound can't throw out a movement.
- The limit's range: the quickest refusal took 2.7 microseconds to judge on the
  development PC (2026-12-21), and each attempt also decides and searches the
  refusals. I first wanted up to 100,000, which could hold a tick long enough
  for the firmware to drop the drone. The time of 100 attempts is to be measured
  when this is built.
- A fitness function checks that a behavior class is frozen. That `decide` is
  pure is checked in review, and by a test that runs it twice and compares.
- Changes `ARCHITECTURE.md`'s row for `Behavior.tick` and the recording format,
  in the build's own change.
- Follow-up: build this (backlog #218, with code sketches and examples in its
  [notes](../decision-backlog/218.md)). Related: whether a recording names the broken rule (backlog #214, closed by
  ADR-0131, whose enum names a refusal's rule), and how Fetch's states are written
  (backlog #213).
- Glossary: *Decision*, *Refusal*, *Attempt* and *Attempt limit* added, on my
  OK.
