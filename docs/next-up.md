# Next up

The project's state on one page, read first by a fresh work session.
`/wrap-up` rewrites it at the end of each work session.

**Keep it current.** When an item here finishes (a decision made, a pull
request merged, a step built), update this page in the same step: remove or
move the item, renumber "Next three", and update "Last commit" and
"Uncommitted".

- **Date:** 2026-12-03 (Pacific)
- **Last commit:** `f56c646` Use the theme green for the hold label in the
  tour's flight chart, pushed. Uncommitted: PR 31's fixes, parts 1 and 2 (the
  code, the tests, ADR-0099 and the records).

## Done last

- **The tour's restyle** (2026-11-29): the sunset theme and square corners,
  then Outfit and DM Sans, amending ADR-0096 (`1938a8c` to `f56c646`).
- **The project tour's overview** (ADR-0098): "Data In, Commands Out",
  `docs/tour/index.html`, pinned to `255dc42`, with `tools/tour_excerpts.py`
  writing every excerpt on both pages. Chapter 1 moved to `adapter.html`,
  pinned to `f223408`, which adds step comments to the hand-over. Copied to
  joecgo.com/crazyflie-project-tour (`joecgo/portfolio` `a3862c0`), the
  live files matching. Private preview:
  https://claude.ai/artifact/S3MiCcaNB8VgHVi1osBxaE
