# Review queue

Decisions, review findings and explain-backs waiting for my next code
review. `/decide` and `/project-review` add to it as they go;
`/review-packet` posts each decision and finding as a comment on the review's
pull request, puts the explain-backs in the review packet, then empties all
four lists.
One writer at a time (`CLAUDE.md`, "One writer").

Everything below up to 2027-01-01 belongs to the pull request from `review/2027-01-01`, which covers
all commits after `3c1e397`. It has no review packet (my call).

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

## Project reviews

One line for each project review, even one that found nothing: date, what it
reviewed (a commit or range, or "uncommitted" and the files), its level, and
`fresh` if it ran.

- 2027-01-01, `bef6b40..1d8de1e`, high: the simpler safety rules and plain commands. No bug found,
  and two small findings.
- 2027-01-01, `add_movement`'s merge, uncommitted on top of `85e6593`, high. No bug found, and three small
  findings. Two were hard or inexact words, fixed before the commit.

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
  name doesn't say, though the coding style asks for that. Open. I chose the merge, and the
  docstring says it.

## Explain-backs

Explain-back questions, asked only in review packets, never in chat.
One bullet each: its number, topic and date, then the question with the code
it needs. What a full answer covers goes in `drafts/explain-back-notes.md`
under the same number. I can answer by number in any work session.

The next one is E101.
