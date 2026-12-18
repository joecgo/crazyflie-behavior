# 0121: Take-off and landing events reach the recording through a drone interface method the tick step reads after the send; format version 3; the committed version 2 recordings are converted

- **Status:** Accepted. Amends [ADR-0087](0087-a-recordings-first-version-strings-for-non-finite-floats-no-adapter-events-and-a-last-line.md) (its events part, and its converted output, which now takes the current format version with a converted mark) and [ADR-0034](0034-recorded-flights-as-json-lines.md) (its 2026-12-11 amendment, for the version 2 recordings).
- **Date:** 2026-12-17
- **Origin:** AI recommendation accepted, for all three parts (backlog #146,
  through `/decide`). I asked why the event list over every log line before
  choosing it. Reading the events in the tick step's `finally`, so a tick that
  raises keeps them, came from the project review and was accepted (2026-12-17), and so did the
  header's converted mark and how the converter reads version 2.

## Context

ADR-0087's first version records only the tick step's and the safety
layer's events. The take-off and landing phase ([ADR-0117](0117-take-off-and-landing-holds-its-phase-as-one-frozen-object-per-phase.md))
and how touchdown happened aren't recorded, so the touchdown detector's
replay has nothing to compare with (backlog #146). The phase changes in two
places: in `update_take_off_and_landing()`, and in commands the safety layer
sends at the end of the tick (`land()` during the initial climb starts the
final descent at once). The snapshot is taken before both. Recordings are at
format version 2, and a reader refuses any other version (ADR-0034,
amendment 2026-12-11); the committed recordings, the mock runs included, are version 2, except
the first one, from 2026-11-26, at version 1.

## Options considered

- **How the events reach the recording:** (A) a drone interface method the
  tick step calls once after the send, returning the take-off and landing
  events since the last call; (B) one phase field in the snapshot, in place
  of `is_in_initial_climb`; (C) both. B shows a change a tick late, can't
  tell a confirmed touchdown from a time-limit one, and puts the landing
  phases in front of behaviors.
- **Which events:** (A) each phase starting and ending, and how touchdown
  happened; (B) every take-off and landing log line.
- **The version 2 recordings:** (A) a one-off converter to version 3; (B) the
  reader also reads version 2; (C) leave them, readable only by older code.

## Decision

- **A drone interface method, `drain_events()`, read once per tick after
  the send.** It returns the take-off and landing events since the last call and empties
  that list. Each event lands on the tick where it happened, with its
  reason, including one a command started. The tick step reads it in the
  `finally` that hands the recorder the tick step record, just before it, so
  a tick that raises part way still records the events that happened before
  the error (ADR-0088). Only the tick step reads it;
  behaviors never see the events, and the snapshot doesn't change. Every
  adapter implements it; the fault drone passes it on.
- **The events are phase starts and ends, and how touchdown happened,**
  each with the numbers its log line already has: the initial climb started;
  ended with the hand-over; or ended in a landing (its time limit, a stale
  velocity uncertainty, or no flow); the landing approach started; the final
  descent started, level or high-level, reached by the down range or by the
  landing approach's backup time; touchdown confirmed; the final descent's
  time limit up; a landing cancelled; a motor stop or emergency stop that
  ends a phase. The log file keeps every line for people; the recording is
  for code, so its events are only what a replay or a page of recorded flights reads,
  and log wording never becomes part of the format.
- **Format version 3.** Each tick line gains the take-off and landing events,
  and the header gains a converted mark: what the recording was converted
  from, or none for one written during its run. So a converted recording, with
  no take-off and landing events, never reads as a run where none happened.
  The reader still accepts only its own version. A converted recording takes
  the current format version with this mark, not a version of its own as
  ADR-0087 had it.
- **The committed version 2 recordings, the mock runs included, are
  converted once to version 3,** with
  no take-off and landing events, marked as converted from version 2. A small
  converter does it. The reader refuses version 2, so the converter reads
  those lines itself, adds no take-off and landing events to each tick, keeps
  each header's code version and tuning values, and checks its output by
  reading it back with the version 3 reader. I run it once on `recordings/` and
  `recordings/mock-runs/`. This converts them now,
  not only when a replay test needs one (ADR-0034's 2026-12-11 amendment),
  so analysis scripts, and a planned page that shows recorded flights,
  can read them.

## Failure modes

- **Never:** reading the events sends a command, changes the phase or the
  touchdown detector, stops a flight, or raises: it runs in a `finally`,
  where an error would replace the tick's own. A recording error still stops only
  the recording (ADR-0088).
- **Events nobody reads** are dropped. The bench program and the landing at
  disconnect run take-off and landing outside the tick loop, so no tick step
  reads their events; they are dropped there, so the list doesn't keep
  growing, and the landing at disconnect isn't recorded, as before (Joe,
  2026-12-17).
- **A converted version 2 recording** has no take-off and landing events, so
  the touchdown detector's replay can't use it.

## Consequences

- Easier: the touchdown detector's replay (#204) can compare the detector
  with the recorded touchdown, and a page that shows recorded flights can mark
  phase changes.
- Harder: one more drone interface method on every adapter, and one more
  field in each tick line.
- Built: yes (2026-12-18). The events are in
  `take_off_and_landing_events.py`, a module of its own that imports nothing,
  so the recording can import them without importing the drone (Joe,
  2026-12-18). The converter is `tools/convert_recordings_v2_to_v3.py`.
- Glossary: *Event*, renamed *Recording event* (Joe, 2026-12-17), gains the take-off and landing events; *Take-off and
  landing event* added; *Recording*'s converted mark now covers any
  older log or format.