- ADR-0097 (the other session's) committed on its own. Backlog #176 added.
  Mistakes M-307 to M-310. Tour rows left the review queue: it holds code only.

## In progress

- **PR 31's review fixes: the work order is `drafts/pr31-fixes-handoff.md`.**
  Joe's comments are built on `main`, uncommitted: ADR-0099, the separate
  speed constants with a test each, the split connect steps, the placeholder
  headers gone, `log_helpers.py`, the records and the glossary's *Fact*.
  The project review ran (max, fresh): its 19 findings are fixed or decided
  (`docs/review-queue.md`), with ADR-0100 (helper modules) and ADR-0101
  (#171's check, not built yet). Joe kept every choice made while building.
  "Usable down range" now reads "a fresh down range distance" (Joe's choice:
  no new term), in the glossary's *Final descent* too. Left: the commits,
  the replies on PR 31 and its close with `REVIEW.md`'s log row, then #177's
  options with `/decide`. The time rule stays broken in
  `_update_initial_climb`, `_update_landing`, the take-off block's stop check
  and the mock adapter's update until #177 is built.
- `drafts/tour-fixes/` and `drafts/tour-overview-handoff.md` are done and
  can go.
- The lambda note's title in the tour still names only the drone's lambda: Joe
  left that rewrite out (M-304).
- Chapter 1's old private preview (https://claude.ai/artifact/XWPWS3fCf52696zXq6ZkJp)
  is behind; the live site is current, so republish it only if Joe asks.

## Next three

1. Finish PR 31's fixes: Joe's choices, the commits and PR 31's close
   (`drafts/pr31-fixes-handoff.md`). Sonnet, medium.
2. #177, the snapshot revision: its options with `/decide`, before any code.
   Opus, high.
3. Build ADR-0101 (#171), the take-off request's velocity age check. Opus, max.

## Explain-backs waiting

Answer by number, such as "E1: ...", in any work session. Claude grades
from `drafts/explain-back-notes.md`; don't open it first.

- **E13.** Stage 4's take-off and landing part keeps the commands object it
  was built with. What would go wrong if `connect()` built the part before
  its new commands, in which flight would it show, and why did the five
  transcript flights miss it?
- **E14.** A Ctrl+C while connecting can come out of `Thread.start()` as
  `RuntimeError: release unlocked lock` (ADR-0094). Why did the radio link
  still close, why does `run_with_time_limit` raise the KeyboardInterrupt
  after its `except` block rather than inside it, and why did the test that
  sends a real signal fail only about once in a hundred runs?
- **E15.** Stage 5 moved the log blocks into `log_blocks.py`, and
  `connect()` now builds a fresh log-block part instead of resetting four
  fields by hand. Why do the other parts read the telemetry buffer through
  `log_blocks.telemetry` on every call instead of keeping it, which two
  places replace the buffer, and why could the clearing of the log blocks at
  the link close be dropped?
- **E16.** Stage 6 moved the link into `link.py`. `CrazyflieLink.close()`
  takes `radio_link_only` as a required keyword argument, which the
  adapter's `_close_link()` works out as `is_airborne` or the
  unknown-state flag. Which flight would end with a dropped drone if
  `_close_link()` ignored `is_airborne`, why doesn't the link part work it
  out itself, and what catches the mistake?
- **E17.** ADR-0095 makes `connect()`'s cleanup raise the lost link's
  error, rather than a check in each cflib call. Why would a check in each
  call go wrong the way ADR-0086 said a check in every command would, why
  must the new code run after the link close and never before it, and why
  does a step that fails just before cflib reports the loss still end with
  its own error?
- **E18.** The connect cleanup test's fake cflib runs a hook before every
  cflib call, and the test's 71 cases are listed from a connect while
  pytest collects the test file. Why does that cover a cflib call added to
  `connect()` later with no new test, why must the listing catch its own
  error, and why do two of the cases end with the first snapshot raising
  rather than `connect()`?
- **E19.** The review of that cleanup changed
  `raise lost_link_error from step_error` to raising the lost link's error
  inside the `except` block, with no
  `from`. What does Python print between the two errors in each case, why
  does the first mislead an operator reading a failed rescue landing, and
  what in the tests fails if someone puts the `from` back?
- **E20.** D13 gives `__init__` and `connect()` one builder,
  `_build_parts()`. Why does building take-off and landing before the
  commands now fail every test at once, where with two copies the same
  mistake in `connect()`'s copy failed only one test, and why does
  `connect()` set the unknown-state flag itself rather than the builder?
- **E21.** The adapter split's last fitness functions check that only four named modules
  import cflib, and that take-off and landing reaches no cflib, even through
  another module. Why does the second rule follow imports when the first
  already fails on a cflib import in take-off and landing, which planted bug
  showed the difference, and why does the first rule also fail when a module
  stops importing cflib?
- **E22.** The project review planted a comment scanner that reads only a
  file's first line, and all 56 tests in the file still passed. Why did the
  one-line cases and the real-file guard both miss it, and what does that
  say about choosing a test's cases?
- **E23.** The review pinned `pyproject.toml`'s whole `[tool.pyright]`
  table, not just `typeCheckingMode`. Why does take-off and landing need
  that when it has no type-check comment, why pin the whole table rather
  than a list of risky settings, and what does the pin cost?
- **E24.** The project tour's numbers are read at the pinned commit, and
  `tests/docs/test_tour_numbers.py` fails while a page differs from what
  `tools/tour_numbers.py` writes. Why would reading today's code instead
  leave a link showing a different number than the page, why can no change
  to a constant in today's code fail the page test, and what does the test
  of each unit against its docstring catch that the page test can't?
- **E25.** Section 9 of the tour plants "trust a stale status" in may be
  flying, and only one test fails. Why does rule 2 count a stale
  on-the-floor status as flying, what would `land()` do without it, and is
  one test enough?
- **E26.** The tour's pop-ups now come from the glossary at the pinned
  commit, so the commit plan is two commits: the glossary alone, then the
  tour with its pin moved to that first commit. Why can't one commit hold
  both, with the pin naming itself, and why does the first commit still
  pass its tests when the second would fail without it?
- **E27.** The tour's dot check reads each lede, card and drop-down on its
  own, and checks only the terms the page dots somewhere. Why read each on
  its own rather than the page top to bottom, why does a table need a break
  between its cells (what did "Final descent height" beside "0.15 m" turn
  into), and what would checking every glossary term have cost?
- **E28.** The tour's link test reads the pinned commit with git. Why does
  continuous integration need the full git history for that, and after the
  pin moves, what kind of wrong link can the test still miss?

- **E29.** The work-dependency test reads the next-up brief but skips its
  "Done last" section. Why is a deleted row's number wrong in one part and
  fine in the other, and how could this test pass while checking nothing,
  and what stops that?
- **E30.** `tools/tour_excerpts.py` runs Python's tokenizer over a whole
  file, then marks only the excerpt's lines. What would go wrong tokenizing
  just the excerpt, such as the safety layer card's lines 438, 450 and
  458-459 of `safety_layer.py`, and why is `match` marked in
  `match self._step:` but not in `match = None`?
- **E31.** The overview's section 2 shows the telemetry buffer keeping one
  slot per value, which a new value overwrites, and the snapshot as a frozen
  dataclass that the tick step passes by reference to every step of a tick.
  Why a slot and not a queue, what could go wrong if a step could change the
  snapshot, and why does the battery voltage alone keep a second slot?
- **E32.** The overview's section 3 follows a command request into a command
  slot, which holds one request until `send()` at the end of the tick. Why
  does a later request replace the earlier one rather than both being sent,
  why must a behavior that tries options make its real request last, and
  where is the one queue a movement command passes through, and what can make
  the tick's thread wait there?
- **E33.** The own-speed tests each set one speed constant to half the
  smallest of the others, with `monkeypatch.setattr` on the module that reads
  it. Why did every old test pass when the landing approach read
  `VERTICAL_SPEED`, why half the smallest, why patch the module's name rather
  than the copy the test file imported, and why is the last-resort landing's
  time now worked out where it's sent?
- **E34.** `CrazyflieLink` keeps `_are_drivers_initialized` on the class,
  not on each link. What does cflib do on a second `init_drivers()` call, why
  would a flag on each link miss it, and why do the tests set the flag with
  `monkeypatch` rather than plain assignment?

## Last reviewed

`fdcd31c`, pull request #30, closed 2026-11-23. Pull request #31 reads
everything after it.

Review queue: 9 decisions (ADR-0101, ADR-0100, Joe's answers on the project
review, ADR-0099, the coding-style rules, Joe's answers on PR 31's fixes,
ADR-0097, the review workflow), 1 project review, 32 findings waiting (`docs/review-queue.md`: the project review's 19, PR 31's
findings, the comment at `log_blocks.py:287` and Joe's questions on the code
from the tour).
