# Review queue

Decisions, review findings and explain-backs waiting for my next code
review. `/decide` and `/project-review` add to it as they go;
`/review-packet` posts each decision and finding as a comment on the review's
pull request, puts the explain-backs in the review packet, then empties all
four lists.
One writer at a time (`CLAUDE.md`, "One writer").

## Decisions

One line each: date, backlog number, `file:line` where it shows in the code
(when it has one), and the choice and why in a few words. A choice made while building says
how it was made: decided while building (my call), kept as built (a choice I
left unticked or skipped), or Claude's detail.

- 2026-12-28, #218, `loop/decision_loop.py`: the decision loop is one
  pure function in a module of its own, which can't import the drone, `logging` or the
  recorder.
- 2026-12-28, #218, `safety/safety_layer.py`: `send(judged_requests)`
  replaces `request()` and the command slots, for less state before #216 removes the class.
  It trusts the loop, and a fitness function checks that only the loop calls this code.
- 2026-12-28, #218, `safety/rules.py`: `judge` doesn't get the flight end
  reason until #216, since a behavior never runs after a flight end.
- 2026-12-28, #218, `recording/recorder.py`: one `record_tick` call a tick,
  with every attempt's judged requests.
- 2026-12-28, #218, `tests/`: 45 tests go. Their code goes, another test catches the same
  bugs, or a new test takes over.
- 2026-12-28, #218, `safety/requests.py`, `Attempt`: beside `JudgedRequest`, not in
  `loop/decision_loop.py`, since the recorder can't import `loop/`.
- 2026-12-28, #218, `recording/encoding.py`: a tick's line has `attempts`,
  a list per attempt, so it also shows whether the behavior ran.
- 2026-12-28, #218, the names `decide_until_approved`, `DecisionLoopResult`, `LogMessage`,
  `LogLevel`, `RecordedJudgedRequest` and `RecordedAttempt`: decided while building (my call).
- 2026-12-28, #218, `ARCHITECTURE.md`: `loop/tick_logger.py` may no longer import the decision
  loop, since it doesn't need to (my call).
- 2026-12-28, #218, `tests/`: seven tests that stay have new names, since the old ones no
  longer say what they check (my call).
- 2026-12-28, #218, `safety/safety_layer.py`, `send`: it works out every command before it
  sends the first, so a refused request that got this far stops them all (Claude's detail).
- 2026-12-28, #218, `programs/tuning_values.py`: `--set` says "must be a whole number" for
  one, since `attempt_limit` is the first that a run can set (Claude's detail).
- 2026-12-28, #216, `drone/connection_helpers.py` (not built yet): what both adapters
  answer the same way when connecting and closing goes in one module of pure helpers,
  `choose_closing` too.
- 2026-12-28, #216, `drone/fake_drone.py` (not built yet): the adapters check no
  command's numbers, and the fake drone flies a move of 0 s as the firmware does, at its
  target at once.
- 2026-12-29, #216, `drone/mock_adapter.py:325` and `drone/crazyflie/conversions.py:76` (not
  built yet): the adapters' two pitch checks go too, since `Tone` refuses a bad pitch when
  it's made.

## Project reviews

One line for each project review, even one that found nothing: date, what it
reviewed (a commit or range, or "uncommitted" and the files), its level, and
`fresh` if it ran.

- 2026-12-28, uncommitted (all of #218, 55 files), high, `fresh`: 8 findings, no bug.

## Findings

One line each: date, `file:line`, the finding in a few words, its outcome
(fixed in `<hash>`, open, or the user's call).

- 2026-12-28, #218, `docs/decisions/README.md:150`: the commit as planned fails a test, since 11 places still cite
  backlog row 218: lines 150, 151, 154 and 155 there, backlog row 216, `limits.py:71` and `docs/next-up.md`. Two links
  to `218.md` go dead too: `docs/decision-backlog/216.md:12` and ADR-0128, line 92. Fixed (`b514e7e`).
- 2026-12-28, #218, `src/crazyflie_behavior/behaviors/behavior.py:92`: `decide`'s docstring says an out-of-range down range
  has no distance, but not that an invalid one has none either, and the safety pre-check passes both. The velocity
  uncertainty may be missing too. Old text. Fixed (`b514e7e`).
- 2026-12-28, #218, `tests/loop/test_decision_loop.py:47`: no test has two refusals in one attempt, so a bug that drops the
  second one goes unseen. Fixed (`b514e7e`): an attempt in that test now has two.
- 2026-12-28, #218, `src/crazyflie_behavior/safety/safety_layer.py:147`: the warning about a move's duration can be about a
  move that the flight end's landing replaced. The old code did the same. Waits for #216, which
  moves the warning (my call).
- 2026-12-28, #218, `src/crazyflie_behavior/safety/limits.py:71`: a TODO says behaviors don't get the tick context yet. Eight
  more places are out of date: `snapshot.py:191`, `tick_context.py:13`, `rules.py:5`, `safety_layer.py:14`,
  `interface.py:5`, `tuning_values.py:37` and `:105`, and `tick_step.py:101`. Fixed (`b514e7e`).
- 2026-12-28, #218, `src/crazyflie_behavior/loop/tick_step.py:22`: "time limits", but the attempt limit is a count. Six more are
  wrong or hard to follow: `tick_step.py:34`, `recorder.py:177`, `test_dataclass_rules.py:89` and `:97`,
  `test_import_rules.py:444` and `test_failsafe_test.py:39`. Fixed (`b514e7e`).
- 2026-12-28, #218, `docs/glossary.md:182`: *Command slot* gives a decision an LED field, which isn't built (#184).
  *Bench program* (line 141) says it logs every snapshot, but it records them and logs a summary. Fixed (`b514e7e`), with the
  text I approved on 2026-12-29.
- 2026-12-28, `src/crazyflie_behavior/programs/bench.py:71`: four older comments are false or hard to follow: that one,
  `bench.py:11`, and `test_import_rules.py:465` and `:569`. Fixed (`b514e7e`).

## Explain-backs

Explain-back questions, asked only in review packets, never in chat.
One bullet each: its number, topic and date, then the question with the code
it needs. What a full answer covers goes in `drafts/explain-back-notes.md`
under the same number. I can answer by number in any work session.

The next one is E86.

- **E85. The log line after a lost link (2026-12-28).** The link is lost just after a take-off was sent, and the
  drone never left the floor. The log then says "the drone is possibly still flying", which is wrong. Why is that
  better than a rule that could wrongly say "The drone wasn't flying"?

  ```python
  if flight_state.flight_started_at is not None:      # set when a take-off is sent, None after a motor stop
      return "Closing without landing: the link is lost and the drone is possibly still flying. ..."
  return "Closing without landing: the link is lost. The drone wasn't flying."
  ```
- **E84. An attempt that's thrown away (2026-12-28).** On its first attempt, a behavior asks for a move and a chirp.
  The move is refused and the chirp is approved. On its second attempt it asks only to hover, and that's approved.
  The chirp was approved too, so why isn't it sent?

  ```python
  for _ in range(attempt_limit):
      decision = behavior.decide(state, tick, refusals)      # always the state the tick started with
      attempt = _judge_every_request(decision, tick)
      attempts = (*attempts, attempt)                        # for the log and the recording
      if not attempt.refusals:
          return DecisionLoopResult(attempts, decision, attempt.judged_requests)      # the last one is sent
      refusals = (*refusals, *attempt.refusals)
  ```
