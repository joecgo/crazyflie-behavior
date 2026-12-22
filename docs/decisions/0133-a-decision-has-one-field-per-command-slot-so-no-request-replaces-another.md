# 0133: A decision has one field per command slot, so no request replaces another

- **Status:** Accepted, not built. Amends [ADR-0025](0025-safety-pre-check-and-command-slots.md) (a later request no longer replaces an earlier one), [ADR-0128](0128-a-behavior-is-a-pure-decide-function-the-tick-step-repeats-until-every-request-is-approved.md) (a decision's requests are fields, not a list), [ADR-0129](0129-a-tick-logger-writes-a-ticks-messages-just-before-the-send-and-refusals-once-per-streak.md) (no replaced requests in the tick logger, when it runs, and its module), and [ADR-0087](0087-a-recordings-first-version-strings-for-non-finite-floats-no-adapter-events-and-a-last-line.md) and [ADR-0088](0088-the-recorder-sits-in-the-tick-step-takes-timing-from-a-loop-callable-and-never-stops-a-flight.md) (a recording has no replaced requests).
- **Date:** 2026-12-22
- **Origin:** AI recommendation accepted, for every part. The rule it ends, a later request replacing the earlier one with a warning, was mine (ADR-0025).

## Context

ADR-0025 lets a later request replace an earlier one in the same command slot,
with a warning. That suits a behavior that asks as it goes. With ADR-0128 a
behavior returns one finished decision, so two moves in it can only be a bug. In
all 40 recordings, no tick had two requests: 8,601 ticks, 130 of them with a
request (counted 2026-12-22, `drafts/218/count_replaced.py`, not in the
repository).

## Options considered

- **A. A field per command slot (chosen).** Two moves can't be written, so nothing
  has to check for them. A new command slot, such as the LEDs, is a new field.
- **B. A tuple of requests, checked when it's built.** A new slot changes nothing,
  but a bug that no test reached raises in flight and ends the flight.
- **C. A tuple, and the later one wins, as today.** The bug only shows as a
  warning.

## Decision

**A.** Names are working names.

- **`Decision`** has `movement`, `buzzer` and `estimate_reset`, each a request or
  None, beside the status, the next state and the log messages. Writing
  `movement=` twice is a syntax error, and pyright rejects a sound in `movement`
  (tried with the project's request types, 2026-12-22).
- **Replaced requests go:** the warning, the type, the recording's field and their
  half of the tick logger's conditions. One case is left, at most once a run: a
  behavior ends in flight on a tick where it also asked for a move, and the flight
  end's `Land()` takes the move's place. The recording has the decision and the
  flight end reason, so nothing is lost.
- **The tick logger runs before the flight end is set,** so the log gives the
  behavior's reason before "The flight is over". Its module is
  `loop/tick_logger.py`: only the tick step uses it, and it has state of its own.
- **A log message carries its level:** `LogMessage.info(...)`, `.warning(...)` or
  `.error(...)`. The level is a small enum, so no behavior module imports
  `logging`, and the fitness function for that is one check.

## Failure modes

- **Inputs:** nothing changes. Every request is still judged.
- **Backups:** none change.
- **Never:** a behavior's move sent on the tick its flight ends. The landing takes
  its place, as today (ADR-0083).
- **Always eventually:** the drone lands after a flight end (ADR-0083).

## Consequences

- Easier: the safety layer and the tick logger get smaller, and the four tests of
  replaced requests go.
- Harder: a behavior tree has to choose when two of its branches both want to move.
- **Accepted:** whoever reads a recording has to know that a flight end's landing
  takes the move's place.
- A take-off and an estimate reset can still sit in one decision. [ADR-0132](0132-behaviors-and-the-safety-rules-decide-from-one-tick-context-the-snapshot-the-flight-state-and-the-limits.md) says what
  refuses them.
- Built with ADR-0128, in the same format version (backlog #218).
- Glossary: *Decision* and *Tick logger* reworded, on my OK. With the build,
  *Command slot* and *Recording event* reworded, and *Replaced request*
  deprecated.
