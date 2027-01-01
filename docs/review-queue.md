# Review queue

Decisions, review findings and explain-backs waiting for my next code
review. `/decide` and `/project-review` add to it as they go;
`/review-packet` posts each decision and finding as a comment on the review's
pull request, puts the explain-backs in the review packet, then empties all
four lists.
One writer at a time (`CLAUDE.md`, "One writer").

**Already read, so not for the next review:** the decisions of 2027-01-01 below, except #217's and #58's, the first two project
reviews and the first three findings. They belong to pull request #102, `3c1e397` to `a09c7db`, which
I've read. The next review starts after `a09c7db`.

## Decisions

One line each: date, backlog number, `file:line` where it shows in the code
(when it has one), and the choice and why in a few words. A choice made while building says
how it was made: decided while building (my call), kept as built (a choice I
left unticked or skipped), or Claude's detail.

- 2027-01-01, #216, `safety/approved_commands.py:140`: the plain commands are the default case, so a
  new sound request needs no change here. Pyright still reports a flight request without a case,
  unless it holds a plain command (my call).
- 2027-01-01, #216, `safety/rules.py:74`: the comment above the safety rules is rewritten in plain
  words, with an "in short" (my call).
- 2027-01-01, #216, `safety/rules.py:75`: every rule that needs a value gives the requiring rule's answer
  when it's missing, where eight functions said nothing before. Which rules to exempt is then no
  question. What's reported is the same: 460,000 random cases agree (my call).
- 2027-01-01, #216, `flight_state.py:191`: `count_movement_before_send` is merged into
  `add_movement`, which now takes a take-off too and starts a new flight for it. A name that says
  when to call it was strange, and the comment at the call says that instead. Its docstring and
  `start_phase`'s (line 164) are reworded (my call).
- 2027-01-01, #216, `safety/approved_commands.py:54`: a command "belongs to" its flight phase, where the
  docstrings, the glossary and `ARCHITECTURE.md` said it was "sent for" it, which was hard to read
  (my call).
- 2027-01-01, #216, `safety/rules.py:893`: `_judge_beside_a_take_off` is
  `_refuse_estimate_reset_with_take_off`, since the old name read as judging whatever isn't a take-off
  (my call). No project review ran: it's a rename and a docstring.
- 2027-01-01, `tests/`: no test uses a private name any more, with no change to `src/`, and
  `docs/coding-style.md` says so for tests too (my call).
- 2027-01-01, #216, `behaviors/behavior.py:97`: `decide`'s docstring no longer lists which values the
  safety pre-check leaves usable, and points to `get_pre_check_failures`: a list is hard to keep true (my
  call). No project review ran: it's a docstring.
- 2027-01-01, #216, `behaviors/behavior.py:97`: `decide`'s docstring names `is_value_usable` as the check
  for any other value, since pyright catches a missing value but not a stale or non-finite one (my call).
- 2027-01-01, `tools/tour_link_loss.py:94`: it finds `connect()`'s line through the fake cflib's public
  `lose_the_link()`, not a private method. The tour page it writes is the same.
- 2027-01-01, #216, `recording/encoding.py:623`: the plain commands are the default case in
  `_encode_command` too (my call).
- 2027-01-01, #216, `drone_commands.py:123`: `PlainCommand` is defined once, beside the commands. The
  approved plain command and the recording's encoding both use it (Claude's detail).
- 2027-01-01, #217, not built: velocity setpoints climb at 0.4 m/s and land at 0.3 m/s (my call).
- 2027-01-01, #217, not built: the climb's last 20 cm is one `go_to` without a duration, so the drone doesn't stop
  below the top. It replaces my first pick, 12 cm and 0.5 s (my call).
- 2027-01-01, #217, not built: without flow or a down range distance, a landing goes into the final descent at once, at
  any height (my call).
- 2027-01-01, #217, not built: a landing in the middle of a move brakes on the way down, for 0.5 s even without flow.
  The landing hover goes (my call).
- 2027-01-01, #217, not built: the steady climb and the landing approach may take 1 s longer than planned (Claude's pick,
  which I accepted).
- 2027-01-01, #58, not built: settled by #217 (follows from it).

## Project reviews

