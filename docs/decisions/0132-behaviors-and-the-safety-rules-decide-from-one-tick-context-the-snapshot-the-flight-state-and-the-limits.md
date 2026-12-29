# 0132: Behaviors and the safety rules decide from one tick context: the snapshot, the flight state and the limits

- **Status:** Accepted, built but for what comes with ADR-0125's step 3 (backlog #216). Amends [ADR-0125](0125-behaviors-run-take-off-and-landing-as-pure-functions-and-the-snapshot-carries-the-flight-state.md) (the flight state is beside the snapshot, not in it; from step 3 on the tick step holds it, and it keeps since when the battery has been low, a fact worked out with a limit), [ADR-0128](0128-a-behavior-is-a-pure-decide-function-the-tick-step-repeats-until-every-request-is-approved.md) (what `tick` holds), [ADR-0115](0115-tuning-values-are-grouped-with-their-owners-passed-in-and-logged-at-start-up-and-in-the-recordings-header.md) and [ADR-0130](0130-the-safety-rules-live-in-a-module-that-only-decides-and-the-safety-layer-acts-on-their-answers.md) (how the limits reach the rules and a behavior, and which safety modules a behavior may import), [ADR-0122](0122-a-behavior-holds-its-state-as-one-frozen-object-per-state-and-its-tick-returns-a-status-the-tick-step-keeps.md) and [ADR-0123](0123-move-to-mode-gets-a-speed-envelope-the-safety-layer-picks-each-moves-duration-inside-it.md) (where a move's deadline comes from, and what ends the wait for a move), and [ADR-0069](0069-low-battery-needs-two-readings-in-a-row.md) (from step 3 on, the snapshot has no previous battery reading).
- **Date:** 2026-12-22
- **Origin:** Mixed. Mine: every behavior knows the flight box and all the other safety limits, so it can avoid a refusal; the snapshot is only the drone's state now, so what we sent and anything from an earlier snapshot go in a frozen value apart from it; the tick step holding that value, over the AI's recommendation of the adapter; a newer movement command ending a move without a failure, over the AI's draft; and the name `TickContext`, over the AI's `TickInputs`. From Gemini, which I asked: the flight state keeps the fact a rule needs, not old readings. AI recommendations accepted: the limits as data in the tick context, moving the whole flight state out of the snapshot and not only the latest move, the safety rules taking the tick context too, moving the battery's part in step 3, and recording the operator's inputs from the first one on.

## Context

ADR-0128 left open what `tick` holds: whether Fetch can see the flight box, and
how it learns the duration the safety layer picks for a move. ADR-0125 had put
what our code has sent into the snapshot, with what the drone reported. The two
are different: the drone's report is late (its status still says flying for
about 2 s after a motor stop), while we know at once what we sent.

## Options considered

The limits:

- **A. As data in the tick context (chosen).** A behavior and the rules read the
  same object. `SafetyTuning` moves to a module a behavior may import.
- **B. Through each behavior's constructor,** as ADR-0115 passes every tuning
  group. A program could give a behavior other limits than the rules use.
- **C. A behavior calls the safety rules.** Exact, but it only hears yes or no,
  and only for this tick.

What our code has sent:

- **D. All of it beside the snapshot (chosen).**
- **E. Only the latest move beside it.** When the flight started would still sit
  with the drone's readings.
- **F. In the snapshot,** as in ADR-0125.

Who holds it between ticks:

- **G. The adapter,** which sends the commands, so it can't miss one. The tick
  step reads it through a method.
- **H. The tick step, from ADR-0125's step 3 on (chosen).** No method to read it,
  and a thinner adapter. The update has to survive a send that fails partway.

## Decision

**A, D and H.** Names other than `TickContext` are working names.

- **`TickContext`** is a frozen value: the snapshot, the flight state and the
  limits. The tick step builds one at the start of each tick, and it doesn't
  change within the tick. The safety pre-check, the rules and the behavior all
  take it: `judge(request, tick)`, `decide(state, tick, refusals)`.
- **The snapshot holds this tick's readings, and nothing from an earlier
  snapshot.** What our code sent, and what has to be remembered, goes in the
  flight state. `may_be_flying` and `is_in_initial_climb` leave the snapshot and
  become functions of the tick context.
