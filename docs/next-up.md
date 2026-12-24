# Next up

The project's state on one page, read first by a fresh work session.
`/wrap-up` rewrites it at the end of each work session.

**Keep it current.** When an item here finishes (a decision made, a pull
request merged, a step built), update this page in the same step: remove or
move the item, renumber the list, and update "Last commit" and
"Uncommitted".

- **Date:** 2026-12-24 (Pacific)
- **Last commit:** the records of pull request #85 and pull request #86, on
  `main`. The last code commit is pull request #85's merge, `21ce201`.
- **Uncommitted:** #215's build, under way, and the edits closing the ADR index and
  the mistakes log.
- **Milestone:** *Fetch*, milestone 3 (Joe, 2026-12-16).

## Done last

- **#30's open questions decided** (Joe, 2026-12-24), not built: the rules' names,
  a refusal that gives every broken rule, and the version 3 recordings converted
  once, probably with #218. The plan is `docs/decision-backlog/030.md`.
- **Pull request #85 merged** into `main` (`21ce201`, 2026-12-24, approved by
  Joe): the hover test and failsafe test keep one frozen object per state
  (ADR-0122, #209). Not flown yet. Joe's answers to its questions: the hover
  test's landing gets no time limit, the proposed test isn't added, and the
  *Failsafe test* glossary row is fixed.
- **Pull request #86 reviewed by Joe** and closed (2026-12-24). His comments led
  to `5d98828` to `3452c83`: `pre_check_has_failed` is now
  `has_pre_check_failed`, the log file check's docstring is shorter, and the
  cut-short hover (M-454) has a TODO in `read_hover_balance`.
- **Pull request #84 reviewed by Joe** and closed (2026-12-23). His eight comments
  and the project review of the changes led to `8ad543a` to `cd3a323`:
  `is_usable` is now `is_value_usable`, and every rule's docstring says what it
  returns. No rule changed.
- **"Reason, rule, or message"** (2026-12-23, `a6750c8`), from the same review:
  a new coding-style rule, and `Verdict.reason` is now
  `Verdict.message`. The recording keeps the key `reason` until #30's format
  version renames it (ADR-0131 amended; TODOs in `encoding.py` and
  `test_encoding.py`).
- **ADR-0124 and ADR-0130 built and reviewed** (2026-12-22, #212), not flown:
  the safety rules are lists of small functions in `safety/rules.py`, which only
  decides, and the safety layer acts on their answers. No verdict changed.
- **ADR-0132 and ADR-0133** decided (2026-12-22), not built. Behaviors and the
  safety rules decide from one tick context: the snapshot, the flight state
  beside it, and the limits. A decision has one field per command slot, so
  replaced requests go. They settle what #218 left open, and change what #215 and
  #216 build.
- **ADR-0131** decided (2026-12-22), not built: a recording names each broken
  safety rule beside its reason, and the failsafe program passes only on the low
  battery. Built with #30.
- **ADR-0129** decided (2026-12-22), not built: a tick logger writes a tick's
  messages just before the send, and refusals once per streak. Built with #218.
- **The version 2 recordings are converted to version 3** (2026-12-21,
  ADR-0121): all 39, from 2026-12-11 to 2026-12-15, mock runs included. Only
  the first recording, of 2026-11-26, stays at version 1.
- **Pull request #83** merged into `main` (2026-12-21, approved by Joe):
  ADR-0125 and ADR-0128, decisions only, neither built.
- **Pull request #82** reviewed by Joe and closed (2026-12-21). ADR-0124's
  decision and the reworded Q-62 are on `main` (`68482ac`).
- **Pull request #81** merged into `main` (`426ff0e`, 2026-12-21, approved by
  Joe): one assignment per line in 16 places.
- **ADR-0126** (2026-12-20, on `main`): the firmware's velocity cap,
  0.5 m/s on each axis, is written at connect and limits a move's speed.
  ADR-0123's curve math, its tests and the acceleration limit are removed.
  Not flown yet.
- **The pause at the hand-over: Joe chose to wait** (2026-12-21) until #215
  and #216 are built. He wants the landing changed too: quickly through the
  bad-flow zone, with no setpoint mode change on the way in. That reopens
  ADR-0073. The options are in `docs/decision-backlog/217.md`.
- **ADR-0125 decided** (2026-12-19), not built.

## In progress

Nothing.

## Next three

1. The next field-test session (`/field-session`), the first on the new safety
   rules, so Failsafe low and Failsafe high come first (#212). Then the velocity
   cap's first flight: look at the speed on a take-off to 1 m and its landing.
   The pause at about 0.28 m will still be there (#217 waits). Opus, high for
   `/debrief`.
2. #215: build ADR-0125's steps 1 and 2 as ADR-0132 changed them: the flight
   state goes beside the snapshot, in a tick context that every safety rule
   takes. Then `/project-review`. Failsafe low and high are flown after it, in
   item 1's session if #215 comes first (ADR-0125). Opus, Extra.
3. #30: the `MoveTo` rule and the safety rules' names, with #210's wording and
   rename riding along. Read `docs/decision-backlog/030.md` first: it's the plan,
   with one small question to settle. Then `/project-review`, and
   Failsafe low and high flown. Opus, Extra.

**Ready now that pull request #85 is merged:** finding 1 of PR 84's simplicity review
(`drafts/2026-12-23-pr84-simplicity-review.md`, not in the repository).
`hover_test.py` owns the "hovered" and "touchdown confirmed" texts as
constants that `log_file_check.py` imports, and the landing is a `Landing`
enum, not a sentence. Joe decided (2026-12-23) that `read_hover_balance`
returns None when the log never shows the hover ending, with a test: a hover
log cut short by a stop request says "wait: can't check the hover" (M-454, whose
guard becomes that test). A TODO in
`_require_touchdown_confirmed` marks where the enum goes. Finding 8 is done
(`a6750c8`). Small: Sonnet, medium.

## Then, in order

4. #216: build ADR-0125's step 3 with ADR-0132's part (the tick step holds the
    flight state, and "battery low since" replaces the previous reading),
    then `/project-review`, and Hover, Failsafe low and Failsafe high
    flown. Before Fetch's first flight (Joe, 2026-12-20). Opus, Extra.
5. #218: build ADR-0128, ADR-0129 and ADR-0133, behaviors as pure decide
    functions and the tick logger, with #216, in its own pull request.
    Its open questions are settled. Read
    `docs/decision-backlog/218.md` first. Then `/project-review`. Before
    Fetch's first flight. Opus, Extra.
6. `/decide #217`, then build it: the climb's pause at the hand-over, and the
    landing. Read `docs/decision-backlog/217.md` first. Then
    `/project-review`. Opus, Extra.
7. `/decide #213`: Fetch's states in one `match` or a table of transitions,
    before its first state is written. Opus, high.
8. `/decide #205`: the launch button, before Fetch's first flight. Opus,
    high.

Later, when their time comes: #204 (replay tests, if Fetch needs them) and
#211 (steering mode, before it's built).

## Fetch

- **Goal:** an interactive behavior, with no spatial analysis or point clouds
  yet. The drone picks a location from a square grid of possible landing
  points, the player picks it up, it plays fanfare, the player puts it back
  down at the launch point, and the operator presses the launch button. It
  repeats until the battery runs out.
- **First:** ADR-0121's build (done 2026-12-18), then C8 (Joe, 2026-12-16; built 2026-12-17). Replay tests (#204)
  wait until Fetch turns out to need them.

## Last reviewed

`0657caf`, pull request #54 and pull request #55, approved and closed
2026-12-14. The next code review covers everything after it. Since then, pull
request #74, pull request #82, pull request #83, pull request #84, pull
request #85 and pull request #86 were reviewed one at a time (`REVIEW.md`'s log).

Review queue: see `docs/review-queue.md`.
