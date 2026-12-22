# 0125: Behaviors run take-off and landing as pure functions, and the snapshot carries the flight state

- **Status:** Accepted, built in three steps. Amended 2026-12-20: step 3 comes before Fetch's first flight. Supersedes [ADR-0055](0055-take-off-and-landing-update-each-tick.md) when step 3 is built; until then its per-tick call stays. Step 1 amends [ADR-0039](0039-the-adapter-decides-may-be-flying.md) ("may be flying" becomes a function of the snapshot). Step 2 amends [ADR-0117](0117-take-off-and-landing-holds-its-phase-as-one-frozen-object-per-phase.md) (no mutable touchdown detector). Step 3 amends [ADR-0030](0030-minimal-safety-layer-for-first-flight.md) and [ADR-0083](0083-every-flight-end-lands-inside-the-tick-loop.md) (what runs after a flight end), [ADR-0084](0084-a-lost-link-is-an-error-and-the-firmware-land-is-a-last-resort.md) (where the landing before the last resort runs) and [ADR-0118](0118-the-mock-adapter-runs-the-crazyflie-adapters-take-off-and-landing-code.md) (the mock no longer runs take-off and landing). Amended by [ADR-0132](0132-behaviors-and-the-safety-rules-decide-from-one-tick-context-the-snapshot-the-flight-state-and-the-limits.md) (2026-12-22, not built): the flight state is beside the snapshot, not in it; and from step 3 on the tick step holds it, updates it once a tick, and keeps in it since when the battery has been low.
- **Date:** 2026-12-19
- **Origin:** Mixed. Mine: the adapter shouldn't run take-off and landing, behaviors run them instead (from an outside review by Gemini that I agreed with), the safety layer checks a behavior's motor stop, and state is a value, as the snapshot is. From Gemini's review, which I agreed with: the pure climb and descent functions, and only facts in the flight state, with every threshold in a function. AI recommendations accepted: the flight state in the snapshot, its fields, the rule for a stopped setpoint stream, the three steps and their timing (I moved step 3 before Fetch's first flight, 2026-12-20), and the landing at the program's exit. The AI first recommended a separate flight layer and argued against behaviors; I overrode that.

## Context

The Crazyflie adapter runs take-off and landing (ADR-0055), and the mock
adapter runs the same code with a hand copy of the rules around it
(ADR-0118). ADR-0055 rejected take-off and landing as behaviors, because the
failsafe's landing and the landing at disconnect run with no behavior. Those
costs came from where the state lives: in fields of an object inside the
adapter, which nothing else can read.

## Options considered

- **A. Behaviors run them, with the flight state in the snapshot (chosen).**
  One path for every command, each judged and recorded, and a thin adapter.
  The largest change: it touches the safety layer, the requests, the
  snapshot, the recording format, the tick step, three behaviors and both
  adapters.
- **B. A flight layer between the safety layer and a thin adapter.** The tick
  step and the safety layer stay as they are. Adds a tier that keeps state,
  and a second interface.
- **C. A step of its own in the tick.** B without the wrapper, but the tick
  step, the programs and the rule on who sends commands change.
- **D. Only share the rules both adapters copy.** Low risk, but the adapter
  still runs the landing.
- **E. Leave it.**

## Decision

**A.** Names of types and fields are working names.

- **The flight state is a frozen value in the snapshot.** A pure function,
  `advance(previous, readings, sent_commands)`, gives the next one. Each
  adapter keeps one variable with the latest. It advances at each snapshot
  and at each send, so a take-off still blocks an estimate reset later in the
  same tick (ADR-0104).
- **It holds facts, never a threshold or a behavior's claim:** when the flight
  started (a take-off or a take-over; none once a motor stop or an emergency
  stop is sent); whether it was taken over; when a motor stop was sent; the
  latest movement command, with when it was first and last sent; the down
  range readings of the last second, unusable ones included; and those
  readings as they were when the descent began.
- **Every judgment is a pure function that takes the tuning:**
  `may_be_flying`, `is_in_initial_climb`, `has_touched_down`, and whether the
  link can close. There is one `may_be_flying`, used everywhere.