- **The flight state keeps the fact a rule needs, not old readings.** So the
  previous battery reading (ADR-0069) becomes the time since when the battery has
  been low. It's the one fact worked out with a limit: everywhere else, only the
  judging functions use one (ADR-0125). So it waits for step 3: until then the
  drone package holds the flight state, and that can't import the safety layer.
  One list of readings stays, the last second of the down range: the final
  descent's time limit needs the highest of them, and one number can't give that
  once the highest is over a second old. What only one behavior needs goes in that
  behavior's own state.
- **The limits** are the safety layer's and the reading limits. The program hands
  them to the tick step, and the safety layer keeps no copy. A check both sides
  make is one method on them, such as whether a point is in the flight box.
- **The safety layer still judges every request.** The limits let a behavior skip
  one it can tell would be refused, so deciding again (ADR-0128) gets rarer.
- **Who holds the flight state:** until step 3 the adapter, which sends the climb,
  the landing and the motor stop itself, and the drone interface has a
  `get_flight_state()`. From step 3 on the tick step, in its one frozen object
  (ADR-0127), updated once a tick, after the sends. Either way the pure function
  `advance` (ADR-0125) works out the next one.
- **A move's deadline:** from the next tick on, a behavior finds its move as it
  was sent, with the duration the safety layer picked, as the flight state's
  latest movement command. A newer movement command ends the move before it, and
  that's never a failure: a behavior that waited on the earlier move goes on and
  decides what comes next.
- **A behavior may import** three safety modules: `requests.py`, `limits.py` and
  `tick_context.py`.
- **The operator's inputs** join the tick context and the recording in one
  change, with the first of them: the launch button (backlog #205).

## Failure modes

- **Inputs:** a missing, stale or non-finite reading is refused as today. A flight
  box set too big misleads the behavior and the rules alike, so only its override
  range guards it (ADR-0116).
- **The battery:** the rule still needs two low reports in a row, and a report
  counts once however many ticks see it, since one comes about once a second. In
  20,000 random runs of stand-in code, the fact and today's rule failed on the
  same tick (`drafts/218/battery_low_since.py`, not in the repository). Two
  reports inside one tick, as after a radio gap, count as the later one only.
- **Backups:** the program's exit lands the drone by the tick step's flight state,
  so a wrong one reaches that landing too. With none yet, as after a failed
  connect, the link closes as for a flying drone, as today (ADR-0038).
- **Never:** a flight state that says no flight has started after a take-off that
  may have gone out. When a later send in the tick raises, an update written after
  the sends is skipped (tried with stand-in types, `drafts/218/send_raises.py`,
  not in the repository), and closing the link would then drop the drone. So a
  take-off counts from before its send, a motor stop only once its send has
  returned, and the update runs after an error too.
- **Never:** an estimate reset sent beside a take-off. Today the adapter ignores
  it, because it has already counted the take-off (ADR-0104). The rules see only
  the start of the tick, so from step 3 on they have to refuse the two together.
- **Always eventually:** the drone lands and its motors stop, as in ADR-0125. A
  wait for a move ends too: on arrival, at its deadline (ADR-0122), or when a newer
  movement command goes out.

## Consequences

- Easier: Fetch can leave out the grid points outside the flight box before it
  takes off. The rules know what we sent, so they can refuse a hover on the floor,
  which today is approved and then ignored by the adapter.
- Harder: 25 test files use the fields that leave the snapshot. ADR-0125 was going
  to change them anyway, for its two judgments.
- **Pitfall accepted:** a behavior that plans right up to a limit leaves no room
  for drift or battery sag, so it needs a margin of its own.
- **Accepted:** from step 3 on, the failsafe tests' forged low battery fires up to
  1 s later: the fault drone can forge only the snapshot, so the rule waits for a
  second forged report. Until step 3, the previous battery reading is the one
  exception to the rule on snapshots.
- **Accepted:** a rule can read everything a tick has, the operator's inputs too.
- A recording keeps the flight state beside the snapshot, from #215's format
  version on.
- The builds change `CLAUDE.md`'s rule on what a behavior may import,
  `ARCHITECTURE.md`, and the fitness functions on a behavior's imports and on
  `rules.py`'s.
- Follow-ups: the flight state, the limits and the rules (backlog #215); the tick
  step holding the flight state, and the battery (#216); behaviors (#218); the
  launch button (#205).
- Glossary: *Tick context* added and *Flight state* reworded, on my OK.
