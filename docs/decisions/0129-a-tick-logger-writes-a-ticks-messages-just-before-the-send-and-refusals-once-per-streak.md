# 0129: A tick logger writes a tick's messages just before the send, and refusals once per streak

- **Status:** Accepted, not built. Amends [ADR-0128](0128-a-behavior-is-a-pure-decide-function-the-tick-step-repeats-until-every-request-is-approved.md) (the tick step hands its log messages over instead of writing them), [ADR-0025](0025-safety-pre-check-and-command-slots.md) (who warns of a replaced request, with no debug line for each) and [ADR-0111](0111-once-per-streak-log-lines-use-a-streak-helper-in-log-helpers.md) (the command slot no longer keeps its own streak code). Amended by [ADR-0133](0133-a-decision-has-one-field-per-command-slot-so-no-request-replaces-another.md) (2026-12-22, not built): no replaced requests, it runs before the flight end is set, and its module is `loop/tick_logger.py`.
- **Date:** 2026-12-22
- **Origin:** Mixed. Mine: the problem, where a streak's state goes once the tick is pure, which I asked Gemini to help solve; and having the split between the two kinds of line written down as a rule. From Gemini: log sinks outside the tick, which get one frozen record of each tick and decide what gets logged; and the split itself. AI recommendations accepted: one new part beside the recorder instead of two log sinks, running it before the send instead of after, the set of conditions as its state, what makes two refusals the same, the name, and which lines stay where they are.

## Context

With ADR-0128 a behavior can be refused on every tick and carry on, so its
refusals would fill the console. Logging them once per streak needs a memory
of what was already logged, and the code a tick runs is moving to pure
functions, where such state doesn't belong. Today the safety layer keeps two
flags of that kind, for two requests in one command slot. The recorder already
gets a record of every tick (ADR-0088).

## Options considered

- **A. A tick logger beside the recorder, run just before the send (chosen).**
  One small part, and no streak state in the tick. The log reads in the order
  things happened. The tick step hands over twice a tick: to the tick logger
  before the send, and to the recorder after it.
- **B. Every line a tick logs goes through it,** the adapters' ignored commands
  included, as events. One place logs, but only after the send: if a send hangs
  or the program is killed, "Sending Land()" is late or missing. It changes
  both adapters, in code ADR-0125's step 3 rewrites.
- **C. The tick step logs, with one `Streak` per rule,** as ADR-0128 had it. The
  least code, but the tick step keeps the state and has to end each streak.
- **D. A filter on the console's log handler.** It covers every line, cflib's
  too, but it sees text, not ticks, so it has to guess by time when a streak
  ended.
- **E. A, but run after the send,** from the record the recorder gets. One
  hand-over a tick, and what I chose first. But "Sending Land()" then comes
  before the behavior's reason for landing, and the reason is lost if that send
  never returns.

## Decision

**A.**

- **Pure logic and per-tick conditions go through the tick logger:** the last
  attempt's log messages, and each refusal and replaced request once per
  streak. A behavior's own messages aren't limited: one that repeats on every
  tick is a bug worth seeing.
- **A command is logged directly, right before the call that sends it,** so the
  line survives a hang. "Sending Land()" is in the log file before `land()`
  starts, and when a tick sends several commands, the last such line names the
  call that hung. The two lines that say why a landing starts, a failed safety
  pre-check and the flight end, stay direct too: each comes once, before its
  `Land()`.
- **The tick step calls the tick logger on every tick, just before the send,**
  with the tick's attempts and replaced requests: also after a failed safety
  pre-check, at the attempt limit, or when the behavior raised. Nothing in a
  tick reads from it. The recorder still gets its record after the send.
- **Its state is the set of conditions that held last tick.** A pure function
  takes that set and this tick's refusals and replaced requests, and returns
  this tick's set and what's new in it. A condition that's gone drops out by
  itself, so nothing has to end a streak. Refused in three attempts of one
  tick, it counts once.
- **Two refusals are the same condition** when the same rule refused the same
  type of request, so five points outside the flight box log one line. The
  reason isn't compared, since it holds live numbers such as the battery
  voltage. For a replaced request, the condition is its command slot.
- **Levels:** a refusal is logged at info, so the console shows it; today it's
  debug. A replaced request stays a warning. The debug line for every one goes,
  since the recording keeps each.
- **The drone package is the exception for now:** its per-tick conditions keep
  their `Streak`s (ADR-0111) until ADR-0125's step 3 decides what's left of
  them.
- **The recording leaves out the behavior's state.** `decide` is pure, so a
  replay can work it out again from the tick's inputs.

## Failure modes

- **Inputs:** a tick with no attempts, as after a failed safety pre-check, ends
  every streak.
- **Backups:** the recording keeps what the log leaves out. If an error stops
  the recording (ADR-0088), only the first refusal of each streak is kept. A
  send that never returns (backlog #26) costs the recording that tick, but not
  the log file, whose lines were written before the call. Checked on the mock
  adapter with a `land()` that never returns (2026-12-22), on today's code,
  where a behavior logs before the send: the log had its message and "Sending
  Land()", and the recording ended one tick earlier.
- **Never:** an error in the tick logger stops the send, ends a flight or
  replaces the tick's own error: it catches and logs its own. It writes through
  `logging`, never to the console itself, which stalled ticks for up to 0.44 s
  (ADR-0035).
- **Always eventually:** the first refusal of every streak reaches the log file,
  before that tick's send. Only a behavior that hangs inside `decide` keeps it
  out (ADR-0128).

## Consequences

- Easier: the streak rule is tested as values in and out, and the log shows a
  tick's refusals and messages before what was sent.
- Harder: the tick step hands over twice a tick. The lines are written before
  the commands go out, as a behavior's are today, at about 0.05 ms each (worst
  about 0.3 ms, ADR-0035).
- Accepted: a condition that flickers around its limit logs each time it comes
  back, as a `Streak` does. A search of the run logs up to 2026-12-15 found no
  once-per-streak line at all, so there's nothing to tune it on yet.
- Fitness functions check that only the tick step and the programs import the
  tick logger, as for the recorder, and that no behavior module has a logger of
  its own.
- Changes `ARCHITECTURE.md`'s picture of a tick, its table of what crosses each
  boundary and its logging rule, in the build's own change.
- Follow-ups: built with ADR-0128 (backlog #218), which gives a refusal its
  rule. To settle then: which module holds the tick logger, the log level of
  each of a behavior's messages, and the operator's inputs in the recording,
  which a replay needs. The drone package's `Streak`s: backlog #216.
- Glossary: *Tick logger* added, on my OK.
