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

- 2026-12-17, [ADR-0123](decisions/0123-move-to-mode-gets-a-speed-envelope-the-safety-layer-picks-each-moves-duration-inside-it.md): move-to mode (was fast mode) gets a speed envelope; the safety layer picks each move's duration and never refuses for speed; a new move replaces a running one (option A, Joe). The name *Move-to mode* and the flight box to the drone's left (+y): Claude's suggestions, kept by Joe. The default values: Claude's, accepted by Joe.
- 2026-12-17, [ADR-0122](decisions/0122-a-behavior-holds-its-state-as-one-frozen-object-per-state-and-its-tick-returns-a-status-the-tick-step-keeps.md): a behavior's state is one frozen dataclass per state with one `match` (option A, Joe), and `tick` returns a status the tick step keeps; the four smaller defaults accepted with A. Two states for flying to a point and landing, and *Behavior status* (Joe). Keeping the ADR-0062 landing flag: Claude's detail.
- 2026-12-16, [ADR-0120](decisions/0120-the-field-test-apps-stop-and-kill-and-the-emergency-stop-script-are-the-operator-controls.md): the field test app's STOP and KILL and the emergency stop script are the operator controls; no hover, hotkeys, PS5 controller or kill latch (Joe). Partly superseding ADR-0013 and ADR-0027, not fully: Claude's detail.
- 2026-12-17, [ADR-0121](decisions/0121-take-off-and-landing-events-reach-the-recording-through-a-drone-interface-method-read-after-the-send.md): take-off and landing events reach the recording through a drone interface method read after the send; phase starts and ends and how touchdown happened; format version 3; the Dec 15 recordings converted once. Not built yet (#206, #207).

## Project reviews

One line for each project review, even one that found nothing: date, what it
reviewed (a commit or range, or "uncommitted" and the files), its level, and
`fresh` if it ran.

- 2026-12-16, uncommitted: `safety/safety_layer.py` (docstring only: the "land now" and "hover" to-do removed, ADR-0120), `docs/glossary.md`, `README.md`. Run inline by its steps, level low (no code changed), no `/code-review` subagents; one finding.
- 2026-12-17, pull request #73 (`a1f3ce8..8b37e85`, docs only: ADR-0121, the glossary, the backlog, the ADR index, ADR-0087 and ADR-0034's status lines, ARCHITECTURE.md, next-up). Run inline by its steps, level low (no code changed), no `/code-review` subagents; four findings.
- 2026-12-17, pull request #74 (`af840da..37e009e`, docs only: ADR-0122, ADR-0123, the glossary, the backlog, the ADR index, ADR-0005, 0030, 0036 and 0062's status lines). Run inline by its steps, level high, no `/code-review` subagents; eight findings.

## Findings

One line each: date, `file:line`, the finding in a few words, its outcome
(fixed in `<hash>`, open, or the user's call).

- 2026-12-16, `README.md:165`: the hardware list still offered a PS5 controller for the operator controls, which ADR-0120 drops (Q-35). Fixed in the same commit.
- 2026-12-17, `docs/glossary.md:230` and `:232`: the *Event* row and the new *Take-off and landing event* row described the events as recorded today, but nothing is built (Q-39, Q-46). Fixed in the review's commit: both say not built yet, backlog #206.
- 2026-12-17, `docs/decisions/0121-take-off-and-landing-events-reach-the-recording-through-a-drone-interface-method-read-after-the-send.md:58`: ADR-0121 named "the Flight Viewer (chapter 4)", which nothing in the repo or glossary defines (Q-38). Fixed in the review's commit: "a planned page that shows recorded flights".
- 2026-12-17, `docs/decision-backlog.md:21`: backlog #206 left out the golden file a format change rewrites (Q-57, ADR-0089). Fixed in the review's commit.
- 2026-12-17, `docs/decision-backlog.md:21`: nothing says what happens to take-off and landing events no tick step drains: the bench program calls the update itself, and the landing at disconnect runs after the tick loop. Without a rule the list grows unread. Fixed: Joe chose to drop them there (2026-12-17); added to #206 and ADR-0121's failure modes.
- 2026-12-17, `docs/decisions/0123-move-to-mode-gets-a-speed-envelope-the-safety-layer-picks-each-moves-duration-inside-it.md:53`: said a stale velocity estimate fails the safety pre-check; the pre-check doesn't check it (`safety/safety_layer.py:306`). Fixed in `a0e7c00`: the `MoveTo` rule checks it, as the take-off rule does (ADR-0101).
- 2026-12-17, `docs/decisions/0123-move-to-mode-gets-a-speed-envelope-the-safety-layer-picks-each-moves-duration-inside-it.md:34`: the shortest duration for a target where the drone already is comes out 0, and the adapter's `move_to` raises on that (Q-60). Fixed in `a0e7c00`: never under the minimum move duration.
- 2026-12-17, `docs/decisions/0123-move-to-mode-gets-a-speed-envelope-the-safety-layer-picks-each-moves-duration-inside-it.md:42`: the safety layer would approve a move during the initial climb, which the adapter ignores (ADR-0056), so a behavior's deadline runs with the drone not moving. Fixed in `a0e7c00`: refused during the initial climb (Joe's call).
- 2026-12-17, `docs/decisions/0123-move-to-mode-gets-a-speed-envelope-the-safety-layer-picks-each-moves-duration-inside-it.md:3`: ADR-0123 and ADR-0005 sent move-to mode's approval criteria to #209 (the test conversion), and #10 still held them under the old name. Fixed in the review's commit: both point to #10, renamed, and #211 points to #10.
- 2026-12-17, `ARCHITECTURE.md:265`, `docs/next-up.md:36`: still said how the outcome travels is open, after ADR-0122 settled it; #112 and #30 didn't list the records their builds change (Q-35). Fixed in the review's commit.
- 2026-12-17, `docs/decisions/0123-move-to-mode-gets-a-speed-envelope-the-safety-layer-picks-each-moves-duration-inside-it.md:14`: the curve's factors were read on the firmware's master branch, with no facts register row (Q-01); the acceleration factor is 7.51. Fixed in `fa6f54c`: checked at 2026.08 (`54f31e2`), the same curve, with a register row.
- 2026-12-17, `docs/decisions/0041-failsafe-tests-inject-a-fault-into-the-pre-check.md:3`: ADR-0122 changes how the failsafe program reads its pass, and ADR-0041's status line didn't say so (Q-33). Fixed in the review's commit.
- 2026-12-17, `docs/decisions/0005-control-modes-steering-and-fast.md:3` and ADR-0122's Decision: a missing period and an unwrapped line. Fixed in the review's commit.

## Explain-backs

Explain-back questions, asked only in review packets, never in chat.
One bullet each: its number, topic and date, then the question with the code
it needs. What a full answer covers goes in `drafts/explain-back-notes.md`
under the same number. I can answer by number in any work session.

- E63, ADR-0121's take-off and landing events, 2026-12-17: the tick step will read the events like this:

  ```python
  self._safety_layer.send()        # sends this tick's approved commands to the drone
  events = self._drone.drain_events()
  ```

  And `TakeOffAndLanding.land()` does this during the initial climb:

  ```python
  elif isinstance(self._phase, _InitialClimb):
      self._start_final_descent(snapshot)   # the phase changes right here, inside the send
  ```

  If `drain_events()` ran before `send()`, which event would be recorded on the wrong tick, and which tick would it land on?

The next one is E64.
