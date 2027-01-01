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

- 2027-01-01, #216, `safety/approved_commands.py:140`: the plain commands are the default case, so a
  new sound request needs no change here. Pyright still reports a flight request without a case,
  unless it holds a plain command (my call).
- 2027-01-01, #216, `safety/rules.py:74`: the comment above the safety rules is rewritten in plain
  words, with an "in short" (my call).
- 2027-01-01, #216, `safety/rules.py:75`: every rule that needs a value gives the requiring rule's answer
  when it's missing, where eight functions said nothing before. Which rules to exempt is then no
  question. What's reported is the same: 460,000 random cases agree (my call).
- 2027-01-01, #216, `recording/encoding.py:623`: the plain commands are the default case in
  `_encode_command` too (my call).
- 2027-01-01, #216, `drone_commands.py:123`: `PlainCommand` is defined once, beside the commands. The
  approved plain command and the recording's encoding both use it (Claude's detail).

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

The next one is E101.