One line for each project review, even one that found nothing: date, what it
reviewed (a commit or range, or "uncommitted" and the files), its level, and
`fresh` if it ran.

- 2027-01-01, `bef6b40..1d8de1e`, high: the simpler safety rules and plain commands. No bug found,
  and two small findings.
- 2027-01-01, `add_movement`'s merge, uncommitted on top of `85e6593`, high. No bug found, and three small
  findings. Two were hard or inexact words, fixed before the commit.
- 2027-01-01, `3c1e397..a09c7db` (pull request #102), high, `fresh`. No bug found, and 12 small findings:
  eight fixed, all wording, and four left. Not covered: most of `start_up.py`, and the recorder's tests about git.

## Findings

One line each: date, `file:line`, the finding in a few words, its outcome
(fixed in `<hash>`, open, or the user's call).

- 2027-01-01, `tests/safety/test_unusable_values.py:5`: the file turns off pyright's check for private
  names, and the coding style allows that only in modules that import cflib. No exception for tests
  (my call, 2027-01-01). Fixed: the file is deleted, and the other tests use only public names.
- 2027-01-01, `REVIEW.md`, "My reviews": it says a finished review's pull request is merged, but since
  pull request #24 almost all are closed unmerged. Fixed: it says they're closed without merging (my
  call, 2027-01-01).
- 2027-01-01, `flight_state.py:191`: `add_movement` also starts a new flight for a take-off, which its
  name doesn't say, though the coding style asks for that. Left: I chose the merge, and the
  docstring says it.
- 2027-01-01, `docs/coding-style.md:146`: the rule that tests use only public names isn't true of two
  architecture tests, which list private functions by name. Fixed in `cd282e4`: the rule names the exception.
- 2027-01-01, pull request #102's description: it lists `tests/safety/test_unusable_values.py` as deleted, but
  the file came and went within the range. Fixed in the description.
- 2027-01-01, `tests/fake_cflib.py:101`, `tests/drone/crazyflie/test_adapter_connect.py:1383`,
  `tests/recording/test_recorder.py:260`: three comments were no longer true. Fixed in `09328c6`.
- 2027-01-01, `tests/drone/crazyflie/test_adapter_connect.py:327`, `1420` and `1463`,
  `tests/drone/test_telemetry_buffer.py:49`: four comments were hard to follow. Fixed in `09328c6`.
- 2027-01-01, `safety/rules.py:686` and `77`: a docstring asked for a known position for every move, and two rules
  didn't say they still check a stale value. Fixed in `a7c3049`.
- 2027-01-01, `flight_state.py:102`, `safety/rules.py:870`, `safety/approved_commands.py:113`: they still said a
  command starts its phase. Fixed in `a7c3049`: it belongs to it.
- 2027-01-01, `REVIEW.md:134`: the log mentioned the `reviewed` branch, which nothing explains any more. Fixed in
  `cd282e4`.
- 2027-01-01, `loop/tick_step.py:118`: a sentence in `_send`'s docstring had no verb. Fixed in `a7c3049`.
- 2027-01-01, `safety/rules.py:75`: no test checks that eight rules answer for a missing value. Left: the rule that
  requires the value reports it anyway.
- 2027-01-01, `tests/fake_cflib.py:383`: the fake leaves cflib's drivers marked as initialized for the rest of a
  test run. Left: the one test that depends on it loads its own copy.
- 2027-01-01, `tests/drone/crazyflie/test_adapter_telemetry.py:156`: the log block size test skips the battery and
  multiranger blocks. Left: they're too small to reach the limit.

## Explain-backs

Explain-back questions, asked only in review packets, never in chat.
One bullet each: its number, topic and date, then the question with the code
it needs. What a full answer covers goes in `drafts/explain-back-notes.md`
under the same number. I can answer by number in any work session.

The next one is E102.

- **E101** (#217, 2027-01-01). 20 cm below the top of a climb, the drone still goes up at 0.4 m/s, and this takes over:

  ```python
  HighLevelMove(Vector3(x, y, height), duration=0.0)  # a go_to whose target counts at once
  ```

  The firmware asks for a speed of 2.0 times the distance to the target. Why would the drone brake right away if the
  duration were 0.5 s?
