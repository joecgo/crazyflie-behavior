# Review queue

Decisions, review findings and explain-backs waiting for my next code
review. `/decide` and `/project-review` add to it as they go;
`/review-packet` posts each decision and finding as a comment on the review's
pull request, puts the explain-backs in the review packet, then empties all
four lists.
One writer at a time (`CLAUDE.md`, "One writer").

## Decisions

One line each: date, ADR link, `file:line` where it shows in the code (when
it has one), and the choice in a few words. A choice made while building says
how it was made: decided while building (my call), kept as built (a choice I
left unticked or skipped), or Claude's detail.

- 2026-12-14, [ADR-0102](decisions/0102-connect-raises-while-a-link-is-still-open.md), `src/crazyflie_behavior/drone/crazyflie/adapter.py:142`: the reason the link check comes first is corrected, in the ADR and the comment (my call, #187).
- 2026-12-14, [ADR-0118](decisions/0118-the-mock-adapter-runs-the-crazyflie-adapters-take-off-and-landing-code.md), `src/crazyflie_behavior/drone/mock_adapter.py:115`: the mock runs `TakeOffAndLanding` on a fake drone that flies each high-level move in a straight line (my call: A with the straight line, from the AI's options).
- 2026-12-14, [ADR-0118](decisions/0118-the-mock-adapter-runs-the-crazyflie-adapters-take-off-and-landing-code.md), `src/crazyflie_behavior/drone/mock_adapter.py:242`: the setpoint timeout's motor cut also disarms the fake drone (Claude's detail, my call to keep it, 2026-12-14).
- 2026-12-14, [ADR-0118](decisions/0118-the-mock-adapter-runs-the-crazyflie-adapters-take-off-and-landing-code.md), `src/crazyflie_behavior/drone/mock_adapter.py:201`: the landing at disconnect stays instant (Claude's detail, my call to keep it, 2026-12-14).
- 2026-12-14, [ADR-0118](decisions/0118-the-mock-adapter-runs-the-crazyflie-adapters-take-off-and-landing-code.md), `tests/architecture/test_adapter_rules.py:20`: the forwarding fitness function skips `connect()`, `disconnect()` and reads of the snapshot (Claude's detail, my call to keep it, 2026-12-14).
- 2026-12-14, [ADR-0118](decisions/0118-the-mock-adapter-runs-the-crazyflie-adapters-take-off-and-landing-code.md), `src/crazyflie_behavior/drone/mock_adapter.py:156`: a move on the floor starts an armed fake drone's motors, as on the drone (my call, from the review of pull request #59).
- 2026-12-14, [ADR-0118](decisions/0118-the-mock-adapter-runs-the-crazyflie-adapters-take-off-and-landing-code.md): the fake drone's status stops saying flying at once when its motors stop, a known difference listed as backlog #203 (my call, from the review of pull request #59).
- 2026-12-15, no ADR, `src/crazyflie_behavior/programs/log_file_check.py:1`: the program that reads a flight's log at the session is named the log file check and sits in `programs/`; kept as built, 2026-12-15; no glossary row for it (my call, 2026-12-15).
- 2026-12-15, no ADR, `src/crazyflie_behavior/programs/log_file_check.py:35`: the 44,500 and M1-M3 limits are module constants listed in `NOT_TUNING_VALUES`, not tuning values (kept as built, 2026-12-15).
- 2026-12-15, no ADR, `src/crazyflie_behavior/programs/log_file_check.py:114`: a hover's go on or wait comes from its thrust and balance only; its landing is shown but doesn't decide (kept as built, 2026-12-15).
- 2026-12-15, no ADR, `src/crazyflie_behavior/programs/log_file_check.py:63`: the thrust command undoes the battery compensation with the logged battery voltage, not the firmware's low-passed one (kept as built, 2026-12-15).
- 2026-12-15, no ADR: the field test app's Run all mocks keeps going after a failed mock and lists the failures at the end (kept as built, 2026-12-15).
- 2026-12-15, no ADR, `src/crazyflie_behavior/programs/log_file_check.py:37`: M1 and M3 more than 8% apart is a warning, and more than 10% waits: fix the motors before flying; it waited at 5% before Airworthy 1 (my call).
- 2026-12-15, [ADR-0119](decisions/0119-closing-only-the-radio-link-keeps-no-time-limit-and-an-unplug-means-ending-the-program-by-hand.md), `src/crazyflie_behavior/drone/crazyflie/link.py:155`: closing only the radio link keeps no time limit; after an unplug the program is ended by hand (my call, over the AI's 5 s limit).
- 2026-12-15, [ADR-0092](decisions/0092-cited-analysis-scripts-are-committed-to-analysis-and-the-snapshot-line-goes-after-the-first-recorded-session.md), `src/crazyflie_behavior/loop/tick_step.py:72`: the snapshot line is gone from the tick step and the bench program; two tests of it are removed, and three program tests look for a tick's debug line instead (Claude's detail).

## Project reviews

One line for each project review, even one that found nothing: date, what it
reviewed (a commit or range, or "uncommitted" and the files), its level, and
`fresh` if it ran.

## Findings

One line each: date, `file:line`, the finding in a few words, its outcome
(fixed in `<hash>`, open, or the user's call).

## Explain-backs

Explain-back questions, asked only in review packets, never in chat.
One bullet each: its number, topic and date, then the question with the code
it needs. What a full answer covers goes in `drafts/explain-back-notes.md`
under the same number. I can answer by number in any work session.

- **E62, closing only the radio link (ADR-0119), 2026-12-15.** The Crazyradio
  is pulled out while the drone hovers. The program's next commands report the
  lost link, and `disconnect()` runs:

  ```python
  if radio_link_only:
      self.close_radio_link_only()  # joins cflib's radio thread, with no time limit
  ```

  1. Why does this line never return after the unplug?
  2. What do you do, in order, to get the drone down, and why does the first
     step come first?

The next one is E63.