- **The climb and the descent are pure functions,** which a behavior runs on
  each tick. The failsafe landing is a behavior too: the tick step runs it in
  place of the program's behavior after a flight end.
- **The safety layer judges each of their commands.** It approves a motor stop
  when the drone isn't flying, touchdown is confirmed or the descent's time
  limit is up. If a setpoint stream stops in flight, it ends the flight, so
  the failsafe landing starts.
- **The flight box applies to `MoveTo`.** A move straight down has rules of
  its own.
- **After an error in our code,** the program's exit runs the same failsafe
  landing, then the last-resort landing if that raises.
- **Portability:** the climb and descent functions know about the bad-flow
  zone. The requests keep generic names, such as climbing level at a speed
  (ADR-0006).

**The steps:**

1. The flight state in the snapshot, and the functions that judge it.
2. The climb and the descent as pure functions, still run by the adapter.
3. Behaviors and the failsafe landing run them, and they leave the adapter.

Steps 1 and 2 come after the rule lists (backlog #212) and before the rest of
#30. Step 3 comes before Fetch's first flight (amended 2026-12-20; it came
after): Fetch takes off and lands every round, so it's written once, on the
climb and descent functions, not rewritten when step 3 lands.

## Failure modes

- **Inputs:** a missing or stale drone status counts as flying once a flight
  has started (ADR-0032). A missing, stale or unusable down range reading
  restarts the touchdown check, and the descent's time limit ends the landing.
- **The status lag:** for about 2 s after a motor stop the drone status still
  says flying. `may_be_flying` says no, because no flight is started. Closing
  the link still waits for the status, because a motor stop was sent (ADR-0058).
- **The readings kept:** a tick with no new packet adds nothing, and age counts
  from the snapshot's time, both as today. `has_touched_down` counts only
  readings that arrived since the descent began: floor readings from before a
  take-off would otherwise confirm a touchdown as the drone lifts off. That is
  never earlier than today's check, and at most the touchdown hold (0.3 s) later.
- **Backups:** a behavior's landing, the failsafe landing and the landing at
  the program's exit share the same functions and flight state, so a bug there
  reaches all three, as one in today's landing code does. Only the last-resort
  landing is independent. The safety layer's check of a motor stop reads the
  same down range as the landing: it catches a wrong behavior, not a wrong
  reading.
- **Never:** a motor stop approved in flight before touchdown or the time
  limit; a way down refused, even with no drone status; a taken-over flight
  counted as not flying; a zero-thrust setpoint from closing the link on a
  drone that may be flying (ADR-0038).
- **Always eventually:** after a flight end or an error, the drone lands and
  its motors stop: in the tick loop, at the program's exit, or by the
  last-resort landing. A lost link stays the exception (ADR-0084).

## Consequences

- **Risk I accept knowingly:** a bug in a behavior can now stop the setpoints
  in the bad-flow zone, which the adapter's own update prevents today. One
  safety rule guards it, and steering mode needs that rule anyway.
- **Risk I accept knowingly (amended 2026-12-20):** step 3, the largest step,
  comes before Fetch flies. That's one more build, project review and
  field-test session first, and Fetch's first flight is also the first game
  flight on the new take-off and landing code.
- Easier: the landing is tested as values in and out; every command in the
  tick loop is judged, and from step 3 recorded; the mock's copy of the rules
  and the fitness function that compares it go.
- Harder: step 2 rewrites landing code that has flown. The three transcript
  tests ADR-0093 cut come back first, written on the code before the change, as
  ADR-0117 did.
- **Flights:** Failsafe low and Failsafe high after step 2, in the session #212
  needs anyway. Hover, Failsafe low and Failsafe high after step 3, before
  Fetch's first flight.
- The take-off and landing tuning group leaves the Crazyflie adapter, since the
  safety layer and behaviors can't import it.
- Each step changes `ARCHITECTURE.md` in its own commit.
- Follow-ups: steps 1 and 2 (backlog #215); step 3 and its open questions
  (#216). Step 3 changes the hover test and failsafe test, so their move to
  one frozen object per state (#209, ADR-0122) comes with it.
- Glossary: *Flight state* and *Failsafe landing*, proposed for my OK. *May be
  flying* and the phase rows change with the step that changes them.
