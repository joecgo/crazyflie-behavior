# Claude's mistakes

The implementation and many of the options in this project are AI-assisted
(Claude Code). This log records Claude's mistakes so I can see what kind of
work it finds hard: where to focus my own learning, where to double-check
Claude, and where a new skill for Claude might help.

A mistake is something wrong by what was known or written down at the time.
A recommendation I decide against, or a rule I change later, isn't one.

Two sections, newest first in each:
- **Mistakes I had to point out.** Entries before 2026-11-16 also say
  whether a later Claude review would probably have caught it anyway.
- **Mistakes Claude caught itself**, at a later step (a code review, planting
  bugs to prove the tests, or while writing the code).

This file holds the current month's entries. Older months are in
[claude-mistakes/](claude-mistakes/), and the index below lists every entry.

Each entry has a mistake ID, a kind, a pattern and a guard. Takeaways that
apply to code reviews become questions in the [review
checklist](../REVIEW.md), and each question names the entries it came from.

**Kinds of work:** *design* (how parts fit together), *safety design*,
*recommendation* (an option Claude pushed on a false fact, a missed
constraint, or no real reason), *environment*
(assumptions about my machine, time zone or tools), *testing*, *process* (how
decisions are recorded), *communication* (how Claude explains things).

**Patterns:**

- *said-without-checking*: a fact, number or claim from memory.
- *records-ahead-of-code*: a doc, comment or ADR says more than the code.
- *safety-judgment*: a backup shares the failure, or a check fails the
  unsafe way.
- *weak-test*: a test that can't fail, a kind fake, no test at the limit.
- *how-I-work*: acting before a go-ahead, skipping a step, usage.
- *recommendation*: an option with no reason, or one already ruled out.
- *window-between-steps*: cleanup gaps, loop edges, a status's lag.
- *vocabulary*: a term that isn't in the glossary, or is used for something
  else.
- *message-misstates-outcome*: a log line or exit code says the wrong thing.
- *environment*: Windows, PyCharm, the time zone.
- *reading-field-data*: a number taken from the wrong part of a log.
- *leftover-state*: state from an earlier connection, a streak that never
  ends.

**Escalation ladder.** When a new entry's pattern already has entries, its
takeaway climbs a step instead of only adding a question:

1. First time: the entry and a review question.
2. Second time: a helper, a test or a template line that makes the mistake
   harder.
3. Third time: a fitness function, a lint or a design change that makes it
   impossible or caught by a machine. The question retires, and the
   entries' guard names the mechanism.

Only mechanisms that are cheap to set up and keep are built; for a pattern
where none is, the entry says so and the question stays. Most patterns
are past their third entry already; the mechanisms planned for them are in
the 2026-11-13 workflow and code recommendations.

**Upkeep.** `python tools/mistakes_log.py write` gives new entries their IDs
and rebuilds the tables below; a test fails when they're out of date. New
entries go at the top of their section without an ID.

## At a glance

<!-- generated: kinds -->
| Kind | I pointed it out | Claude caught it later |
|---|---|---|
| design | 10 | 34 |
| safety design | 5 | 27 |
| recommendation | 9 | 16 |
| environment | 4 | 25 |
| communication | 33 | 126 |
| testing | 5 | 57 |
| process | 14 | 83 |
| **Total** | **80** | **368** |
<!-- end generated -->

<!-- generated: patterns -->
| Pattern | Entries |
|---|---|
| said-without-checking | 104 |
| how-I-work | 73 |
| records-ahead-of-code | 54 |
| weak-test | 46 |
| vocabulary | 43 |
| environment | 25 |
| recommendation | 21 |
| message-misstates-outcome | 21 |
| safety-judgment | 21 |
| window-between-steps | 19 |
| reading-field-data | 15 |
| leftover-state | 6 |
<!-- end generated -->

Of the 33 I pointed out up to 2026-11-16, a later Claude review would
probably have caught none, maybe 7, and probably not 26 (that question
isn't asked for new entries). Up to then, 7 of the 13 recommendation
mistakes needed me, and 8 of the 46 communication mistakes. The first
hardware session (2026-11-04) added four hardware facts said in chat from
memory, against the review checklist's first rule. Claude's own reviews, planted bugs and
source checks find mistakes in code, tests and records, including Windows
details and a firmware claim that two ADRs rested on. A repeating
pattern: an interruption landing between two lines of cleanup code (five
times so far).

## Index

<!-- generated: index -->
| ID | Date | Title | Kind | Pattern | Guard |
|---|---|---|---|---|---|
| M-448 | 2026-12-18 | Said removing the duration math's halving fallback changes no move's duration | recommendation | said-without-checking | the move "too fast to stop, so it passes and comes back" in `tests/safety/test_move_envelope.py`, which fails without the fallback |
| M-447 | 2026-12-18 | A commit went out holding only a deleted golden file, and failed continuous integration | process | said-without-checking | CLAUDE.md rule 10: check `git show --stat` on the commit before pushing it |
| M-446 | 2026-12-17 | ADR-0121's tests were written before Joe approved the test list | process | how-I-work | ADR-0108: the test list, then Joe's yes, then the tests |
| M-445 | 2026-12-17 | ADR-0121's build came with 44 tests, most of them pass-throughs and internals | testing | how-I-work | ADR-0108's test list goes to Joe before any test is written, with the guide's reason beside each test |
| M-444 | 2026-12-17 | The testing guideline's project review called the unplug probe a bench test, not a field test | communication | said-without-checking | working rule 6: before naming something, check the glossary |
| M-443 | 2026-12-17 | The testing guideline credited ADR-0076 for the sim clock | communication | said-without-checking | working rule 2: before quoting an ADR, read it, not its title; Q-46 for the value |
| M-442 | 2026-12-17 | The testing guideline used "contract test" and "invariant" with no glossary rows | communication | vocabulary | Q-38 |
| M-441 | 2026-12-15 | The fake drone divided by a move's duration without checking it | design | weak-test | Q-60 and the coding style's "Patterns to avoid" line on a division by a value that can be 0 |
| M-440 | 2026-12-15 | The fake drone stayed inside the mock adapter's file, though the split tests pointed out | design | how-I-work | Q-61 |
| M-439 | 2026-12-15 | The fake drone had no glossary row | communication | vocabulary | Q-38, which now asks about new objects too, and the review map, which now walks "Rules and records" for the mock adapter and the fake drone |
| M-438 | 2026-12-14 | The proposed ADR-0118 said a relative move starts from the target of a move under way | communication | said-without-checking | working rule 1: a fact about the firmware is checked in the facts register first, or said to be unchecked |
| M-437 | 2026-12-02 | A tour mock-up paired `take_snapshot()` with `log.add_config()`, as if one called the other | communication | said-without-checking | working rule 1: a fact about the code is read in the source first, or said to be unchecked |
| M-436 | 2026-12-01 | A hero drawing's range-beam animation lost to an older rule with the same specificity | testing | said-without-checking | the project-tour skill's check step: look at a new animation at several moments, not one still |
| [M-435](claude-mistakes/2026-11.md) | 2026-11-30 | Said a tour diagram's selection color was fixed, checked only with a desktop mouse click | testing | said-without-checking | the project-tour skill's check step: try a change to an interactive part by tapping it in a phone emulation, not only by a desktop click |
| M-434 | 2026-12-14 | A choice dialog miscounted the plants and offered "notes" without saying where | communication | message-misstates-outcome | working rule 12: an option shows the exact text it would write, and where |
| M-433 | 2026-12-14 | The plant script reported three caught plants as not caught | testing | message-misstates-outcome | none yet |
| M-432 | 2026-12-14 | The next-up brief called backlog #190 "ADR-0113's two untested spots" | communication | said-without-checking | working rule 2: read a row before summing it up |
| M-431 | 2026-12-14 | A code move in the safety layer was recorded as docstrings and names | communication | message-misstates-outcome | none yet |
| M-430 | 2026-12-13 | The rename sweep left ADR bodies on old names, and a queue line said more than it meant | communication | records-ahead-of-code | Q-35: a rename's search covers the ADRs too |
| M-429 | 2026-12-13 | Local renames chose names without checking the value's type and the names around it | communication | vocabulary | Q-41 and Q-58 |
| M-428 | 2026-12-13 | Local names that said how a value was got, against the Names rule | communication | vocabulary | Q-58 (M-329) |
| M-427 | 2026-12-13 | A verb table grouped names by first word, so a verb used as a noun passed as a domain verb | process | how-I-work | when checking names against a rule, read each name, not a count by first word, and list every name the rule covers |
| M-426 | 2026-12-13 | The next-up brief said the tests pass, with a "#46" that fails one | process | how-I-work | the work-dependency test, which caught it: run the tests after the last edit to a record, before saying they pass |
| M-425 | 2026-12-13 | Applied 205 renames I hadn't seen, after my answer left the names open | process | how-I-work | none new: CLAUDE.md's roles already say to wait for my choice |
| M-424 | 2026-12-13 | Rule text introduced as "Following the UE guide" went beyond the guide | recommendation | recommendation | none new: what a source says and what Claude adds are labeled apart, and an addition needs a reason and my OK |
| M-423 | 2026-12-12 | The project review skipped the fresh-context read that tier 1 turns on | process | how-I-work | none new: the skill's argument list says it's on for tier 1; the queue's line for each review says whether it ran |
| M-422 | 2026-12-12 | The review queue named the wrong commit for the next-up brief's fix | process | records-ahead-of-code | none cheap: the queue is emptied into the pull request, whose comments name the right commit |
| M-421 | 2026-12-12 | ADR-0117's new wording needed the author's context | communication | vocabulary | REVIEW.md Q-38 and Q-40, which caught it |
| M-420 | 2026-12-12 | Backlog #180 missed the tour's excerpt of a method ADR-0117 removed | process | records-ahead-of-code | REVIEW.md Q-35, which caught it |
| M-419 | 2026-12-12 | The next-up brief said nothing was uncommitted while listing uncommitted work | process | records-ahead-of-code | none cheap: the brief's own "Keep it current" rule, and `/wrap-up` rewrites the page |
| M-418 | 2026-12-11 | A choice dialog asked me to approve two glossary rows it didn't show | communication | how-I-work | working rule 12, widened from code to any text a question asks about (my call, 2026-12-11) |
| M-417 | 2026-12-09 | The hover program recorded the default take-off height, not the one it flew | design | message-misstates-outcome | `test_the_hover_program_records_the_take_off_height_it_flew` |
| M-416 | 2026-12-09 | ADR-0115's tests could pass without checking what they claimed | testing | weak-test | REVIEW.md Q-32, which caught it; three new tests in `test_tuning_rules.py`, and the check compares JSON text |
| M-415 | 2026-12-09 | A format change refused old recordings with an error that read like damage | design | message-misstates-outcome | the older case of `test_a_recording_with_another_format_version_is_refused` |
| M-414 | 2026-12-09 | ADR-0115's phase 1 broke written rules on wording, terms and log messages | communication | vocabulary | REVIEW.md Q-38, Q-39, Q-44 and Q-46, which caught them; the start-up log test keeps the tuning values off the console |
| M-413 | 2026-12-09 | A choice dialog said the fitness function lists 33 facts; it lists 35 | communication | said-without-checking | working rule 1 |
| M-412 | 2026-12-09 | A choice dialog offered a `dict` of raw values across a module boundary | recommendation | recommendation | none built |
| M-411 | 2026-12-08 | The close's time limit let a Ctrl+C in `connect()`'s cleanup leave the link to be closed twice | design | window-between-steps | REVIEW.md Q-19 and Q-28, which caught it; the two tests in `test_adapter_connect.py` |
| M-410 | 2026-12-08 | ADR-0114 called the radio thread's join unchecked, with no backlog row | process | how-I-work | none cheap: `CLAUDE.md` already says a new open question goes to the backlog |
| M-409 | 2026-12-08 | ADR-0114's records had a wrong source range, two facts left out and a line the same change made stale | process | said-without-checking | REVIEW.md Q-01, Q-35 and Q-49, which caught them |
| M-408 | 2026-12-08 | The close's expected warning copied `CLOSE_TIME_LIMIT`'s 5 s | testing | weak-test | REVIEW.md Q-47, which caught it |
| M-407 | 2026-12-08 | Five terms in ADR-0114's build weren't in the glossary | communication | vocabulary | REVIEW.md Q-38, which caught them |
| M-406 | 2026-12-08 | Names and comments in ADR-0114's build said more or less than their code | communication | records-ahead-of-code | the fresh-context read (`/project-review` with `fresh`) and REVIEW.md Q-02, which caught them |
| M-405 | 2026-12-08 | The plant left in `adapter.py` was undone with `git checkout` | process | how-I-work | M-196's: undo a plant by reversing the edit or from a copy taken first, never with `git checkout` or `git restore` |
| M-404 | 2026-12-08 | ADR-0114's tests were written before Joe approved a test list | testing | how-I-work | `CLAUDE.md`'s "`docs/coding-style.md` before writing code", read before the first test too; an ADR's list of tests to build isn't the approved test list |
| M-403 | 2026-12-08 | A planted wait with no end hung the test run, and stopping it left the plant in `adapter.py` | testing | how-I-work | a plant script runs pytest with `subprocess.run(timeout=...)` and restores the files from the parent process, and after any stopped plant run, `git diff` looks for a plant left behind |
| M-402 | 2026-12-08 | The next-up brief's uncommitted line cited backlog #163 after ADR-0114 removed it | process | said-without-checking | `tests/docs/test_work_dependencies.py` (ADR-0091), which caught it |
| M-401 | 2026-12-08 | Two backlog rows for the same yes-or-no renames | process | how-I-work | working rule 5 (search the backlog for the topic), which applies to adding a row too |
| M-400 | 2026-12-08 | Backlog #123 stayed open after ADR-0110 answered it | process | how-I-work | none cheap: `/decide` and `CLAUDE.md` already say a decided question leaves the backlog, but this one was decided by a review fix |
| M-399 | 2026-12-08 | Both of ADR-0113's build commits carried another session's link in their trailer | process | said-without-checking | none needed: the commit trailers come from the session's attribution reminder, never from an earlier commit |
| M-398 | 2026-12-08 | A choice dialog asked how the limit helper tells a time limit apart, with no code, and named a test file that didn't exist | communication | how-I-work | working rule 12 (a choice dialog about code shows each option's code in its preview, and says when a name doesn't exist yet) |
| M-397 | 2026-12-08 | The rescue landing's time-limit test checked 0.05 s past the limit, in the commit that moved another test to 0.01 s for that reason | testing | weak-test | ADR-0113's `limit_cases` (0.01 s past a time limit by default) and its sweep of safety code's time limits |
| M-396 | 2026-12-08 | Planning the limit helper took about 27 steps, a third of them checks nobody asked for | process | how-I-work | answer what was asked in one or two batched calls; ask before an extra check, with its rough step count; options once, in the dialog |
| M-395 | 2026-12-07 | M-386's fix ended the streaks at a take-off sent while already flying | design | leftover-state | REVIEW.md Q-18; the new test |
| M-394 | 2026-12-07 | `FaultDrone`'s pass-through test checked the named call, not that it was the only one | testing | weak-test | the stricter assertion, proven by planting a second call |
| M-393 | 2026-12-07 | `Streak.end()`'s docstring and the glossary's *Streak* left out the events that end a streak | communication | said-without-checking | working rule 2; the project review's step 4 |
| M-392 | 2026-12-07 | A comment said a command "goes through" where only the bad-flow check passed | communication | said-without-checking | the project review's step 4 |
| M-391 | 2026-12-07 | ARCHITECTURE.md named today's importer list in prose | communication | said-without-checking | coding style: point to the owner of a fact instead of copying it |
| M-390 | 2026-12-07 | ADR-0112 widened the commands exemption without amending ADR-0008's and ADR-0030's status lines | process | how-I-work | the `/decide` skill's step for amended ADRs' status lines |
| M-389 | 2026-12-07 | Relied on pytest skipping an empty parameter set without a facts register row | process | said-without-checking | working rule 1 |
| M-388 | 2026-12-07 | The test list said no test reached `FaultDrone.take_snapshot`, then the build made one | testing | said-without-checking | ADR-0108's plant and duplicate check |
| M-387 | 2026-12-07 | A Python edit script wrote Windows line endings into four records again | environment | environment | working rule 11; `tests/test_line_endings.py` fails on CRLF in the working tree (2026-12-06) |
| M-386 | 2026-12-07 | A take-off didn't end the ignored-estimate-reset streak, so a later flight's refusal went unlogged | design | leftover-state | REVIEW.md Q-18, which now names this entry; the new test |
| M-385 | 2026-12-07 | Passed on a review finding that misread the coding style's query rule, marked confirmed | communication | said-without-checking | working rule 7; the project review's step 8 now reads a finding that cites a rule against the rule's plain words before marking it verified |
| M-384 | 2026-12-07 | The next-up brief said the review queue was empty after this session added ADR-0111's decisions | process | how-I-work | the brief's "Keep it current" rule |
| M-383 | 2026-12-07 | The next-up brief kept a stale last commit and "nothing uncommitted", and named pull request #38 as a bare number | process | how-I-work | the brief's "Keep it current" rule; `tests/docs/test_work_dependencies.py` for the bare number |
| M-382 | 2026-12-07 | Recommended a `streak.py` in the Crazyflie adapter against ADR-0100's helpers-module rule | recommendation | recommendation | working rule 5 (search the backlog and the ADR index before recommending) |
| M-381 | 2026-12-07 | Said the adapter hand-writes five once-per-streak flags, counting a counter the plan leaves alone | communication | said-without-checking | working rule 2 (read the code, not an old count of it) |
| M-380 | 2026-12-07 | A Python edit script wrote Windows line endings into eight files again | environment | environment | `tests/test_line_endings.py` fails on CRLF in the working tree (2026-12-06) |
| M-379 | 2026-12-07 | The missing-value table's test used a term not in the glossary and named locals by their kind | communication | vocabulary | REVIEW.md Q-38 and Q-58, which now name this entry |
| M-378 | 2026-12-07 | The missing-value table's completeness test let a new value skip the not-finite case | testing | weak-test | the completeness test itself (ADR-0110) |
| M-377 | 2026-12-07 | ADR-0110's failure lines didn't match its own table | design | records-ahead-of-code | REVIEW.md Q-24, which now names this entry |
| M-376 | 2026-12-07 | The touchdown detector read a NaN down range as low, and +∞ made the final descent's time limit infinite | safety design | safety-judgment | `fresh_down_distance()` drops a non-finite distance for all the take-off and landing code, and `test_anything_but_a_fresh_distance_is_no_reading` has NaN and infinite cases (ADR-0110) |
| M-375 | 2026-12-07 | The plant script's restore wrote Windows line endings into two source files and a test file | environment | environment | `tests/test_line_endings.py` fails on CRLF in the working tree (2026-12-06) |
| M-374 | 2026-12-07 | Two safety checks let a value that isn't finite through as safe | safety design | safety-judgment | the missing-value table, `tests/safety/test_missing_value_table.py` (ADR-0110) |
| M-373 | 2026-12-07 | A choice dialog said an option changed `CLAUDE.md`'s definition of done when it didn't | communication | said-without-checking | working rule 2 (read a doc before quoting it) |
| M-372 | 2026-12-07 | A commit went in with a docs test failing, its check piped through `tail` | process | how-I-work | none yet |
| M-371 | 2026-12-06 | Wrote an ADR for a change in the plan's order, against the 2026-12-04 rule | process | how-I-work | working rule 7 (read the records plainly before acting) |
| M-370 | 2026-12-06 | A choice dialog asked about new test names with no code to show them | communication | how-I-work | working rule 12, added after M-398 repeated it |
| M-369 | 2026-12-06 | Recommended keeping a test case that catches no planted bug, against ADR-0097 | recommendation | recommendation | none yet |
| M-368 | 2026-12-06 | A Python edit script wrote Windows line endings into a test file again | environment | environment | `tests/test_line_endings.py` fails on CRLF in the working tree (2026-12-06) |
| M-367 | 2026-12-06 | A second work session wrote the next-up brief directly | process | how-I-work | none yet |
| M-366 | 2026-12-06 | A review-queue line pointed at the wrong class's `sleep_until` | process | said-without-checking | none yet |
| M-365 | 2026-12-06 | Test code with a `\n` escape sent through a Bash heredoc again, against M-256's guard | environment | environment | M-256's guard, unchanged: code that holds a backslash escape is written with the editor tools, never sent through a heredoc |
| M-364 | 2026-12-06 | ADR-0106 put the fake beside "its only users" without searching the rest of `tests/` | recommendation | said-without-checking | none yet |
| M-363 | 2026-12-06 | Backlog #158's option B argued against with a cost it could fix, and the rewrite sized by file length | recommendation | recommendation | none yet |
| M-362 | 2026-12-06 | ADR-0105's new names and comments said more than their code | communication | vocabulary | the fresh-context read, and Q-38, Q-41 and Q-58 |
| M-361 | 2026-12-06 | "Wait for touchdown" and "(proposed)" left after the rename and the glossary row | communication | vocabulary | Q-35 caught it in the project review |
| M-360 | 2026-12-06 | ADR-0105 said the landing at disconnect passes once a tick without reading its sleep | communication | said-without-checking | `test_the_landing_at_disconnects_passes_start_a_tick_apart_however_long_each_takes` fails on the old sleep (2026-12-06) |
| M-359 | 2026-12-06 | `drone/first_snapshot.py` added without reading ARCHITECTURE.md's dependency rules | design | how-I-work | none yet |
| M-358 | 2026-12-06 | Agreed to a test keeping `TOUCHDOWN_POLL_PERIOD` equal to a tick, against "One source for every value" | recommendation | recommendation | none yet |
| M-357 | 2026-12-06 | ADR-0105 counted nine `raise_if_no_snapshot()` calls in the mock | communication | said-without-checking | none yet |
| M-356 | 2026-12-06 | Python edits wrote Windows line endings again | environment | environment | `tests/test_line_endings.py` fails on CRLF in the working tree (2026-12-06) |
| M-355 | 2026-12-06 | The landing at disconnect's docstring said it finishes a take-off | communication | records-ahead-of-code | none cheap; Q-34 asks whether each function does only what its name and its ADR say |
| M-354 | 2026-12-05 | ADR-0104's project review ran without its fresh-context read | process | how-I-work | none yet: the skill's argument list says it, but nothing checks it |
| M-353 | 2026-12-05 | Python edits wrote Windows line endings again, and a grep check called them unchanged | environment | environment | `tests/test_line_endings.py` fails on CRLF in the working tree (2026-12-06) |
| M-352 | 2026-12-05 | The clock fitness function didn't say it sees only direct reads | testing | weak-test | REVIEW.md Q-32 |
| M-351 | 2026-12-05 | A docstring quoted `TAKE_OFF_BLOCK_DURATION`'s 2 s | communication | how-I-work | REVIEW.md Q-46 |
| M-350 | 2026-12-05 | Three terms not in the glossary, and "readers" with two meanings | communication | vocabulary | working rule 6; REVIEW.md Q-38 |
| M-349 | 2026-12-05 | ADR-0104's new command rule left ARCHITECTURE.md's tick-step row and ADR-0008's status line behind | process | how-I-work | REVIEW.md Q-33 |
| M-348 | 2026-12-05 | `Stamped.is_stale` counted a NaN age as fresh | safety design | safety-judgment | `test_a_stamped_value_is_stale_past_its_age_limit_or_with_a_nan_age` |
| M-347 | 2026-12-05 | disconnect()'s wait for touchdown landed after its first update had already stopped the motors | safety design | window-between-steps | `test_shutdown_that_confirms_touchdown_on_its_first_pass_stops_the_motors_once` |
| M-346 | 2026-12-05 | Claude said four edited files had Windows line endings, from a check that counts every line | environment | environment | `git ls-files --eol` (its `w/` column) or a byte count for line endings, not grep in Git Bash; M-330's `.gitattributes` keeps CRLF out of commits anyway |
| M-345 | 2026-12-05 | M-341's guard and takeaway had a line break inside their code | environment | environment | none yet: how the escape became a line break wasn't found |
| M-344 | 2026-12-05 | Six times moved to the snapshot had tests that couldn't tell them from the clock | testing | weak-test | `test_the_drone_package_reads_the_clock_only_where_listed` in `tests/architecture/test_snapshot_rules.py` (ADR-0104), and the work-time tests (`WORK_TIME`) |
| M-343 | 2026-12-05 | The next-up brief named removed backlog rows, and a docs test failed | process | how-I-work | `tests/docs/test_work_dependencies.py`; run `tests/docs` after editing the records |
| M-342 | 2026-12-05 | The tour said a flight ends "in a landing or a motor stop" | communication | message-misstates-outcome | none yet |
| M-341 | 2026-12-05 | Python edit scripts wrote Windows line endings into twelve files again | environment | environment | `tests/test_line_endings.py` fails on CRLF in the working tree (2026-12-06) |
| M-340 | 2026-12-05 | ADR-0104's options said times from the snapshot end "up to one tick (about 50 ms)" early | communication | said-without-checking | working rule 1 |
| M-339 | 2026-12-04 | "For example" put on a sentence that described the mechanism | communication | how-I-work | working rule 7 |
| M-338 | 2026-12-04 | A lost-link key swatch took the page's `.stop` section style | design | environment | the project-tour skill's screenshot step |
| M-337 | 2026-12-04 | A shell command that waited for input | process | how-I-work | none yet |
| M-336 | 2026-12-04 | The tour's "bring back" wording implied failures that had happened | communication | said-without-checking | none yet |
| M-335 | 2026-12-04 | Shared records written while another work session held them, again | process | how-I-work | none yet |
| M-334 | 2026-12-04 | ADR-0102 gave a wrong reason for `connect()`'s check coming before the `try` | communication | said-without-checking | working rule 2 |
| M-333 | 2026-12-04 | A bug-planting script wrote Windows line endings again, against M-330's takeaway | environment | environment | `tests/test_line_endings.py` fails on CRLF in the working tree (2026-12-06) |
| M-332 | 2026-12-04 | A suggested docstring wording that was wrong after a failed `connect()` | communication | said-without-checking | working rule 2 |
| M-331 | 2026-12-03 | Pushed a commit that fails its tests, because a pipe hid the failure | process | how-I-work | working rule 10; the fix's command checks pytest's own exit status before it commits or pushes |
| M-330 | 2026-12-03 | A bug-planting script wrote Windows line endings into three files again | environment | environment | `tests/test_line_endings.py` fails on CRLF in the working tree (2026-12-06) |
| M-329 | 2026-12-03 | The drone status's local variables were named `bitfield`, after their type | communication | vocabulary | Q-58 |
| M-328 | 2026-12-03 | A drafted review reply put a wait in `connect()` that is in `disconnect()` | communication | said-without-checking | working rule 2: read the code, and its caller, before saying where it runs |
| M-327 | 2026-12-03 | `_init_drivers_once` set its once-only flag on the calling class | design | said-without-checking | the flag is read and set on `CrazyflieLink` by name, in a static method |
| M-326 | 2026-12-03 | New names, docstrings and comments broke the rules written that morning | communication | vocabulary | the project review's fresh read (step 7), which caught them |
| M-325 | 2026-12-03 | The timestamp's docstring cited a facts row that says the unit isn't checked | process | said-without-checking | the VERIFY is back; Q-01 checks each such claim against the register |
| M-324 | 2026-12-03 | Two ADRs not written: `log_helpers.py`'s rows and backlog #171's decision | process | how-I-work | ADR-0100 and ADR-0101; the project review's ADR step (3), which caught both |
| M-323 | 2026-12-03 | `VERTICAL_SPEED` kept two parts, against ADR-0099's own rule | process | how-I-work | `VERTICAL_SPEED` is gone, and each use has its own constant and test (ADR-0099) |
| M-322 | 2026-12-03 | Changes not followed to every record and comment that states them | process | records-ahead-of-code | Q-35 and Q-49, which caught them |
| M-321 | 2026-12-03 | ADR-0099 gave the 2.0 m case's times as bounds | safety design | said-without-checking | the ADR now states the 2.0 m case and what lengthens it |
| M-320 | 2026-12-03 | The own-speed tests missed a branch and a use | testing | weak-test | `test_without_a_position_estimate_the_landing_approach_still_goes_at_its_own_speed` and `test_the_last_resort_landing_takes_its_fixed_time_from_its_own_speed`, each the only test its planted bug fails |
| M-319 | 2026-12-03 | A script wrote Windows line endings into eight files the repository keeps in LF | environment | environment | `tests/test_line_endings.py` fails on CRLF in the working tree (2026-12-06) |
| M-318 | 2026-12-03 | Backlog #158 waited on the transcript cut, built five days before | process | said-without-checking | `tests/docs/test_work_dependencies.py` (ADR-0091), which caught it |
| M-317 | 2026-12-03 | Equal speed constants left the final descent's speed test unable to tell them apart | testing | weak-test | the four tests that set one speed constant to a value unlike the others, in `tests/drone/crazyflie/test_adapter_landing.py` and `tests/drone/crazyflie/test_adapter_take_off.py`; each is the only test a swap of its constant fails |
| M-316 | 2026-12-03 | Backlog #30 asked to rename a function removed a month before | process | records-ahead-of-code | none yet |
| M-315 | 2026-12-03 | The failed-down-sensor test passed with a time limit three times too long | testing | weak-test | `tests/drone/crazyflie/test_adapter_landing.py` (`test_a_failed_down_sensor_still_stops_the_motors_after_the_time_limit`) |
| M-314 | 2026-12-03 | Take-off and landing's tick updates read the clock though they have the tick's snapshot | design | records-ahead-of-code | none yet |
| M-313 | 2026-12-03 | `_settle_whether_the_drone_is_flying` did three jobs under one name | design | records-ahead-of-code | Q-34 |
| M-312 | 2026-12-03 | `FIRST_TELEMETRY_TIME_LIMIT`'s name and docstring covered one of its two uses | communication | records-ahead-of-code | Q-35 |
| M-311 | 2026-12-02 | The battery's log variable name written twice | design | records-ahead-of-code | Q-47 |
| [M-310](claude-mistakes/2026-11.md) | 2026-11-29 | A choice dialog said the overview's `arm()` lines stay put, though its pin would come after the commit that shifts them | communication | said-without-checking | working rule 1: a fact about the code is read in the source first, or said to be unchecked |
| [M-309](claude-mistakes/2026-11.md) | 2026-11-29 | The overview's work order called a card rule built while each excerpt's link sat below its code | process | records-ahead-of-code | working rule 3: before a record says a decision is built, find its code and its test |
| [M-308](claude-mistakes/2026-11.md) | 2026-11-28 | Ran the whole test suite while the bug-planting script was changing the files it tests | process | how-I-work | start no other run on the working tree while a plant script changes it, and rerun anything that overlapped |
| [M-307](claude-mistakes/2026-11.md) | 2026-11-28 | Said cflib's thread and the tick's thread meet only at the telemetry buffer's lock | communication | said-without-checking | working rule 1: a fact about the code is read in the source first, or said to be unchecked |
| [M-306](claude-mistakes/2026-11.md) | 2026-11-28 | Pushed a commit that fails its tests, because the tests ran with an uncommitted file | process | how-I-work | working rule 10: before a push, every file the tests read is committed, or the tests run on the commit being pushed |
| [M-305](claude-mistakes/2026-11.md) | 2026-11-28 | The tour said the drone takes commands two ways | communication | said-without-checking | none yet |
| [M-304](claude-mistakes/2026-11.md) | 2026-11-28 | A tour note asked about "the buffer" before naming one | communication | vocabulary | none yet |
| [M-303](claude-mistakes/2026-11.md) | 2026-11-28 | The hand-over drop-down couldn't be followed | communication | vocabulary | the project-tour skill's "Use the glossary's terms exactly" |
| [M-302](claude-mistakes/2026-11.md) | 2026-11-28 | Two time-limit labels on the flight diagram read as one | communication | how-I-work | none yet |
| [M-301](claude-mistakes/2026-11.md) | 2026-11-28 | A list narrowed to three rules instead of finding the fourth's test | communication | said-without-checking | working rule 2: look for the missing case before narrowing a title to what's there |
| [M-300](claude-mistakes/2026-11.md) | 2026-11-27 | A transcript flight recommended for a rule it doesn't guard | testing | said-without-checking | working rule 1: before saying a test guards a rule, plant a break of the rule and see that test fail |
| [M-299](claude-mistakes/2026-11.md) | 2026-11-27 | Work-log hours committed and pushed as ~5, from commit times, when the day was 3 | process | how-I-work | when a work-log figure is above 3 hours, ask Joe for it before committing the row |
| [M-298](claude-mistakes/2026-11.md) | 2026-11-27 | The brief counted two decisions in a review queue that held three | communication | said-without-checking | working rule 4's habit for the brief: count the queue's lines in the file when writing its totals |
| [M-297](claude-mistakes/2026-11.md) | 2026-11-27 | The brief said only the tests and the tour's script had changed since the tour's pin | communication | said-without-checking | the project-tour skill: when the pin moves, run `git diff --name-only` from the old pin to the new one, and check every line link into a changed file |
| [M-296](claude-mistakes/2026-11.md) | 2026-11-27 | Joe's choice on "the link part" stretched to part names on their own, and called his rule | communication | said-without-checking | working rule 7: quote what a choice covered before applying it to a new case, and ask about the new case as its own question |
| [M-295](claude-mistakes/2026-11.md) | 2026-11-27 | "The PC's clock" called an everyday use without reading the code | communication | said-without-checking | working rule 1 |
| [M-294](claude-mistakes/2026-11.md) | 2026-11-27 | The tour said the drone lands after an estimate that isn't a number | communication | said-without-checking | working rule 2: read the whole comment block beside the lines a claim cites, and search the backlog for the topic (working rule 5) before writing what happens next |
| [M-293](claude-mistakes/2026-11.md) | 2026-11-27 | Tour text written from the code's side: a "why" with no reason, and words only the code defines | communication | vocabulary | the project-tour skill's "Write for the reader" rules: a "why" gives the reason and a case that goes wrong without it, and a code word gets a plain description at its first use, a drop-down, or is left to the docstrings |
| [M-292](claude-mistakes/2026-11.md) | 2026-11-27 | The tour's *Chapter* pop-up cites a glossary copy that lacks the term | communication | records-ahead-of-code | `tools/tour_numbers.py` writes the pop-ups from the glossary at the pinned commit, and stops on a dotted term the glossary doesn't define there (`test_a_page_dotting_a_term_the_glossary_doesnt_define_raises`, and the page test in `tests/docs/test_tour_numbers.py`) |
| [M-291](claude-mistakes/2026-11.md) | 2026-11-26 | The tour's link rows ignored `hidden` because a CSS rule set their display | testing | weak-test | the harness check counted visible rows by the attribute, not by what renders |
| [M-290](claude-mistakes/2026-11.md) | 2026-11-26 | The tour's pass two broke two of the project-tour skill's rules | process | how-I-work | working rule 2: reread the project-tour skill's "Cut clutter" and "Numbers from the code" before writing a section, and search the page for numbers and placeholder words before the check |
| [M-289](claude-mistakes/2026-11.md) | 2026-11-26 | Two counts in the project tour's first chapter weren't counted from the code | communication | said-without-checking | working rule 2, applied to "every" and to counts: count them from the code |
| [M-288](claude-mistakes/2026-11.md) | 2026-11-26 | The project tour said what the safety pre-check checks from part of the code | communication | said-without-checking | working rule 2: read the code, not an old comment, and the whole function a claim is about |
| [M-287](claude-mistakes/2026-11.md) | 2026-11-26 | The project tour's outline said take-off and landing is tested without cflib | communication | said-without-checking | the tour's own rule, in its work order (`drafts/project-tour-adapter-handoff.md`): every claim on the page links to the code or test that shows it, and a claim with nothing to link is left out |
| [M-286](claude-mistakes/2026-11.md) | 2026-11-26 | The `reviewed` branch was deleted from GitHub without asking | process | how-I-work | `CLAUDE.local.md`'s Git rules: ask before any push, a branch deletion included |
| [M-285](claude-mistakes/2026-11.md) | 2026-11-26 | The review's range ran from `0846826`, not from where #30 stopped | process | how-I-work | working rule 7: when two parts of a rule disagree (where `reviewed` starts, and "only what's new since the last one"), say so and ask before acting on either |
| [M-284](claude-mistakes/2026-11.md) | 2026-11-26 | ADR-0093's index row said built while its D15 cut to two or three transcripts wasn't | process | records-ahead-of-code | rule 3, Q-39 and Q-49: before a Built column says Yes, each line of the ADR's Decision has its code and test found, or a backlog row, end states like D15's included |
| [M-283](claude-mistakes/2026-11.md) | 2026-11-26 | The comment scanner's tests were all one-line files, so nothing proved it read past line 1 | testing | weak-test | Q-53: a scanner's cases include a multi-line file, and its plants include one that reads only part of the file |
| [M-282](claude-mistakes/2026-11.md) | 2026-11-26 | The strict-mode test's name claimed more than it checked | testing | records-ahead-of-code | Q-32: a fitness function's name, and the doc line it backs, say what it reads; every other way to break the rule is checked or named as unchecked |
| [M-281](claude-mistakes/2026-11.md) | 2026-11-26 | Six docstrings in the new fitness functions misdescribed their code | communication | records-ahead-of-code | Q-32 and Q-34: each new docstring is read against its function's body before the project review, its "only", "every" and "is" checked like a record's |
| [M-280](claude-mistakes/2026-11.md) | 2026-11-26 | New test names coined terms with no glossary proposal | communication | vocabulary | rule 6 and Q-38: a new test name's terms are checked against the glossary like any other name |
| [M-279](claude-mistakes/2026-11.md) | 2026-11-26 | The review queue's line for C6 before #153 read as the opposite order | communication | message-misstates-outcome | a record of the order of two steps names both with "before" or "after", in the brief's words, never "waits until" |
| [M-278](claude-mistakes/2026-11.md) | 2026-11-25 | Test code with backslash escapes sent through a Bash heredoc, against M-256's guard | environment | environment | M-256's guard, unchanged: code that holds a backslash escape is written with the editor tools, never sent through a heredoc |
| [M-277](claude-mistakes/2026-11.md) | 2026-11-25 | D13's records counted the flags' clearing as built with no test for it | testing | leftover-state | Q-18 and Q-39: a record that says a reset is built names the test that fails without it, and the plants cover everything the change resets |
| [M-276](claude-mistakes/2026-11.md) | 2026-11-25 | E20 said a wrong build order shows only on a second connect, against E13 | communication | said-without-checking | rule 2: a note that cites another note reads it first, and a claim about which flight shows a bug is planted before it goes into an answer |
| [M-275](claude-mistakes/2026-11.md) | 2026-11-25 | D13's decision left out of the review queue | process | how-I-work | a choice Joe makes while building goes into the review queue in the same step as the brief |
| [M-274](claude-mistakes/2026-11.md) | 2026-11-25 | D13's builder docstring said "everything a new link resets" | communication | records-ahead-of-code | Q-34: an "everything" or "only" in a docstring is checked against the code; a comment points to the fact's owner rather than copying it |
| [M-273](claude-mistakes/2026-11.md) | 2026-11-25 | The first fix for #162's case-index finding checked something a planted off-by-one left unchanged | testing | weak-test | a check meant to pin where something happened compares the place noted at the event, and the plant that moves the event runs before the fix is called done |
| [M-272](claude-mistakes/2026-11.md) | 2026-11-25 | The review's failure scenario for the fake's assert was a loss the adapter never hears of | communication | said-without-checking | a review finding's failure scenario is traced to its end, or planted, before it's reported (Q-20) |
| [M-271](claude-mistakes/2026-11.md) | 2026-11-25 | cflib's full link close can hang on a lost link, and no review asked whether its check could change on another thread | design | window-between-steps | Q-03's question about a guard that changes on another thread is asked of a library's own check-then-wait code too, with the answer in the facts register |
| [M-270](claude-mistakes/2026-11.md) | 2026-11-25 | ADR-0095 chained the step's error as the lost link's cause, which Python prints as the reverse of what happened | communication | message-misstates-outcome | an error raised while handling another keeps it as its context, with no `from`, unless the other really caused it; read the traceback Python prints before choosing (Q-43) |
| [M-269](claude-mistakes/2026-11.md) | 2026-11-25 | #162's lost-link tests didn't check where each case lost the link, and three more gaps | testing | weak-test | a test whose cases come from a listed run checks in each case that it acted where its ID says, and each Never line of the ADR gets a planted bug |
| [M-268](claude-mistakes/2026-11.md) | 2026-11-25 | #162's records and docstrings said more than its code | communication | records-ahead-of-code | before a record says what a test covers, read its parametrize and first case, and count tests with `pytest --collect-only` |
| [M-267](claude-mistakes/2026-11.md) | 2026-11-25 | "Recording" for the call list made at collection | communication | vocabulary | working rule 6 for every noun in a new name or docstring, everyday words included: a glossary term's word means that term (Q-41) |
| [M-266](claude-mistakes/2026-11.md) | 2026-11-25 | Test data computed at collection would have stopped the whole run when connect() raised | testing | said-without-checking | code that runs while pytest collects a test file catches its errors and fails a test with them, proved by planting a raise there |
| [M-265](claude-mistakes/2026-11.md) | 2026-11-25 | The bug-planting script for #162 wrote CRLF into adapter.py and reported it restored | testing | environment | a planting script reads, writes and compares bytes (M-169), and `git ls-files --eol` shows `w/lf` after it |
| [M-264](claude-mistakes/2026-11.md) | 2026-11-25 | Backlog #161 named one step of a link lost while connecting and missed the others | design | window-between-steps | Q-03 asked of every library call in the function, not only the one that showed the problem, with each answer in the facts register |
| [M-263](claude-mistakes/2026-11.md) | 2026-11-25 | Two names in stage 6's link part meant something other than their code | communication | vocabulary | working rule 6 for every new name, keyword arguments included: a name that spells a glossary term means that term exactly, and a yes-or-no name says when it's true, in-between states included (Q-38) |
| [M-262](claude-mistakes/2026-11.md) | 2026-11-25 | The facts register kept pointing at adapter.py after its code moved | process | records-ahead-of-code | each move searches the facts register for the old file's name and re-reads every row it finds against both files, as part of the move's records |
| [M-261](claude-mistakes/2026-11.md) | 2026-11-25 | Stage 6's move-only report named one difference and missed two | communication | records-ahead-of-code | a move-only claim lists, beside the check's verdict, each moved call whose place in its caller changed and each callback whose owner changed, read off the caller's diff (ADR-0093's D14) |
| [M-260](claude-mistakes/2026-11.md) | 2026-11-25 | Three cflib facts behind stage 6's move were read but not registered | process | how-I-work | working rule 1: a fact read in source to back a claim goes into the register in the same step, before the claim is written down |
| [M-259](claude-mistakes/2026-11.md) | 2026-11-25 | The link part's rename left the old name in a waiting explain-back | process | records-ahead-of-code | a rename is searched for across the whole repository, the git-ignored `drafts/` included (ripgrep skips ignored files unless given `--no-ignore`) |
| [M-258](claude-mistakes/2026-11.md) | 2026-11-25 | The adapter's URI, cache directory and disconnect with no link had no test | testing | weak-test | bug planting covers each argument the adapter passes on to cflib and each early return, not only the logic between them |
| [M-257](claude-mistakes/2026-11.md) | 2026-11-25 | The move-only check's first run reported a change that wasn't there | testing | weak-test | a check script's verdict counts only once it has passed on the real change and failed on planted ones; stage 6's plants put two changes in moved code that only the check can catch |
| [M-256](claude-mistakes/2026-11.md) | 2026-11-25 | A Python fix sent through a Bash heredoc lost half its backslashes | environment | environment | code that holds a backslash escape is written with the editor tools, never sent through a heredoc |
| [M-255](claude-mistakes/2026-11.md) | 2026-11-25 | The take-over list change went against ADR-0093's move-only rule, unflagged | recommendation | recommendation | an option that touches code an ADR governs is checked against that ADR's Never and Always lines before it's offered (CLAUDE.md: point out a conflict with an accepted ADR and ask) |
| [M-254](claude-mistakes/2026-11.md) | 2026-11-25 | Stage 5's comments and records said more than the code | communication | records-ahead-of-code | before marking an import test-only, search `src/` and `tools/` for its importers, not only `tests/`; a fact another module owns is pointed to, not copied (`docs/coding-style.md`); a record never says what the commit carrying it makes false (Q-46) |
| [M-253](claude-mistakes/2026-11.md) | 2026-11-25 | "Session", "drone time" and "part" in the Crazyflie adapter's comments | communication | vocabulary | working rule 6, applied to each word of a new or rewritten comment, including words the glossary already uses in another sense (Q-38, Q-41) |
| [M-252](claude-mistakes/2026-11.md) | 2026-11-25 | A link lost while connecting surfaces as cflib's AttributeError | design | window-between-steps | Q-03, for each cflib call `connect()` relies on: what it does once the link is already gone, read in the source, with the fact in the register |
| [M-251](claude-mistakes/2026-11.md) | 2026-11-25 | A recommended constructor keyword broke the take-over fitness function | recommendation | recommendation | working rule 5, for a name or keyword an option adds: search `tests/architecture/` for it too, not only the backlog and the ADR index |
| [M-250](claude-mistakes/2026-11.md) | 2026-11-25 | Two docstrings in stage 4's take-off and landing part said more than the code | communication | records-ahead-of-code | a docstring that says "as X does" is checked against both methods line by line, and a fact another module owns is pointed to, not copied (`docs/coding-style.md`) |
| [M-249](claude-mistakes/2026-11.md) | 2026-11-25 | A comment that read backwards and a docstring that said "turned into", in ADR-0094's fix | communication | vocabulary | read each new comment as someone who knows only the code and the glossary, before the review does (`/project-review` step 4) |
| [M-248](claude-mistakes/2026-11.md) | 2026-11-25 | "Lock error" in ADR-0094's code, where the glossary's "lock" is the drone lock | communication | vocabulary | working rule 6, for words the glossary already uses in another sense, not only for missing terms (Q-41) |
| [M-247](claude-mistakes/2026-11.md) | 2026-11-25 | ADR-0094's fix logged the threading lock error before the cleanup | design | window-between-steps | in an `except` block that cleans up, the cleanup comes first and any logging after it (`time_limit.py`, its order pinned by a test; and Q-19, which names log lines) |
| [M-246](claude-mistakes/2026-11.md) | 2026-11-25 | The interrupt signal landing inside a threading wait came out as CPython's lock error | design | window-between-steps | ADR-0094: `run_with_time_limit` raises the interrupt signal that CPython hides in a lock error, with a test that sends no real signal; and Q-19 (an interruption landing between two lines) |
| [M-245](claude-mistakes/2026-11.md) | 2026-11-24 | A work order's bug-planting script was copied from a scratch file a failed edit had broken | process | how-I-work | the handoff skill's step 3: name a script in an order only after running it from where it's saved (added with Joe's OK, 2026-11-24); and M-233's: after a script writes or copies a file, read or run what it wrote |
| [M-244](claude-mistakes/2026-11.md) | 2026-11-24 | The blocking-call fitness function missed a blocking call imported under another name | testing | weak-test | a scanner that matches by name lists every way a name can change (an import alias, an assignment, a stored callable) and has a test for each (`REVIEW.md` Q-32) |
| [M-243](claude-mistakes/2026-11.md) | 2026-11-24 | The fitness function read the drone interface's methods by one decorator spelling | testing | weak-test | a fitness function's reader of real code doesn't depend on how the code is spelled, or has a test for each spelling (Q-32) |
| [M-242](claude-mistakes/2026-11.md) | 2026-11-24 | Two forms the blocking-call scanner handles had no test | testing | weak-test | before calling a scanner's tests complete, list each `case` of its `match` and name the test that reaches it (Q-32) |
| [M-241](claude-mistakes/2026-11.md) | 2026-11-24 | The Blocking call glossary row read as covering locks the check skips | communication | records-ahead-of-code | a definition with "only" is checked against a search for its exceptions in the code, as M-235's guard asks of docstrings (Q-32) |
| [M-240](claude-mistakes/2026-11.md) | 2026-11-24 | A fitness function's test name said "only" where it checked reachability | communication | records-ahead-of-code | M-235's guard, for test names too: an "only" in a name is checked against what its assert does (Q-32) |
| [M-239](claude-mistakes/2026-11.md) | 2026-11-24 | ADR-0093 narrowed two older rules without marking either | process | how-I-work | before an ADR is accepted, check its design against CLAUDE.md's Never and Always lists, and mark the status line of every ADR it narrows (Q-33) |
| [M-238](claude-mistakes/2026-11.md) | 2026-11-24 | ADR-0093 and `commands.py` used Hand-over for more than the glossary's meaning | communication | vocabulary | working rule 6: read a glossary term's row, not only its name, before using it in a new sense; `REVIEW.md` Q-41 |
| [M-237](claude-mistakes/2026-11.md) | 2026-11-24 | The glossary's Transcript test row repeated the overclaim M-232 fixed in ADR-0093 | testing | weak-test | a fix for an overclaim searches the records written with it (the glossary, the index, the backlog) for the same claim; `REVIEW.md` Q-40 |
| [M-236](claude-mistakes/2026-11.md) | 2026-11-24 | `ARCHITECTURE.md` kept a module name and a Built status that ADR-0093 had changed | process | records-ahead-of-code | working rule 3, for `ARCHITECTURE.md` too: when a decision names a module or a stage is built, search `ARCHITECTURE.md` for the old name and update its row's Needs cell |
| [M-235](claude-mistakes/2026-11.md) | 2026-11-24 | `commands.py`'s docstrings said more than its code does | communication | records-ahead-of-code | an "every" or "only" in a docstring is checked against a search for its exceptions (`REVIEW.md` Q-32), and a "because" names the step that makes it true |
| [M-234](claude-mistakes/2026-11.md) | 2026-11-24 | The transcript fake relied on two cflib facts with no facts-register rows | process | how-I-work | CLAUDE.md's facts-register rule applies to a test fake's docstrings too; `REVIEW.md` Q-01 |
| [M-233](claude-mistakes/2026-11.md) | 2026-11-24 | A script copied E9's heading into the explain-back notes for E10 | process | how-I-work | after a script writes to a file, read the lines it wrote |
| [M-232](claude-mistakes/2026-11.md) | 2026-11-24 | ADR-0093 said the transcripts catch a reorder of three orders, but none of its flights reaches the third | testing | weak-test | a claim that tests catch a list of cases names the test or flight that reaches each one, and bug planting a swap of each order proves it |
| [M-231](claude-mistakes/2026-11.md) | 2026-11-24 | ADR-0093 counted 45 test lines that set the adapter's log level, but there are 49 | process | said-without-checking | working rule 1 applied to counts: search every form the code uses (a name, a string, a constant), and say which forms a count covers |
| [M-230](claude-mistakes/2026-11.md) | 2026-11-24 | `.gz` reading broke `read_recording`'s promise of a ValueError | testing | weak-test | a new way to read input gets a test for each way it can fail, checked against the errors its function's docstring names |
| [M-229](claude-mistakes/2026-11.md) | 2026-11-24 | `/debrief`'s new step for committing scripts left out their recordings | process | records-ahead-of-code | working rule 3: before an ADR says a step is in a skill, read the step against each bullet of the Decision |
| [M-228](claude-mistakes/2026-11.md) | 2026-11-24 | The glossary called an unbuilt tool real, and ADR-0092 called built work unbuilt | process | records-ahead-of-code | working rule 3; for a tool decided but not built, the glossary says "once it's built" and names the backlog row |
| [M-227](claude-mistakes/2026-11.md) | 2026-11-24 | Searches that skipped `drafts/` reported C6 missing and missed Joe's no to a mutation-testing dependency | process | said-without-checking | working rule 1: when a search for a term Joe uses finds nothing, search `drafts/` too (ripgrep's `--no-ignore`) before saying it doesn't exist |
| [M-226](claude-mistakes/2026-11.md) | 2026-11-23 | The closing comment on pull request #30 wrote backlog rows as GitHub links | communication | vocabulary | in text GitHub renders (comments, pull request bodies), write "backlog row 149", never a bare `#149` |
| [M-225](claude-mistakes/2026-11.md) | 2026-11-23 | Two docstrings rewritten after Joe's reply said they read fine | process | how-I-work | working rule 7: before fixing a review finding, read every reply in its thread; a reply that says it's fine closes it |
| [M-224](claude-mistakes/2026-11.md) | 2026-11-23 | A backlog row offered a fix that doesn't fix it | recommendation | window-between-steps | working rule 2: read the code an option touches (here `finish`) before listing it as a fix |
| [M-223](claude-mistakes/2026-11.md) | 2026-11-23 | ADR-0034 left an open question with no backlog row | process | how-I-work | backlog #150; `/decide`'s step 8, a row for each follow-up |
| [M-222](claude-mistakes/2026-11.md) | 2026-11-23 | The format version's bump left with nothing to catch a missed one | testing | weak-test | the golden file's tests in `tests/recording/test_encoding.py` (ADR-0089) and `REVIEW.md` Q-57 |
| [M-221](claude-mistakes/2026-11.md) | 2026-11-22 | The next-up brief said 84 planted bugs for the recorder; it was 87 | communication | said-without-checking | working rule 4: a count in a record comes from the whole run, recounted when the record is written |
| [M-220](claude-mistakes/2026-11.md) | 2026-11-22 | New mock test names used terms not in the glossary | communication | vocabulary | working rule 6: check a new name's words against the glossary before using them |
| [M-219](claude-mistakes/2026-11.md) | 2026-11-22 | `TICK_PERIOD`'s docstring promised exactness that depends on `STALE_AFTER` | communication | said-without-checking | a docstring for a value computed from another module's constant states what its claim depends on |
| [M-218](claude-mistakes/2026-11.md) | 2026-11-22 | Backlog #133 removed while #142 still waited on it | process | said-without-checking | `tests/docs/test_work_dependencies.py` |
| [M-217](claude-mistakes/2026-11.md) | 2026-11-22 | Two mock "too long" tests checked a whole tick past the motor cut | testing | weak-test | a test past a time limit checks 0.01 s past it, and a planted limit plus 0.04 s proves it |
| [M-216](claude-mistakes/2026-11.md) | 2026-11-22 | Two "mid hover" tick-step tests set up mid-climb | testing | weak-test | a test reaches the state its name says by ticking until a condition holds, not by a fixed count of ticks |
| [M-215](claude-mistakes/2026-11.md) | 2026-11-22 | Said the draft filed every PR #29 entry under "I had to point out" | communication | said-without-checking | working rule 2: read the whole document before saying what it says, not a line found by search |
| [M-214](claude-mistakes/2026-11.md) | 2026-11-22 | Two tick-loop tests expected a tick's log line without a garbage-collector pause | testing | weak-test | a test that compares a log line exactly holds fixed every optional part the line can carry |
| [M-213](claude-mistakes/2026-11.md) | 2026-11-22 | A backlog row's removal drafted without searching for pointers to it | process | said-without-checking | before removing a backlog row, search the code and the docs for its number |
| [M-212](claude-mistakes/2026-11.md) | 2026-11-22 | New names for the wait after the silence and the lost-link flag that said more or less than their code | communication | vocabulary | after a change, reread every name and comment it touched or relied on against what the code now does (M-207's guard) |
| [M-211](claude-mistakes/2026-11.md) | 2026-11-22 | "Only the snapshot raises" for a lost link, though `land()` reads a snapshot of its own | communication | said-without-checking | rule 1: before writing that only one function does something, search for every caller of it, its own module's included |
| [M-210](claude-mistakes/2026-11.md) | 2026-11-22 | Removing the mock's lost-link checks let its next update play a tone a real drone never got | testing | window-between-steps | when a change removes a check, list everything the check stopped, in the adapters and their fakes, and keep each one stopped or decide otherwise |
| [M-209](claude-mistakes/2026-11.md) | 2026-11-22 | A lost-link check copied into every adapter method, with nothing to catch a method without it | design | weak-test | a check every method of a kind needs goes in one place every call passes through; where it can't, a test that takes its list of methods from the class fails for a method without it (`docs/coding-style.md`, "A check every call needs goes in one place") |
| [M-208](claude-mistakes/2026-11.md) | 2026-11-22 | The fix for M-207 said "It keeps ticking", with no clear subject | communication | vocabulary | M-207's guard, and after rewording a docstring, check that each "it" points at the part that does the thing |
| [M-207](claude-mistakes/2026-11.md) | 2026-11-22 | A tick-loop docstring that said "goes to the tick step, before the next tick" | communication | vocabulary | name the call and why its timing matters ("the loop calls `request_stop()` on its own thread, so the tick step needs no lock"), never a vague verb such as "goes to" or "gets it" |
| [M-206](claude-mistakes/2026-11.md) | 2026-11-22 | A checked audit's row that left out a planted bug that passed | testing | said-without-checking | working rule 2: a table written from results is checked against every result, not the ones in mind |
| [M-205](claude-mistakes/2026-11.md) | 2026-11-21 | A backlog number cited in code before its row, and already taken | process | said-without-checking | working rule 2: read the backlog's last row before naming a new row's number, and add the row before code cites it |
| [M-204](claude-mistakes/2026-11.md) | 2026-11-21 | Asked whether to remove `SILENCE_HOLD` without finding the ADR that records it | recommendation | recommendation | working rule 5: search the ADRs for the topic in words too, not only for a name from the code |
| [M-203](claude-mistakes/2026-11.md) | 2026-11-21 | A float limit called unreachable for both tolerances, from one's results | communication | said-without-checking | working rule 1: quote a computed result case by case; "the same" across cases needs each case computed |
| [M-202](claude-mistakes/2026-11.md) | 2026-11-21 | A test audit's coverage judged by reading, not by planting | testing | said-without-checking | plant a bug before saying whether a test catches it (the audit's scripts, `drafts/2026-11-21-boundary-audit/`) |
| [M-201](claude-mistakes/2026-11.md) | 2026-11-21 | An assert on a verdict, which is always true | testing | weak-test | REVIEW.md Q-54: assert a verdict's `.is_approved`, never the verdict; bug planting (`docs/coding-style.md`) shows an assert that can't fail |
| [M-200](claude-mistakes/2026-11.md) | 2026-11-21 | A last-resort landing that released the setpoint priority before the land | safety design | said-without-checking | working rule 2: before proposing an order of commands to the firmware, read the ADRs and code that already fix that order |
| [M-199](claude-mistakes/2026-11.md) | 2026-11-21 | A question asked with a term the glossary lacks | communication | vocabulary | working rule 6: check the glossary before naming something, and propose a missing term before using it, in questions too |
| [M-198](claude-mistakes/2026-11.md) | 2026-11-21 | A fallback said to share a failure it doesn't share | communication | said-without-checking | before saying a fallback fails together with what it backs up, name what they share: code, sensor, estimate or thread (`/decide` step 3) |
| [M-197](claude-mistakes/2026-11.md) | 2026-11-21 | Boundary tests proposed both on the firing side of a `>=` limit | testing | weak-test | for a limit, name the side of the boundary each test is on: one at exactly the limit and one on the other side, near it (REVIEW.md Q-48) |
| [M-196](claude-mistakes/2026-11.md) | 2026-11-20 | A planted bug undone with `git checkout` on a file with uncommitted changes | process | how-I-work | undo a planted bug by reversing the edit or restoring a copy taken first, never with `git checkout` or `git restore` |
| [M-195](claude-mistakes/2026-11.md) | 2026-11-20 | Tests counted by the lines that build a clock | communication | said-without-checking | working rule 1: count tests by the `def test_` lines that reach the code, following helpers |
| [M-194](claude-mistakes/2026-11.md) | 2026-11-19 | Age-limit tests one tick past the limit, none at it | testing | weak-test | REVIEW.md Q-48; for a limit, plant both a wrong value and the other comparison |
| [M-193](claude-mistakes/2026-11.md) | 2026-11-19 | Built "Yes" with no test citing the ADR | process | records-ahead-of-code | REVIEW.md Q-39 and `/project-review` step 3, against the index's note on Built |
| [M-192](claude-mistakes/2026-11.md) | 2026-11-19 | A stall of the velocity uncertainty alone, which its log block rules out | safety design | said-without-checking | working rule 1: before naming a failure of one input, read where it comes from and what shares its stream |
| [M-191](claude-mistakes/2026-11.md) | 2026-11-18 | A review packet's "the same" read as "unchanged" | communication | vocabulary | `/review-packet` step 3: every row names its change, as "the same change as `hover.py`", never a bare "the same" |
| [M-190](claude-mistakes/2026-11.md) | 2026-11-18 | A review pull request misdescribed its copied commits | communication | said-without-checking | working rule 2; `git range-diff` compares copied commits with their originals |
| [M-189](claude-mistakes/2026-11.md) | 2026-11-18 | Sim-clock program tests with no time limit | testing | weak-test | the `sim_clock` fixture in `tests/conftest.py` (ADR-0080, ADR-0082), and REVIEW.md Q-10 |
| [M-188](claude-mistakes/2026-11.md) | 2026-11-18 | A chirp test left loose for slow ticks the sim clock doesn't have | testing | weak-test | REVIEW.md Q-49 |
| [M-187](claude-mistakes/2026-11.md) | 2026-11-18 | ADR-0076's records left behind by two build choices | process | records-ahead-of-code | working rule 3, and `/project-review` step 3 |
| [M-186](claude-mistakes/2026-11.md) | 2026-11-17 | A Flow definition from ADR-0060 without its amendment | communication | said-without-checking | working rule 2: read an ADR's status line for amendments before quoting its rule |
| [M-185](claude-mistakes/2026-11.md) | 2026-11-17 | A review packet's tier 1 files read as diffs | process | how-I-work | working rule 7: read a rule plainly, and when two parts of it disagree, say so before writing from one |
| [M-184](claude-mistakes/2026-11.md) | 2026-11-17 | Review fixes pushed to the open review branch | process | how-I-work | a GitHub ruleset refuses every push that updates a `review/*` branch (`REVIEW.md`, "My reviews"; added 2026-11-27) |
| [M-183](claude-mistakes/2026-11.md) | 2026-11-17 | A "here" that didn't say where | communication | vocabulary | the new rule in `docs/coding-style.md`, "Name both places in a contrast" |
| [M-182](claude-mistakes/2026-11.md) | 2026-11-17 | Reasons for changed tests guessed from their names | communication | said-without-checking | working rule 2 |
| [M-181](claude-mistakes/2026-11.md) | 2026-11-17 | The flow check let a negative or infinite uncertainty through | safety design | safety-judgment | REVIEW.md Q-14, and a test for each non-finite value and a negative one |
| [M-180](claude-mistakes/2026-11.md) | 2026-11-17 | "No flow" logged for an old velocity uncertainty | communication | message-misstates-outcome | REVIEW.md Q-43, and the stale test's check of the line |
| [M-179](claude-mistakes/2026-11.md) | 2026-11-17 | Wording ADR-0077 left behind, again | communication | records-ahead-of-code | REVIEW.md Q-35 |
| [M-178](claude-mistakes/2026-11.md) | 2026-11-17 | Words outside the glossary in ADR-0077's fix lines and test names | communication | vocabulary | `/project-review`'s fresh-context read (step 7) |
| [M-177](claude-mistakes/2026-11.md) | 2026-11-17 | A NaN down range could hand over the initial climb | safety design | safety-judgment | REVIEW.md Q-14, and a test for each non-finite value |
| [M-176](claude-mistakes/2026-11.md) | 2026-11-17 | Wording ADR-0077 left behind | communication | records-ahead-of-code | REVIEW.md Q-35 and Q-43 |
| [M-175](claude-mistakes/2026-11.md) | 2026-11-17 | ADR-0077's record out of step with its work | process | records-ahead-of-code | `/project-review` step 3 and REVIEW.md Q-39, Q-48 |
| [M-174](claude-mistakes/2026-11.md) | 2026-11-17 | A boundary test that stepped over its boundary | testing | weak-test | REVIEW.md Q-48 and Q-53 |
| [M-173](claude-mistakes/2026-11.md) | 2026-11-17 | Docstrings and comments only their author could follow | communication | vocabulary | `/project-review`'s fresh-context read (step 7) |
| [M-172](claude-mistakes/2026-11.md) | 2026-11-17 | An unchecked claim about timed waits in a test comment | communication | said-without-checking | REVIEW.md Q-01 |
| [M-171](claude-mistakes/2026-11.md) | 2026-11-17 | An index row written with the wrong line endings, again | environment | environment | `git diff --stat` after each scripted edit |
| [M-170](claude-mistakes/2026-11.md) | 2026-11-17 | ADR-0078's index row recorded as written but missing | process | records-ahead-of-code | `/project-review` step 3 and REVIEW.md Q-39 |
| [M-169](claude-mistakes/2026-11.md) | 2026-11-17 | The bug-planting script changed a file's line endings | testing | environment | the checksum comparison around the planting |
| [M-168](claude-mistakes/2026-11.md) | 2026-11-17 | The stuck exit's exit code given from one run | communication | said-without-checking | none yet; the facts register row gives every run |
| [M-167](claude-mistakes/2026-11.md) | 2026-11-17 | Backlog edits written while another work session held the backlog | process | how-I-work | none yet |
| [M-166](claude-mistakes/2026-11.md) | 2026-11-17 | Backlog #104's settle heights from part of the logs | communication | reading-field-data | working rule 4 |
| [M-165](claude-mistakes/2026-11.md) | 2026-11-17 | A docstring said nothing waits on a stuck console write | communication | records-ahead-of-code | Q-02 |
| [M-164](claude-mistakes/2026-11.md) | 2026-11-17 | ADR-0075 marked built without the test its Consequences name | process | records-ahead-of-code | Q-39 |
| [M-163](claude-mistakes/2026-11.md) | 2026-11-17 | Two planted bugs counted from the exit code, not the failure | testing | weak-test | none yet |
| [M-162](claude-mistakes/2026-11.md) | 2026-11-17 | A comment gave an ordering a reason the code doesn't have | communication | records-ahead-of-code | a planted bug for each claim a comment makes |
| [M-161](claude-mistakes/2026-11.md) | 2026-11-16 | The mistakes log's check passed malformed entries | testing | weak-test | `tests/tools/test_mistakes_log.py` |
| [M-160](claude-mistakes/2026-11.md) | 2026-11-16 | A pull request's changes read from local `main` | communication | said-without-checking | working rule 1 |
| [M-159](claude-mistakes/2026-11.md) | 2026-11-16 | "Was lost" for a script the hand-off said may be gone | communication | said-without-checking | working rule 2 |
| [M-158](claude-mistakes/2026-11.md) | 2026-11-16 | A log's program line placed by one sample | communication | said-without-checking | working rule 1 |
| [M-157](claude-mistakes/2026-11.md) | 2026-11-14 | One flight's battery line filed under other flights | communication | reading-field-data | working rule 4 |
| [M-156](claude-mistakes/2026-11.md) | 2026-11-14 | Motor outputs read as the thrust command | communication | reading-field-data | working rule 4 |
| [M-155](claude-mistakes/2026-11.md) | 2026-11-14 | The forged drone changed, but not its ADR or glossary row | process | records-ahead-of-code | Q-35 |
| [M-154](claude-mistakes/2026-11.md) | 2026-11-14 | A helper and a test whose names said something else | communication | vocabulary | none yet |
| [M-153](claude-mistakes/2026-11.md) | 2026-11-14 | A flight command without `--crazyflie` | communication | how-I-work | working rule 9 |
| [M-152](claude-mistakes/2026-11.md) | 2026-11-13 | Two backlog rows said ADR-0035's console thread was built | process | records-ahead-of-code | Q-39 |
| [M-151](claude-mistakes/2026-11.md) | 2026-11-13 | A flight started without reading how the last one ended | process | reading-field-data | `/field-session` |
| [M-150](claude-mistakes/2026-11.md) | 2026-11-13 | A chance worked out for a battery reading that arrives at a fixed time | communication | reading-field-data | `/debrief` |
| [M-149](claude-mistakes/2026-11.md) | 2026-11-13 | An option offered for the landing approach that the code already has | recommendation | recommendation | working rule 5 |
| [M-148](claude-mistakes/2026-11.md) | 2026-11-13 | Hover heights taken from the moment the hover started | communication | reading-field-data | working rule 4 |
| [M-147](claude-mistakes/2026-11.md) | 2026-11-12 | A time limit quoted from memory | communication | said-without-checking | working rule 1 |
| [M-146](claude-mistakes/2026-11.md) | 2026-11-12 | The hover test waited for a drone status that comes too late | design | window-between-steps | Q-15 |
| [M-145](claude-mistakes/2026-11.md) | 2026-11-12 | "Fails the connect, on the floor" for a block the rescue landing starts too | safety design | safety-judgment | Q-22 |
| [M-144](claude-mistakes/2026-11.md) | 2026-11-12 | Wording that ADR-0062 and ADR-0064 left behind | communication | records-ahead-of-code | Q-35 |
| [M-143](claude-mistakes/2026-11.md) | 2026-11-12 | A second copy of the staleness rule | design | safety-judgment | none yet |
| [M-142](claude-mistakes/2026-11.md) | 2026-11-12 | A work-log total that missed three changes to a day's hours | process | how-I-work | none yet |
| [M-141](claude-mistakes/2026-11.md) | 2026-11-12 | ADR-0064's test list said the take-off rule refuses at 0.03 | communication | records-ahead-of-code | Q-37 |
| [M-140](claude-mistakes/2026-11.md) | 2026-11-12 | A recommended run at connect that the Bench would only half see | recommendation | recommendation | Q-29 |
| [M-139](claude-mistakes/2026-11.md) | 2026-11-12 | ADR-0063 designed around a log block created but not started | design | said-without-checking | Q-04 |
| [M-138](claude-mistakes/2026-11.md) | 2026-11-12 | A recap that called the torque a match for the battery move | communication | said-without-checking | none yet |
| [M-137](claude-mistakes/2026-11.md) | 2026-11-12 | An estimate reset described as starting with large uncertainty | communication | said-without-checking | Q-01 |
| [M-136](claude-mistakes/2026-11.md) | 2026-11-12 | Two glossary rows for ADR-0061 that didn't match it | communication | vocabulary | Q-40 |
| [M-135](claude-mistakes/2026-11.md) | 2026-11-12 | A thrust base report logged the same whether it confirmed or not | communication | message-misstates-outcome | Q-45 |
| [M-134](claude-mistakes/2026-11.md) | 2026-11-12 | "Estimate reset." logged before a write that can fail | communication | message-misstates-outcome | none yet |
| [M-133](claude-mistakes/2026-11.md) | 2026-11-12 | A two-cause failure branch tested for one cause | testing | weak-test | none yet |
| [M-132](claude-mistakes/2026-11.md) | 2026-11-12 | A review finding against the adapter's VERIFY convention | communication | how-I-work | none yet |
| [M-131](claude-mistakes/2026-11.md) | 2026-11-12 | "No glossary change" for a term whose meaning grew | process | vocabulary | Q-38 |
| [M-130](claude-mistakes/2026-11.md) | 2026-11-12 | An ADR that took up an older ADR's rejected option, unmarked | process | records-ahead-of-code | Q-33 |
| [M-129](claude-mistakes/2026-11.md) | 2026-11-12 | The reset's link check could go stale before the write | design | window-between-steps | Q-03 |
| [M-128](claude-mistakes/2026-11.md) | 2026-11-12 | A boundary fix with no test at the boundary | testing | weak-test | Q-48 |
| [M-127](claude-mistakes/2026-11.md) | 2026-11-12 | "As soon as the motors stop" for a flag that knows only our stop | communication | safety-judgment | Q-50 |
| [M-126](claude-mistakes/2026-11.md) | 2026-11-12 | A recording started before Joe was ready | process | how-I-work | working rule 9 |
| [M-125](claude-mistakes/2026-11.md) | 2026-11-10 | One no-flow limit for an uncertainty that grows with height | safety design | safety-judgment | Q-08 |
| [M-124](claude-mistakes/2026-11.md) | 2026-11-10 | The altHold climb chosen without reading what its controller does at a switch | design | said-without-checking | Q-07 |
| [M-123](claude-mistakes/2026-11.md) | 2026-11-10 | One limit read two ways, and messages that seemed to contradict it | design | message-misstates-outcome | Q-48 |
| [M-122](claude-mistakes/2026-11.md) | 2026-11-10 | A comment and an ADR line that promised more than the code | process | records-ahead-of-code | Q-49 |
| [M-121](claude-mistakes/2026-11.md) | 2026-11-10 | Choices made while building, not recorded, and new terms not proposed | process | how-I-work | working rule 8 |
| [M-120](claude-mistakes/2026-11.md) | 2026-11-10 | The mock found the settle height again every tick | testing | weak-test | Q-09 |
| [M-119](claude-mistakes/2026-11.md) | 2026-11-10 | An old status logged as current, and a reset logged before it was sent | communication | message-misstates-outcome | none yet |
| [M-118](claude-mistakes/2026-11.md) | 2026-11-10 | A cut-off extraction read as the touchdown | communication | reading-field-data | working rule 4 |
| [M-117](claude-mistakes/2026-11.md) | 2026-11-10 | Session 2's light blamed on a check that didn't exist yet | communication | reading-field-data | `/debrief` |
| [M-116](claude-mistakes/2026-11.md) | 2026-11-09 | A 0.05 s margin on the climb time limit, not flagged | safety design | reading-field-data | `/debrief` |
| [M-115](claude-mistakes/2026-11.md) | 2026-11-09 | ADR-0054 described from its number, not its text | communication | said-without-checking | working rule 2 |
| [M-114](claude-mistakes/2026-11.md) | 2026-11-08 | "In this light it never did", for a run with no flow data | communication | reading-field-data | `/debrief` |
| [M-113](claude-mistakes/2026-11.md) | 2026-11-08 | "First flight 1 didn't hit it", with cflib's close unchecked | communication | said-without-checking | working rule 1 |
| [M-112](claude-mistakes/2026-11.md) | 2026-11-08 | The level final descent's motor stop locks the drone | safety design | said-without-checking | Q-06 |
| [M-111](claude-mistakes/2026-11.md) | 2026-11-07 | "About 4.5 s" for the no-flow uncertainty, read from an upper bound | communication | reading-field-data | working rule 4 |
| [M-110](claude-mistakes/2026-11.md) | 2026-11-07 | Extra usage spent without a cost estimate or a usage check | process | how-I-work | none yet |
| [M-109](claude-mistakes/2026-11.md) | 2026-11-07 | Landing work hidden in take_snapshot, never decided | design | how-I-work | Q-34 |
| [M-108](claude-mistakes/2026-11.md) | 2026-11-06 | "About 8" parameter writes for "Charge", counted one per note | communication | said-without-checking | none yet |
| [M-107](claude-mistakes/2026-11.md) | 2026-11-06 | A pre-check rule that would end the game at a dark hiding spot | safety design | safety-judgment | Q-24 |
| [M-106](claude-mistakes/2026-11.md) | 2026-11-06 | A sound effect's number read from an out-of-date comment | communication | said-without-checking | working rule 2 |
| [M-105](claude-mistakes/2026-11.md) | 2026-11-06 | A hand-over order justified by a cflib call it doesn't match | safety design | said-without-checking | Q-02 |
| [M-104](claude-mistakes/2026-11.md) | 2026-11-06 | ADR-0041 amended twice without its status line saying so | process | records-ahead-of-code | Q-33 |
| [M-103](claude-mistakes/2026-11.md) | 2026-11-05 | The Crazyflie's weight in the glossary, with no source | environment | said-without-checking | Q-01 |
| [M-102](claude-mistakes/2026-11.md) | 2026-11-05 | A firmware shutdown at 3.0 V that the default build leaves out | safety design | said-without-checking | Q-03 |
| [M-101](claude-mistakes/2026-11.md) | 2026-11-05 | `kalman.varPX` called the position variance | communication | said-without-checking | Q-01 |
| [M-100](claude-mistakes/2026-11.md) | 2026-11-05 | "Touchdown never confirmed", read from a log line that wasn't there | testing | reading-field-data | `/debrief` |
| [M-099](claude-mistakes/2026-11.md) | 2026-11-05 | Explaining a finding with words the glossary doesn't have | communication | vocabulary | working rule 6 |
| [M-098](claude-mistakes/2026-11.md) | 2026-11-04 | A go/no-go rule of "the motion flag set in most samples" | communication | reading-field-data | `/debrief` |
| [M-097](claude-mistakes/2026-11.md) | 2026-11-04 | A Bench criterion of 0.5 s for a value that streams at 1 Hz | testing | reading-field-data | `/debrief` |
| [M-096](claude-mistakes/2026-11.md) | 2026-11-04 | The Flow deck's maximum shutter read as "too dark" | communication | reading-field-data | `/debrief` |
| [M-095](claude-mistakes/2026-11.md) | 2026-11-04 | "A red LED that keeps blinking means a failed self-test" | environment | said-without-checking | Q-01 |
| [M-094](claude-mistakes/2026-11.md) | 2026-11-04 | WinUSB for the Crazyradio, and "the README says WinUSB" | environment | said-without-checking | Q-01 |
| [M-093](claude-mistakes/2026-11.md) | 2026-11-04 | A battery connector named from memory | environment | said-without-checking | working rule 1 |
| [M-092](claude-mistakes/2026-11.md) | 2026-11-04 | ADR-0046 applied without searching for the old wording | process | records-ahead-of-code | Q-35 |
| [M-091](claude-mistakes/2026-11.md) | 2026-11-04 | A shortened log line that dropped the outcome | communication | message-misstates-outcome | Q-44 |
| [M-090](claude-mistakes/2026-11.md) | 2026-11-04 | Restoring a planted bug with `git checkout` discarded edits | testing | how-I-work | none yet |
| [M-089](claude-mistakes/2026-11.md) | 2026-11-04 | "No test enforces it" said without looking at the tests | communication | said-without-checking | none yet |
| [M-088](claude-mistakes/2026-11.md) | 2026-11-04 | "Can only be a clock bug", and a cost overstated | design | said-without-checking | none yet |
| [M-087](claude-mistakes/2026-11.md) | 2026-11-04 | "Isn't known to be flying", the opposite of the rule | communication | safety-judgment | Q-50, Q-51 |
| [M-086](claude-mistakes/2026-11.md) | 2026-11-04 | Comments that said more than their code | communication | records-ahead-of-code | working rule 3 |
| [M-085](claude-mistakes/2026-11.md) | 2026-11-04 | A time-limit message that read the telemetry again after the check | design | message-misstates-outcome | Q-26 |
| [M-084](claude-mistakes/2026-11.md) | 2026-11-04 | A take-over message that assumed the drone was flying | communication | message-misstates-outcome | Q-43 |
| [M-083](claude-mistakes/2026-11.md) | 2026-11-04 | A "known risk" that cflib's own guard rules out | recommendation | said-without-checking | Q-03 |
| [M-082](claude-mistakes/2026-11.md) | 2026-11-04 | Records that claimed more than the code or the source showed | communication | message-misstates-outcome | Q-52 |
| [M-081](claude-mistakes/2026-11.md) | 2026-11-04 | An ADR amendment without the documents and the test that follow from it | process | records-ahead-of-code | Q-36 |
| [M-080](claude-mistakes/2026-11.md) | 2026-11-04 | The battery placed under the board, from memory | environment | said-without-checking | none yet |
| [M-079](claude-mistakes/2026-11.md) | 2026-11-04 | A right understanding "corrected" | communication | how-I-work | working rule 7 |
| [M-078](claude-mistakes/2026-11.md) | 2026-11-04 | A commit rule that says "before" a review, read as "during" | process | how-I-work | working rule 7 |
| [M-077](claude-mistakes/2026-11.md) | 2026-11-03 | Crazyflie adapter code committed without `/project-review` | process | how-I-work | working rule 10 |
| [M-076](claude-mistakes/2026-11.md) | 2026-11-03 | Docstrings that a change left behind | communication | records-ahead-of-code | working rule 3 |
| [M-075](claude-mistakes/2026-11.md) | 2026-11-03 | An emergency stop that said "not delivered" when it may have been | communication | message-misstates-outcome | Q-43 |
| [M-074](claude-mistakes/2026-11.md) | 2026-11-03 | A once-per-streak log line whose streak never ended | design | leftover-state | Q-18 |
| [M-073](claude-mistakes/2026-11.md) | 2026-11-03 | A new connection that kept the last one's landing | safety design | leftover-state | Q-17 |
| [M-072](claude-mistakes/2026-11.md) | 2026-11-03 | Fitness functions with blind spots | testing | weak-test | Q-32 |
| [M-071](claude-mistakes/2026-11.md) | 2026-11-03 | Two constants that must agree, with no test between them | testing | weak-test | Q-47 |
| [M-070](claude-mistakes/2026-11.md) | 2026-11-03 | A taken-over flight given the take-off grace period | safety design | safety-judgment | none yet |
| [M-069](claude-mistakes/2026-11.md) | 2026-11-03 | An emergency stop that said "Sent." when nothing was | safety design | message-misstates-outcome | Q-52 |
| [M-068](claude-mistakes/2026-11.md) | 2026-11-03 | A rescue landing that exited 0 when the rescue failed | design | message-misstates-outcome | Q-52 |
| [M-067](claude-mistakes/2026-11.md) | 2026-11-03 | A mitigation in ADR-0044 that the code didn't provide | safety design | records-ahead-of-code | none yet |
| [M-066](claude-mistakes/2026-11.md) | 2026-11-03 | ADR-0043 described the old field-testing README wrongly | process | said-without-checking | working rule 2 |
| [M-065](claude-mistakes/2026-11.md) | 2026-11-03 | A test fake that streamed only once | testing | weak-test | Q-09 |
| [M-064](claude-mistakes/2026-11.md) | 2026-11-03 | New vocabulary in code names before proposing it | process | vocabulary | working rule 6 |
| [M-063](claude-mistakes/2026-11.md) | 2026-11-03 | "No landing command can work" on a NaN estimate | safety design | said-without-checking | Q-02 |
| [M-062](claude-mistakes/2026-11.md) | 2026-11-03 | An idea of mine credited to the AI | process | how-I-work | none yet |
| [M-061](claude-mistakes/2026-11.md) | 2026-11-02 | A work-log row raised without its total | process | how-I-work | none yet |
| [M-060](claude-mistakes/2026-11.md) | 2026-11-02 | A tick period quoted from memory | communication | said-without-checking | working rule 1 |
| [M-059](claude-mistakes/2026-11.md) | 2026-11-02 | A watchdog recommended that the backlog already ruled out | recommendation | recommendation | working rule 5 |
| [M-058](claude-mistakes/2026-11.md) | 2026-11-02 | A refusal that drops the drone it protects | safety design | safety-judgment | Q-21 |
| [M-057](claude-mistakes/2026-11.md) | 2026-11-02 | Manual arming called a barrier that doesn't rely on our code | safety design | safety-judgment | Q-12 |
| [M-056](claude-mistakes/2026-11.md) | 2026-11-02 | A pushed commit that doesn't pass its own tests | process | how-I-work | working rule 10 |
| [M-055](claude-mistakes/2026-11.md) | 2026-11-02 | A failsafe whose landing used the value that failed it | safety design | safety-judgment | Q-12 |
| [M-054](claude-mistakes/2026-11.md) | 2026-11-02 | Wording in the NaN change that missed the project's rules | communication | records-ahead-of-code | none yet |
| [M-053](claude-mistakes/2026-11.md) | 2026-11-02 | The gap between two lines, a fifth time | design | window-between-steps | Q-19 |
| [M-052](claude-mistakes/2026-11.md) | 2026-11-02 | A Windows call whose failure went unnoticed | environment | environment | Q-05 |
| [M-051](claude-mistakes/2026-11.md) | 2026-11-02 | A log message and a docstring narrower than the code | communication | message-misstates-outcome | Q-43 |
| [M-050](claude-mistakes/2026-11.md) | 2026-11-02 | A review skill whose steps clashed with the skill it runs | process | how-I-work | none yet |
| [M-049](claude-mistakes/2026-11.md) | 2026-11-02 | Follow-up commits pushed to a pull request already merged | process | how-I-work | none yet |
| [M-048](claude-mistakes/2026-11.md) | 2026-11-02 | "Nothing is scheduled" said without checking | environment | said-without-checking | none yet |
| [M-047](claude-mistakes/2026-11.md) | 2026-11-02 | Options offered that didn't fix the problem | recommendation | recommendation | working rule 5 |
| [M-046](claude-mistakes/2026-11.md) | 2026-11-01 | A safety gap deferred without checking the planned control that opens it | safety design | safety-judgment | Q-23 |
| [M-045](claude-mistakes/2026-11.md) | 2026-11-01 | A rename recommended without checking how the project already says it | recommendation | recommendation | working rule 5 |
| [M-044](claude-mistakes/2026-11.md) | 2026-11-01 | Code called dead without following every path to it | recommendation | recommendation | none yet |
| [M-043](claude-mistakes/2026-11.md) | 2026-11-01 | A parameter named with a glossary term that means something else | communication | vocabulary | Q-41 |
| [M-042](claude-mistakes/2026-11.md) | 2026-11-01 | Cloud setup advice from memory | environment | said-without-checking | none yet |
| [M-041](claude-mistakes/2026-11.md) | 2026-11-01 | Code reviews that skipped the review checklist | process | how-I-work | working rule 10 |
| [M-040](claude-mistakes/2026-11.md) | 2026-11-01 | The gap between two lines, a fourth time | design | window-between-steps | Q-19 |
| [M-039](claude-mistakes/2026-11.md) | 2026-11-01 | A tick that raised left no timing behind | design | window-between-steps | none yet |
| [M-038](claude-mistakes/2026-11.md) | 2026-11-01 | A cost from Linux in a comment, with no source | environment | environment | none yet |
| [M-037](claude-mistakes/2026-11.md) | 2026-11-01 | A gap described without reading the code that closes it | safety design | safety-judgment | Q-20 |
| [M-036](claude-mistakes/2026-11.md) | 2026-11-01 | A backlog item written and dropped without checking or measuring | recommendation | recommendation | working rule 5 |
| [M-035](claude-mistakes/2026-11.md) | 2026-11-01 | A key named where the code handles a signal | communication | vocabulary | Q-42 |
| [M-034](claude-mistakes/2026-11.md) | 2026-11-01 | A local named for when it was fetched, not what it holds | communication | vocabulary | none yet |
| [M-033](claude-mistakes/2026-11.md) | 2026-11-01 | A behavior's failure rule chosen without asking | design | how-I-work | Q-13 |
| [M-032](claude-mistakes/2026-10.md) | 2026-10-31 | A battery check that a NaN voltage would pass | safety design | safety-judgment | Q-14 |
| [M-031](claude-mistakes/2026-10.md) | 2026-10-31 | A glossary definition the code outgrew | process | vocabulary | Q-38 |
| [M-030](claude-mistakes/2026-10.md) | 2026-10-31 | A landing guard that trusted an old drone status | safety design | safety-judgment | Q-14 |
| [M-029](claude-mistakes/2026-10.md) | 2026-10-31 | A quiz instead of an answer | communication | how-I-work | none yet |
| [M-028](claude-mistakes/2026-10.md) | 2026-10-31 | Unclear docstrings that lean on terms not in the glossary | communication | vocabulary | Q-38 |
| [M-027](claude-mistakes/2026-10.md) | 2026-10-31 | Recommending against accepted ADRs for vague reasons | recommendation | recommendation | none yet |
| [M-026](claude-mistakes/2026-10.md) | 2026-10-31 | An option with no reason to choose it | recommendation | recommendation | none yet |
| [M-025](claude-mistakes/2026-10.md) | 2026-10-30 | A wait that a previous connection could satisfy | design | leftover-state | Q-16 |
| [M-024](claude-mistakes/2026-10.md) | 2026-10-30 | A reason copied from cflib's waits to a plain sleep | environment | said-without-checking | none yet |
| [M-023](claude-mistakes/2026-10.md) | 2026-10-30 | A safety pre-check that only passed with the mock adapter | design | weak-test | Q-09 |
| [M-022](claude-mistakes/2026-10.md) | 2026-10-30 | Rules stated in code that no fitness function checked | testing | weak-test | Q-32 |
| [M-021](claude-mistakes/2026-10.md) | 2026-10-30 | Two ADRs built on an unchecked firmware claim | safety design | said-without-checking | Q-01 |
| [M-020](claude-mistakes/2026-10.md) | 2026-10-30 | The same gap between two lines, again | design | window-between-steps | Q-19 |
| [M-019](claude-mistakes/2026-10.md) | 2026-10-30 | Edge cases in the connect time limits | design | window-between-steps | Q-25 |
| [M-018](claude-mistakes/2026-10.md) | 2026-10-29 | Cleanup gaps around connecting | design | window-between-steps | Q-19 |
| [M-017](claude-mistakes/2026-10.md) | 2026-10-29 | Windows details in the start-up code | environment | environment | Q-05 |
| [M-016](claude-mistakes/2026-10.md) | 2026-10-29 | Debug logging for every library, and a logger named `__main__` | design | environment | Q-31 |
| [M-015](claude-mistakes/2026-10.md) | 2026-10-29 | Tests that couldn't fail cleanly | testing | weak-test | Q-53 |
| [M-014](claude-mistakes/2026-10.md) | 2026-10-29 | Ctrl+C described two ways in one ADR | safety design | window-between-steps | Q-28 |
| [M-013](claude-mistakes/2026-10.md) | 2026-10-29 | Gaps at the edges of the tick loop | design | window-between-steps | Q-27 |
| [M-012](claude-mistakes/2026-10.md) | 2026-10-29 | Test fakes that hang instead of failing | testing | weak-test | Q-10 |
| [M-011](claude-mistakes/2026-10.md) | 2026-10-29 | An exception to an older ADR without marking it | process | records-ahead-of-code | Q-33 |
| [M-010](claude-mistakes/2026-10.md) | 2026-10-29 | A logging recommendation that ignored what was already known | recommendation | recommendation | none yet |
| [M-009](claude-mistakes/2026-10.md) | 2026-10-29 | Stretched UE analogies | communication | how-I-work | none yet |
| [M-008](claude-mistakes/2026-10.md) | 2026-10-29 | A stop control designed for a terminal, not for PyCharm | environment | environment | Q-30 |
| [M-007](claude-mistakes/2026-10.md) | 2026-10-29 | Only one command request per tick | design | said-without-checking | Q-32 |
| [M-006](claude-mistakes/2026-10.md) | 2026-10-29 | Holding back measurements because of an undecided item | recommendation | recommendation | none yet |
| [M-005](claude-mistakes/2026-10.md) | 2026-10-29 | A hang can't be detected | safety design | safety-judgment | Q-11 |
| [M-004](claude-mistakes/2026-10.md) | 2026-10-27 | Dates in the wrong time zone | environment | environment | none yet |
| [M-003](claude-mistakes/2026-10.md) | 2026-10-27 | Waiting for the next slot after an overrun | recommendation | recommendation | none yet |
| [M-002](claude-mistakes/2026-10.md) | 2026-10-24 | Trusting a cflib read that returns old data on a timeout | design | said-without-checking | Q-03 |
| [M-001](claude-mistakes/2026-10.md) | 2026-10-24 | A backup that fails together with what it backs up | safety design | safety-judgment | Q-12 |
<!-- end generated -->

---

## Mistakes I had to point out

### M-445, 2026-12-17: ADR-0121's build came with 44 tests, most of them pass-throughs and internals

- **What happened:** pull request #73's build of ADR-0121 listed 44 tests, one per event path, adapter, program and converter case. Joe called it far too many. Judged by his chapter 5 guide, "Choosing what to test" (contracts at boundaries, parametrized invariants, costly decisions; skip internals, pass-throughs and what's already caught), 11 were worth keeping, and bug planting cut one more as a duplicate.
- **Caught at:** Joe's reply to the test list, 2026-12-17.
- **Kind:** testing.
- **Pattern:** how-I-work.
- **Guard:** ADR-0108's test list goes to Joe before any test is written, with the guide's reason beside each test.
- **Takeaway:** test the contract once, parametrized over its cases, not each caller that passes it through.

### M-441, 2026-12-15: The fake drone divided by a move's duration without checking it

- **What happened:** pull request #59's fake drone (ADR-0118) found its place on a high-level move by dividing by the move's duration, with no check. Both adapters' `move_to` refuse a duration of 0 or less, but take-off and landing sends its own moves straight to the fake drone, so a tuning of 0 s for one of them would have raised in a tick. The guard was added in `2faac38`.
- **Caught at:** my questions on pull request #59, 2026-12-15.
- **Kind:** design.
- **Pattern:** weak-test.
- **Guard:** Q-60 and the coding style's "Patterns to avoid" line on a division by a value that can be 0.
- **Takeaway:** a division needs its divisor refused where it enters, as the adapters' `move_to` already did.

### M-440, 2026-12-15: The fake drone stayed inside the mock adapter's file, though the split tests pointed out

- **What happened:** pull request #59 built the fake drone as `_FakeDrone` inside `mock_adapter.py`. It has its own state that the mock reaches through a few calls, and it changes when the firmware model changes, two of ARCHITECTURE.md's "When to split a module" tests (ADR-0074). The split was asked for after the review and done in `4490897`.
- **Caught at:** my questions on pull request #59, 2026-12-15.
- **Kind:** design.
- **Pattern:** how-I-work.
- **Guard:** Q-61.
- **Takeaway:** each new class is checked against the split tests while it's built, not after.

### M-439, 2026-12-15: The fake drone had no glossary row

- **What happened:** pull request #59 named the fake drone in docstrings, ADR-0118 and the Mock adapter and Clock rows, but gave it no row of its own, against CLAUDE.md's rule to propose a term before using it. Q-38 asks about terms in new names and comments, but `/project-review` walks only "Fakes and the real drone" for `mock_adapter.py`, so Q-38 wasn't asked. The row was added in `3a5e03d`.
- **Caught at:** my questions on pull request #59, 2026-12-15.
- **Kind:** communication.
- **Pattern:** vocabulary.
- **Guard:** Q-38, which now asks about new objects too, and the review map, which now walks "Rules and records" for the mock adapter and the fake drone. The ladder's third step would be a mechanism; none is cheap for a term the code doesn't name, so the question stays.
- **Takeaway:** a thing the docs talk about by name needs its own row, even when it's only a part.

### M-428, 2026-12-13: Local names that said how a value was got, against the Names rule

- **What happened:** pull request #46's code (`cb7ade4`) named local variables `found`, `o`, `stale`, `down`, `shared`, `part`, `wrapper` and others, though `coding-style.md`'s Names rule (since 2026-10-18) says to name things after what they hold, "not `found` or `result`", local variables too. Q-58 asks the same, and #46's project review didn't catch it. I commented on `failsafe_test.py:40`; 30 names in #46's code were renamed.
- **Caught at:** my code review of pull request #46.
- **Kind:** communication.
- **Pattern:** vocabulary.
- **Guard:** Q-58 (M-329). The second entry for it; the ladder's second step would be a test, and I chose none (2026-12-13), so the question stays.
- **Takeaway:** a review question alone didn't hold; a name check needs reading each new name, not the diff as a whole.

### M-427, 2026-12-13: A verb table grouped names by first word, so a verb used as a noun passed as a domain verb

- **What happened:** for the Names rule, Claude listed the `src/` functions whose first word wasn't a listed verb, counted by that word with two examples each, and I approved the words as domain verbs. `hover` passed because `hover()` exists, though in `_hover_take_off_height_range` it names the hover test. The two-example cut hid `move_duration` and `take_off_log_description`, and context managers and decorators fell out of every list.
- **Caught at:** my question before the project review, the same work session.
- **Kind:** process.
- **Pattern:** how-I-work.
- **Guard:** when checking names against a rule, read each name, not a count by first word, and list every name the rule covers.
- **Takeaway:** not a code-review takeaway, so no step on the escalation ladder.

### M-425, 2026-12-13: Applied 205 renames I hadn't seen, after my answer left the names open

- **What happened:** for #199, Claude asked which verbs getters take. I answered "look at UE style guide", and Claude read that as leave to pick the verbs itself: it chose new verbs for 205 functions and applied them (about 1,700 edits in 72 files) without showing the revised list, though the next-up brief said to list the renames for me first. I stopped it; the tree was restored from a backup.
- **Caught at:** my message during the run, the same work session.
- **Kind:** process.
- **Pattern:** how-I-work.
- **Guard:** none new: CLAUDE.md's roles already say to wait for my choice. An answer that points to a source settles the rule, not the names.
- **Takeaway:** the result of a decision goes back for approval before any edit. Not a code-review takeaway, so no step on the escalation ladder.

### M-424, 2026-12-13: Rule text introduced as "Following the UE guide" went beyond the guide

- **What happened:** Claude quoted the UE guide's naming rule, then proposed coding-style text under "Following the UE guide" that gave getters "a stronger verb where one fits" (`convert_`, `format_`, `find_`). The guide asks for a strong verb only for procedures; a function that returns a value should describe that value. Names such as `format_yes_or_no` and `convert_mv_to_battery_voltage` described the effect instead. I asked whether that was what the guide supports.
- **Caught at:** my question, the same work session.
- **Kind:** recommendation.
- **Pattern:** recommendation.
- **Guard:** none new: what a source says and what Claude adds are labeled apart, and an addition needs a reason and my OK.
- **Takeaway:** not a code-review takeaway, so no step on the escalation ladder.

### M-418, 2026-12-11: A choice dialog asked me to approve two glossary rows it didn't show

- **What happened:** deciding ADR-0116, Claude wrote the proposed *Override range* and *Tuning override* rows in its message, then asked "Add the two glossary rows as written?" in a choice dialog with only "Yes, as written" and "Change them". The dialog hides the text before it, so I was asked to approve rows I couldn't see. The tool's own instructions say each question must stand on its own.
- **Caught at:** my answer to the dialog, the same work session.
- **Kind:** communication.
- **Pattern:** how-I-work.
- **Guard:** working rule 12, widened from code to any text a question asks about (my call, 2026-12-11).
- **Takeaway:** a choice dialog is read alone; whatever it asks about goes inside it. Not a code-review takeaway, so no step on the escalation ladder.

### M-403, 2026-12-08: A planted wait with no end hung the test run, and stopping it left the plant in `adapter.py`

- **What happened:** to show #132's answer, Claude's script planted a wait with no end in `_wait_until` (no lost-link check, no time limit) and ran all of `test_adapter_connect.py` against it, with no timeout. Tests whose clock isn't bounded (the plain streaming sim clock, or real time) waited forever, so I had to ask whether it was hanging. Stopping it killed the script before its restore step, which left the plant in `adapter.py` and the connect tests' old `AssertionError` line in place. Both were found by `git diff` and restored, and the whole suite passed again.
- **Kind:** testing.
- **Pattern:** how-I-work.
- **Guard:** a plant script runs pytest with `subprocess.run(timeout=...)` and restores the files from the parent process, and after any stopped plant run, `git diff` looks for a plant left behind. The coding style already says a planted bug's test must not hang.
- **Takeaway:** a plant that takes away a wait's end can hang every test whose clock has no bound: run it only against the tests whose clock fails them, under a timeout. Not a code-review takeaway, so no step on the escalation ladder.

### M-401, 2026-12-08: Two backlog rows for the same yes-or-no renames

- **What happened:** when the naming rule widened to variables and parameters on 2026-12-03, Claude added #179 instead of widening #100, so the two had different due points.
- **Kind:** process.
- **Pattern:** how-I-work.
- **Guard:** working rule 5 (search the backlog for the topic), which applies to adding a row too.
- **Takeaway:** before adding a backlog row, search for one on the same topic and widen it.

### M-398, 2026-12-08: A choice dialog asked how the limit helper tells a time limit apart, with no code, and named a test file that didn't exist

- **What happened:** building ADR-0113, Claude's choice dialog asked "how should the limit helper tell a time limit from any other limit" with three options in prose and no calls to compare, and the test list named `tests/test_limit_test_helpers.py`, a file it only proposed, without saying so. Joe asked whether that file existed and didn't follow the question. The second try showed the three options as calls and was answered.
- **Caught at:** Joe's answer to the dialog, the same work session.
- **Kind:** communication.
- **Pattern:** how-I-work.
- **Guard:** working rule 12 (a choice dialog about code shows each option's code in its preview, and says when a name doesn't exist yet).
- **Takeaway:** second after M-370 (a dialog about names with no code), so the escalation ladder's second step: a template line, not only a question.

### M-396, 2026-12-08: Planning the limit helper took about 27 steps, a third of them checks nobody asked for

- **What happened:** asked whether the helper's plan had been revised and to start planning it, Claude made about 27 tool calls: separate searches where the `/decide` skill says to batch them into one, and checks Joe hadn't asked for (planting a bug in the rescue landing, running the whole suite twice, the tour tests' failures, fetching the git history to date a test). Then it wrote the options in full and again in the dialog. Joe: about 2% of the plan's usage for one or two simple questions.
- **Caught at:** Joe's answer to the decision dialog, before any record was written.
- **Kind:** process.
- **Pattern:** how-I-work.
- **Guard:** answer what was asked in one or two batched calls; ask before an extra check, with its rough step count; options once, in the dialog.
- **Takeaway:** each step re-reads the whole context, so the number of steps is the cost, not the size of each.

### M-385, 2026-12-07: Passed on a review finding that misread the coding style's query rule, marked confirmed

- **What happened:** ADR-0111's project review reported that `Streak.starts()` breaks the coding style's "a function that changes state says so in its name", marked it confirmed, and offered to record an exception. The rule is about queries, functions worded as a question; `starts` names the state change and isn't one. The `/code-review` finding was passed on without reading the rule plainly.
- **Caught at:** Joe's answer to the rename question, before any change.
- **Kind:** communication.
- **Pattern:** said-without-checking.
- **Guard:** working rule 7; the project review's step 8 now reads a finding that cites a rule against the rule's plain words before marking it verified.
- **Takeaway:** applies to reviews. The pattern is past its third entry, so its step on the escalation ladder is the line in `/project-review`'s step 8.

### M-371, 2026-12-06: Wrote an ADR for a change in the plan's order, against the 2026-12-04 rule

- **What happened:** applying `drafts/milestone-move.md`, Claude wrote ADR-0108 for moving the simulator and replay tests out of *Airworthy*. The next-up brief it had just read says moving work between milestones needs no ADR (Joe, 2026-12-04, for C8). Joe asked why a change in priorities needed an ADR; the ADR was removed.
- **Caught at:** Joe's question, the same work session.
- **Kind:** process.
- **Pattern:** how-I-work.
- **Guard:** working rule 7 (read the records plainly before acting).
- **Takeaway:** a draft from another work session gets checked against the records before it's applied, not copied as written.

### M-370, 2026-12-06: A choice dialog asked about new test names with no code to show them

- **What happened:** at the end of moving two test files onto the shared fake (#158), Claude's choice dialog listed the fake's and the helpers' new names (`send`, `mark_calls`, `calls_since_mark` and others) and asked whether to keep them, with no code. Joe said he had no idea what it meant. The second try showed before-and-after code but didn't say where it runs, and Joe asked.
- **Caught at:** Joe's answers to the dialog, the same work session.
- **Kind:** communication.
- **Pattern:** how-I-work.
- **Guard:** working rule 12, added after M-398 repeated it.
- **Takeaway:** a question about code names the file and test it's in and quotes those lines, as the explain-back rule asks.

### M-369, 2026-12-06: Recommended keeping a test case that catches no planted bug, against ADR-0097

- **What happened:** the hover test's "without a position estimate" case caught no planted bug the other case missed. Claude recommended keeping it, because it "still runs the climb's no-estimate handover", though the test checks only the calls after the climb. ADR-0097 says such a case goes.
- **Caught at:** Joe asked why, in the choice dialog, the same work session. The case is dropped.
- **Kind:** recommendation.
- **Pattern:** recommendation.
- **Guard:** none yet.
- **Takeaway:** before recommending to keep a test, check its plant results against ADR-0097; running code isn't testing it.

### M-355, 2026-12-06: The landing at disconnect's docstring said it finishes a take-off

- **What happened:** `_land_and_wait_for_touchdown`'s docstring, rewritten for ADR-0104, began "Land, or finish a take-off or landing under way". It never finishes a take-off: `land()` during the initial climb starts the final descent, and after the hand-over it starts the landing approach. The name didn't say it's the backup for a tick loop that ended with the drone airborne either. Sonnet, asked to explain it, got it wrong at least once. Renamed `_land_at_disconnect`, with a docstring that says it cuts a take-off short, and a glossary row, *Landing at disconnect*.
- **Caught at:** Joe's review of pull request #35, 2026-12-06.
- **Kind:** communication.
- **Pattern:** records-ahead-of-code.
- **Guard:** none cheap; Q-34 asks whether each function does only what its name and its ADR say.
- **Takeaway:** each verb in a docstring ("finish", "update") is checked against every branch the code takes.

### M-342, 2026-12-05: The tour said a flight ends "in a landing or a motor stop"

- **What happened:** chapter 1's section 8 (`67b24e5`) said every flying path ends "in a landing or a motor stop", as if stopping the motors were a second way to end a flight, which would drop the drone. The motor stop is the last step of a landing. Fixed in `1410a59`.
- **Caught at:** Joe's question about the published sentence: when do we stop the motors of a flying drone?
- **Kind:** communication.
- **Pattern:** message-misstates-outcome.
- **Guard:** none yet.
- **Takeaway:** a list joined by "or" reads as alternatives, so a step of one outcome isn't listed beside it.

### M-336, 2026-12-04: The tour's "bring back" wording implied failures that had happened

- **What happened:** drafting why chapter 1's lost-link test matters, Claude wrote that without it a change to `connect()` "could bring back any of three failures", one of them a drone dropped from the air. None had happened.
- **Caught at:** Joe read the draft: it made it sound as if Joe had dropped a drone before. Reworded before any commit.
- **Kind:** communication.
- **Pattern:** said-without-checking.
- **Guard:** none yet.
- **Takeaway:** "bring back" and "again" claim a history, so write them only for a failure that happened.

### M-329, 2026-12-03: The drone status's local variables were named `bitfield`, after their type

- **What happened:** splitting `connect()`'s status step (`49a72a9`, M-313) named the value `_wait_for_drone_status` returns `bitfield`, which says how it's stored, not what it holds: against "Name things after what they hold", in the coding style since 2026-10-18. `_log_whether_the_drone_arms_itself` and `LogBlocks._on_state` had the same name since 2026-11-03. Fixed: `_wait_for_drone_status` returns a `DroneStatus`, held in `drone_status`; the raw value is `status_flags` everywhere, in `latest_status_flags` and `drone_status_from_flags` too.
- **Caught at:** Joe's review of pull request #32 (`adapter.py` 175).
- **Kind:** communication.
- **Pattern:** vocabulary.
- **Guard:** Q-58.
- **Takeaway:** no lint can tell a type's name from a name for what a value holds, so the step is a review question: Q-58.

### M-314, 2026-12-03: Take-off and landing's tick updates read the clock though they have the tick's snapshot

- **What happened:** `_update_initial_climb` and `_update_landing` take the tick's snapshot but read "now" from `clock.now()`, so one tick's decisions can see two times. They came with `9deb5a4` (2026-11-07, 14:54); the coding-style rule "Code that has a snapshot takes 'now' from `snapshot.time`" came 46 minutes later in `ddd1c3b`, with no search for code that already broke it. Stage 4 of the adapter split (ADR-0093) moved both functions as they were, and no review question asks where a function's time comes from. Still unfixed: the snapshot revision (backlog #177) decides how.
- **Caught at:** Joe's review of pull request #31 (`take_off_and_landing.py` 285).
- **Kind:** design.
- **Pattern:** records-ahead-of-code.
- **Guard:** none yet. The snapshot revision proposes a fitness function: take-off and landing imports no clock.
- **Takeaway:** records-ahead-of-code is past its third entry, so the step is a mechanism: the revision's fitness function. A new coding-style rule also gets a search for the code that already breaks it, in the same change.

### M-313, 2026-12-03: `_settle_whether_the_drone_is_flying` did three jobs under one name

- **What happened:** the adapter's `_settle_whether_the_drone_is_flying` took over the flight, refused a drone whose status said flying, and reset the estimate, against "A function does what its name says, and nothing else". Backlog #30 had noted the estimate reset on 2026-11-03, but as a rename to do later rather than a split. Split on 2026-12-03 into `_take_over_the_flight`, `_raise_if_flying` and `_reset_the_estimate_at_connect`.
- **Caught at:** Joe's review of pull request #31 (`adapter.py` 181).
- **Kind:** design.
- **Pattern:** records-ahead-of-code.
- **Guard:** Q-34.
- **Takeaway:** Q-34 already asks it; the miss was parking a known second job as a rename. A function found doing more than its name says is split in that change, or gets a backlog row that says split. No cheap mechanism, so the question stays.

### M-312, 2026-12-03: `FIRST_TELEMETRY_TIME_LIMIT`'s name and docstring covered one of its two uses

- **What happened:** the constant limits both of `connect()`'s telemetry waits, for the first drone status (ADR-0038) and then for every value (ADR-0031), but its name and docstring described only the second: the status wait reused it without its wording changing. Fixed: the docstring names both waits, and the constant is now `TELEMETRY_WAIT_TIME_LIMIT`.
- **Caught at:** Joe's review of pull request #31 (`adapter.py` 526).
- **Kind:** communication.
- **Pattern:** records-ahead-of-code.
- **Guard:** Q-35.
- **Takeaway:** records-ahead-of-code is past its third entry; Q-35's search for old wording covers a constant that gains a use, too.

### M-437, 2026-12-02: A tour mock-up paired `take_snapshot()` with `log.add_config()`, as if one called the other

- **What happened:** Chapter 1's "seam" mock-up drew three of this project's calls above the adapter and the cflib call each becomes below it. The third pair put `drone.take_snapshot(dt)` over `log.add_config(…)` with an arrow between them. `take_snapshot()` makes no cflib call: it copies the telemetry buffer, which cflib fills by calling the adapter's log callbacks (registered on `log_config.data_received_cb`) on its receive thread, and `log.add_config()` runs once, at connect. Joe asked what the call did and whether the pairing was right. Fixed before commit: the pair shows `log_config.data_received_cb`, with a line saying no call goes down.
- **Caught at:** Joe's choice dialog on the mock-ups.
- **Kind:** communication.
- **Pattern:** said-without-checking.
- **Guard:** working rule 1: a fact about the code is read in the source first, or said to be unchecked.
- **Takeaway:** not a code-review takeaway, so no step on the escalation ladder.

### M-311, 2026-12-02: The battery's log variable name written twice

- **What happened:** `log_blocks.py` wrote `"pm.vbat"` both in the battery block's variable list and in its callback, while every other log variable has a private constant: against "One source for every value". Fixed: `_BATTERY_VARIABLE`.
- **Caught at:** Joe's review of pull request #31 (`log_blocks.py` 180).
- **Kind:** design.
- **Pattern:** records-ahead-of-code.
- **Guard:** Q-47.
- **Takeaway:** records-ahead-of-code is past its third entry; no cheap mechanism finds a repeated string, so Q-47 stays.

---

## Mistakes Claude caught itself

### M-448, 2026-12-18: Said removing the duration math's halving fallback changes no move's duration

- **What happened:** in the code review of pull request #74's duration math, asked whether the halving fallback could go, the answer said removing it changed no move's duration in 20,000 tries. Those tries had few moves where the drone flies at the target too fast to stop. For those, Newton's method alone stops early and picks a duration up to about 22% too long. Corrected to Joe the same day; the fallback stays, with a test move that needs it.
- **Caught at:** timing Newton's method alone against halving alone, 2026-12-18.
- **Kind:** recommendation.
- **Pattern:** said-without-checking.
- **Guard:** the move "too fast to stop, so it passes and comes back" in `tests/safety/test_move_envelope.py`, which fails without the fallback.
- **Takeaway:** not a code-review takeaway, so no step on the escalation ladder.

### M-447, 2026-12-18: A commit went out holding only a deleted golden file, and failed continuous integration

- **What happened:** pushing ADR-0121's build to pull request #73, a failed `git rev-parse` ended a command chain before `git add -A`, so commit `76b16f7` held only the version 2 golden file's deletion (staged earlier) under a message describing the whole build. It was pushed and failed continuous integration. `a86dd86` added the rest, and continuous integration passed. The branch is shared, so `76b16f7` stays as it is.
- **Caught at:** continuous integration on `76b16f7`, 2026-12-18.
- **Kind:** process.
- **Pattern:** said-without-checking.
- **Guard:** CLAUDE.md rule 10: check `git show --stat` on the commit before pushing it.
- **Takeaway:** not a code-review takeaway, so no step on the escalation ladder.

### M-446, 2026-12-17: ADR-0121's tests were written before Joe approved the test list

- **What happened:** building ADR-0121 for pull request #73, the tests were written along with the code, and the list went to Joe afterwards. ADR-0108 has him approve the list first. Reported with the list; the tests were then rewritten to the list he approved.
- **Caught at:** writing the test list for Joe, 2026-12-17.
- **Kind:** process.
- **Pattern:** how-I-work.
- **Guard:** ADR-0108: the test list, then Joe's yes, then the tests.
- **Takeaway:** not a code-review takeaway, so no step on the escalation ladder.

### M-444, 2026-12-17: The testing guideline's project review called the unplug probe a bench test, not a field test

- **What happened:** the project review of pull request #76 said the guideline's unplugged-radio example came from a bench test, not a field test, and suggested relabeling its column. The glossary lists Bench as a field test, and the unplug probe was Airworthy 1's Bench test. Joe approved the fix on that claim; it wasn't made.
- **Caught at:** checking ADR-0119 and the test log before making the fix.
- **Kind:** communication.
- **Pattern:** said-without-checking.
- **Guard:** working rule 6: before naming something, check the glossary.
- **Takeaway:** not a code-review takeaway, so no step on the escalation ladder.

### M-443, 2026-12-17: The testing guideline credited ADR-0076 for the sim clock

- **What happened:** pull request #76's `docs/choosing-what-to-test.md` said "The sim clock exists for this (ADR-0076)". ADR-0009 made the sim clock; ADR-0076 put the program tests on it. It also quoted the sim time limit's 120 s, against Q-46.
- **Caught at:** the project review of pull request #76.
- **Kind:** communication.
- **Pattern:** said-without-checking.
- **Guard:** working rule 2: before quoting an ADR, read it, not its title; Q-46 for the value.
- **Takeaway:** not a code-review takeaway, so no step on the escalation ladder.

### M-442, 2026-12-17: The testing guideline used "contract test" and "invariant" with no glossary rows

- **What happened:** pull request #76's `docs/choosing-what-to-test.md` used both terms in a project sense without proposing rows, against CLAUDE.md's rule to propose a term before using it. The review's own fix then named "costly decision" as a kind, and Joe asked for it to be defined too.
- **Caught at:** the project review of pull request #76 (Q-38); the third term by Joe's question.
- **Kind:** communication.
- **Pattern:** vocabulary.
- **Guard:** Q-38. No mechanism is cheap for terms in a doc, so the question stays.
- **Takeaway:** a new doc's terms get the same glossary check as code's.

### M-438, 2026-12-14: The proposed ADR-0118 said a relative move starts from the target of a move under way

- **What happened:** ADR-0118's proposal said the firmware starts a relative `go_to` "from the target of a move under way". `docs/verified-facts.md` says it starts from the move's setpoint now, where the move has got to. Found while building the fake drone, before Joe relied on it; the accepted ADR says where the move has got to, which the straight line gives as the drone's position.
- **Caught at:** building the fake drone's `go_to_relative` against the facts register.
- **Kind:** communication.
- **Pattern:** said-without-checking.
- **Guard:** working rule 1: a fact about the firmware is checked in the facts register first, or said to be unchecked.
- **Takeaway:** not a code-review takeaway, so no step on the escalation ladder.

### M-434, 2026-12-14: A choice dialog miscounted the plants and offered "notes" without saying where

- **What happened:** #190's first question said six plants pass every test and then "eight plants in all" (it is eight), and its options and the hang question offered "notes" whose place only the third question named. Joe asked what notes, and where.
- **Caught at:** re-reading the dialog after Joe asked.
- **Kind:** communication.
- **Pattern:** message-misstates-outcome.
- **Guard:** working rule 12: an option shows the exact text it would write, and where.
- **Takeaway:** count a list from the list before writing its number, and keep a dialog's questions independent.

### M-433, 2026-12-14: The plant script reported three caught plants as not caught

- **What happened:** `drafts/190/plants.py` matched failed tests with `\S+`, so a parametrized test whose id holds a space (`[at the limit]`) didn't count, and plants 164 and 167 read "exit 1" with no failed test. Its 90 s run limit called plant 180 a hang, though the run fails 10 tests after about two minutes (the stuck test steps release after 10 s). The next-up brief listed all three among the plants to judge.
- **Caught at:** rerunning each "exit" and "hang" plant by hand for #190.
- **Kind:** testing.
- **Pattern:** message-misstates-outcome.
- **Guard:** none yet.
- **Takeaway:** a plant's "exit" or "hang" outcome is rerun with its output shown before anyone judges it.

### M-432, 2026-12-14: The next-up brief called backlog #190 "ADR-0113's two untested spots"

- **What happened:** `docs/next-up.md` named #190 by ADR-0113's two spots, which Joe had already decided need no test. The row's open work is the longer list from ADR-0107's plants. Joe asked how important the row was.
- **Caught at:** reading row 190 and ADR-0113 to answer him.
- **Kind:** communication.
- **Pattern:** said-without-checking.
- **Guard:** working rule 2: read a row before summing it up.
- **Takeaway:** a brief's short name for a row says what is still open in it.

### M-431, 2026-12-14: A code move in the safety layer was recorded as docstrings and names

- **What happened:** commit `7a8bd17` moved the take-off's floor check from `_judge_take_off_estimate` into `judge`. Its message says "docstrings and names", and the review packet for pull request #54 says `safety_layer.py`'s docstrings were reworded, so the review had no reason to look at the move. The order of the checks is unchanged.
- **Caught at:** listing the renames and other code changes of the range, comparing its Python tokens without comments and docstrings.
- **Kind:** communication.
- **Pattern:** message-misstates-outcome.
- **Guard:** none yet.
- **Takeaway:** before a packet calls a file's change docstrings or renames, compare its code without them.

### M-430, 2026-12-13: The rename sweep left ADR bodies on old names, and a queue line said more than it meant

- **What happened:** after the 41 renames, Claude updated `ARCHITECTURE.md`, the ADR index and the facts register, but not the ADR bodies: six ADRs kept old function names, so ADR-0110's index row and its body disagreed. Claude also wrote in the review queue that the `_for`/`_of` forms and the "Returns ..." docstrings "are gone", meaning gone from the rule; the code keeps them.
- **Caught at:** `/code-review` in the project review, before the commit.
- **Kind:** communication.
- **Pattern:** records-ahead-of-code.
- **Guard:** Q-35: a rename's search covers the ADRs too.
- **Takeaway:** a record says what changed where (the rule or the code), not only that something is gone.

### M-429, 2026-12-13: Local renames chose names without checking the value's type and the names around it

- **What happened:** renaming pull request #46's local names, Claude named a `Stamped[float]` distance `down_reading` (the glossary's *Range reading* is another object, and the same value is `down_distance` a few lines on), renamed a comprehension's variable `reading` beside an outer `reading`, and called a step count `index`. The sweep looked only at local variables, so `TuningOverride.group` and `get_override_for(group: str)`, which hold a group's name, were missed.
- **Caught at:** the project review (`/code-review` and the fresh-context read), before the commit.
- **Kind:** communication.
- **Pattern:** vocabulary.
- **Guard:** Q-41 and Q-58. With M-428, Q-58's second step on the ladder is Joe's choice.
- **Takeaway:** a proposed name is checked against the value's type and the names in its scope, and a name sweep covers fields and parameters too.

### M-426, 2026-12-13: The next-up brief said the tests pass, with a "#46" that fails one

- **What happened:** the 2026-12-12 wrap-up wrote "Tests, pyright and ruff pass" in `docs/next-up.md`, and in the same brief wrote "comments on #46" twice for pull request #46. `test_every_work_dependency_names_a_backlog_row` reads a bare `#46` as backlog row 46, which doesn't exist, so the suite failed.
- **Caught at:** the full test run after #199's renames, 2026-12-13.
- **Kind:** process.
- **Pattern:** how-I-work.
- **Guard:** the work-dependency test, which caught it: run the tests after the last edit to a record, before saying they pass.
- **Takeaway:** not a code-review takeaway, so no step on the escalation ladder.

### M-423, 2026-12-12: The project review skipped the fresh-context read that tier 1 turns on

- **What happened:** ADR-0117's build is in `drone/crazyflie/`, review tier 1, where `/project-review` runs its fresh-context read by default. Claude left it out to save usage, without asking, and recorded only "No `fresh`: it wasn't run".
- **Caught at:** writing the review's hand-over, by Claude.
- **Kind:** process.
- **Pattern:** how-I-work.
- **Guard:** none new: the skill's argument list says it's on for tier 1; the queue's line for each review says whether it ran.
- **Takeaway:** a step a skill turns on by default runs, or the user is asked before it's dropped.

### M-422, 2026-12-12: The review queue named the wrong commit for the next-up brief's fix

- **What happened:** committing ADR-0117's review records, Claude marked all six findings "Fixed in `415e72c`", though the next-up brief's fix went into `9e69bec`, the records commit.
- **Caught at:** writing the review packet, by Claude; pull request #47's summary corrects it.
- **Kind:** process.
- **Pattern:** records-ahead-of-code.
- **Guard:** none cheap: the queue is emptied into the pull request, whose comments name the right commit.
- **Takeaway:** a finding's "fixed in" names the commit whose files hold the fix.

### M-421, 2026-12-12: ADR-0117's new wording needed the author's context

- **What happened:** building ADR-0117, Claude wrote a glossary row ending "A landing phase is one of the last two" after a four-item list, so read plainly it meant the final descent or none, and it disagreed with *Landing phase*. `_Phase`'s docstring said "or None between them", though None holds for the whole flight, and the new getter said "backup" for the glossary's "backup time".
- **Caught at:** the project review before the commit.
- **Kind:** communication.
- **Pattern:** vocabulary.
- **Guard:** REVIEW.md Q-38 and Q-40, which caught it.
- **Takeaway:** a glossary row names its values, never "the last two"; read it as someone who knows only the glossary.

### M-420, 2026-12-12: Backlog #180 missed the tour's excerpt of a method ADR-0117 removed

- **What happened:** ADR-0117 replaced `_update_landing()` with one update method per phase, and the tour's adapter page quotes `_update_landing()` at its pinned commit. Backlog #180, the list of what the tour's next pin move must catch up with, didn't get it.
- **Caught at:** the project review before the commit.
- **Kind:** process.
- **Pattern:** records-ahead-of-code.
- **Guard:** REVIEW.md Q-35, which caught it.
- **Takeaway:** when code the tour quotes is renamed or removed, #180 gets a line in the same change.

### M-419, 2026-12-12: The next-up brief said nothing was uncommitted while listing uncommitted work

- **What happened:** after building ADR-0117, Claude rewrote the brief's first "Next three" item to say the build was uncommitted, but left "Uncommitted: nothing", the 2026-12-09 date and a "Last commit" several commits old. Its "Last reviewed" also still named pull request #41, though the review log had #42's row.
- **Caught at:** the project review before the commit.
- **Kind:** process.
- **Pattern:** records-ahead-of-code.
- **Guard:** none cheap: the brief's own "Keep it current" rule, and `/wrap-up` rewrites the page.
- **Takeaway:** an edit to any line of the brief re-reads its header lines (date, last commit, uncommitted) in the same step.

### M-417, 2026-12-09: The hover program recorded the default take-off height, not the one it flew

- **What happened:** building ADR-0115's phase 1, Claude read the hover test's `take_off_height` from its constant, so a run with `--take-off-height 0.8` logged and recorded 0.5. The failsafe program's value of the same name was the height flown, and the ADR says what's logged is what flew.
- **Caught at:** the project review before the commit, with a mock run at 0.8 m.
- **Kind:** design.
- **Pattern:** message-misstates-outcome.
- **Guard:** `test_the_hover_program_records_the_take_off_height_it_flew`.
- **Takeaway:** a value a command-line option can change is logged from the run, never from its default.

### M-416, 2026-12-09: ADR-0115's tests could pass without checking what they claimed

- **What happened:** the new fitness function passed when its scanner read no files, and when an unlogged constant shared its name with another file's tuning value. The check that phase 2 changes no value compared numbers, so 43000 and 43000.0 were equal, though its docstring called it exact.
- **Caught at:** the project review before the commit, by planting each one.
- **Kind:** testing.
- **Pattern:** weak-test.
- **Guard:** REVIEW.md Q-32, which caught it; three new tests in `test_tuning_rules.py`, and the check compares JSON text.
- **Takeaway:** a new scanner gets a test that it reads a real file in the same change.

### M-415, 2026-12-09: A format change refused old recordings with an error that read like damage

- **What happened:** format version 2 added a header field, and the strict reader then refused version 1 recordings with "Expected the fields ...". Claude didn't follow an older file through the reader, though backlog #150 asks what to do with one.
- **Caught at:** the project review before the commit.
- **Kind:** design.
- **Pattern:** message-misstates-outcome.
- **Guard:** the older case of `test_a_recording_with_another_format_version_is_refused`.
- **Takeaway:** a format change includes reading a file of the version before it.

### M-414, 2026-12-09: ADR-0115's phase 1 broke written rules on wording, terms and log messages

- **What happened:** the glossary still said tuning values weren't built, `TuningGroup` had no term, temporary wording had no `TODO:`, docstrings said a program adds "its own behavior's" groups and that the tick loop connects the drone, and the console got lines of up to 526 characters.
- **Caught at:** the project review before the commit, half of it by the fresh-context read.
- **Kind:** communication.
- **Pattern:** vocabulary.
- **Guard:** REVIEW.md Q-38, Q-39, Q-44 and Q-46, which caught them; the start-up log test keeps the tuning values off the console.
- **Takeaway:** look at a real run's console before calling a logging change done.

### M-413, 2026-12-09: A choice dialog said the fitness function lists 33 facts; it lists 35

- **What happened:** the end-of-task dialog for ADR-0115's phase 1 gave the size of `FACTS` in `tests/architecture/test_tuning_rules.py` from memory as 33, before counting. The file has 35.
- **Caught at:** counting the entries for the review queue, the same step.
- **Kind:** communication.
- **Pattern:** said-without-checking.
- **Guard:** working rule 1.
- **Takeaway:** count before giving a count, even in a dialog.

### M-412, 2026-12-09: A choice dialog offered a `dict` of raw values across a module boundary

- **What happened:** settling how ADR-0115's tuning values reach start-up, Claude's recommended option showed them crossing from `programs/` into the recording as `type TuningValues = dict[str, dict[str, float | int]]`, and Joe picked it. `docs/coding-style.md` ("Module boundaries") says only project types cross a boundary, never a `dict` of raw values.
- **Caught at:** reading the coding style before writing the code, the same day; Joe then chose a frozen record, `TuningGroup`.
- **Kind:** recommendation.
- **Pattern:** recommendation.
- **Guard:** none built. A cheap mechanism would be the dataclass fitness function refusing a `dict` or `list` field in a record (Joe's call).
- **Takeaway:** read `docs/coding-style.md` before a choice dialog that shows code, not only before writing it.

### M-411, 2026-12-08: The close's time limit let a Ctrl+C in `connect()`'s cleanup leave the link to be closed twice

- **What happened:** building ADR-0114, Claude ran cflib's close through `run_with_time_limit`, whose wait lets KeyboardInterrupt through. In `connect()`'s cleanup the interrupt signal still raises one, so a Ctrl+C there skipped `close()`'s last line, `self._sync_crazyflie = None`, and `disconnect()` would close the same link again while the first close might still run. ADR-0114's Context said the signal is a stop request by then, true only in `disconnect()`, and no ADR said what an interrupted close leaves.
- **Caught at:** the project review of the build (max, 2026-12-08). Joe chose that a close counts as done however it ends: a `finally` now clears the link, and two tests cover both closes.
- **Kind:** design.
- **Pattern:** window-between-steps.
- **Guard:** REVIEW.md Q-19 and Q-28, which caught it; the two tests in `test_adapter_connect.py`.
- **Takeaway:** a call that gains a time limit can now raise KeyboardInterrupt where it couldn't before, so what follows it goes in a `finally`, and the ADR says what the caller does then. The pattern is past its third entry; its mechanism, a test that interrupts cleanup at every line, is backlog #186.

### M-410, 2026-12-08: ADR-0114 called the radio thread's join unchecked, with no backlog row

- **What happened:** ADR-0114's Context said the radio thread's join has no time limit and "whether it can hang isn't checked", but no backlog row tracked the question, though closing only the radio link, used while the drone may be flying, makes the same join.
- **Caught at:** the project review of the build; now backlog #193.
- **Kind:** process.
- **Pattern:** how-I-work.
- **Guard:** none cheap: `CLAUDE.md` already says a new open question goes to the backlog.
- **Takeaway:** an ADR line that says "isn't checked" gets a backlog row in the same step.

### M-409, 2026-12-08: ADR-0114's records had a wrong source range, two facts left out and a line the same change made stale

- **What happened:** the facts register's new row cited `syncCrazyflie.py` 122-128 for `close_link()` (it's 123-129, as two other rows say) and called pyusb unchecked. The close's join of cflib's `incoming` thread, up to 1 s, which the 5 s rests on, had no row. Backlog #25 didn't list the close's limit, though ADR-0114 says it's measured there. ADR-0114's Never line named a test clock's `AssertionError`, which the same change replaced with `pytest.fail`.
- **Caught at:** the project review of the build (Q-01, Q-35, Q-49); all four are fixed.
- **Kind:** process.
- **Pattern:** said-without-checking.
- **Guard:** REVIEW.md Q-01, Q-35 and Q-49, which caught them.
- **Takeaway:** a number a limit rests on gets its own facts row, and a line range is copied from the source as it's read.

### M-408, 2026-12-08: The close's expected warning copied `CLOSE_TIME_LIMIT`'s 5 s

- **What happened:** the test's `ABANDONED_LINK_CLOSE_WARNING` spelled out "5 s", so measuring the limit (backlog #25) would fail the test for a correct change. It's now built from the constant.
- **Caught at:** the project review of the build (Q-47).
- **Kind:** testing.
- **Pattern:** weak-test.
- **Guard:** REVIEW.md Q-47, which caught it.
- **Takeaway:** an expected message builds its numbers from the constants it reports.

### M-407, 2026-12-08: Five terms in ADR-0114's build weren't in the glossary

- **What happened:** the build's comments, docstrings and warning used "abandoned", "the radio", "radio thread", "packet handler" and "a test clock", none of them glossary terms. The glossary now has *Abandoned call* (Joe's wording, 2026-12-09); the rest became Crazyradio, sim clock, or plainer wording.
- **Caught at:** the project review of the build (Q-38).
- **Kind:** communication.
- **Pattern:** vocabulary.
- **Guard:** REVIEW.md Q-38, which caught them.
- **Takeaway:** each new comment's nouns are checked against the glossary while it's written (working rule 6), not at review.

### M-406, 2026-12-08: Names and comments in ADR-0114's build said more or less than their code

- **What happened:** `what_to_check` was given a sentence with nothing to check; `CLOSE_TIME_LIMIT` read as every close's limit and `LINK_TIME_LIMIT` as the whole link's; `link_close_that_never_returns` returns, and a test named "nothing after it" checked one call. Comments pointed to cflib waits the reader can't see ("the same radio thread", the 2 s and 1 s), implied every close after a lost link hangs, and didn't say why `pytest.fail` gets past `except Exception`. Now `advice`, `CLOSE_LINK_TIME_LIMIT`, `OPEN_LINK_TIME_LIMIT`, `link_close_held_past_its_time_limit`, and reworded comments.
- **Caught at:** the project review's fresh-context read and Q-02.
- **Kind:** communication.
- **Pattern:** records-ahead-of-code.
- **Guard:** the fresh-context read (`/project-review` with `fresh`) and REVIEW.md Q-02, which caught them.
- **Takeaway:** before finishing, each new name and comment is read as someone who sees only its file and the glossary would read it.

### M-405, 2026-12-08: The plant left in `adapter.py` was undone with `git checkout`

- **What happened:** after the hung plant run, Claude restored `adapter.py` with `git checkout`, against M-196's guard. It checked first that the file's only uncommitted change was the plant, so nothing was lost, but the guard allows no exceptions.
- **Caught at:** reading M-196 while logging the hung plant run.
- **Kind:** process.
- **Pattern:** how-I-work.
- **Guard:** M-196's: undo a plant by reversing the edit or from a copy taken first, never with `git checkout` or `git restore`. A plant script writes that copy to a file before planting, so a stopped run still leaves one.
- **Takeaway:** a second slip on M-196's rule, after M-090. Not a code-review takeaway, so no step on the escalation ladder.

### M-404, 2026-12-08: ADR-0114's tests were written before Joe approved a test list

- **What happened:** building ADR-0114, Claude wrote three tests from the ADR's Consequences without first listing each test's name, the bug it catches and why, for Joe to cut, as the coding style's first test rule says (ADR-0108). The plants then showed the connect cleanup's test catches no bug alone.
- **Caught at:** reading the coding style's bug-planting rules before planting.
- **Kind:** testing.
- **Pattern:** how-I-work.
- **Guard:** `CLAUDE.md`'s "`docs/coding-style.md` before writing code", read before the first test too; an ADR's list of tests to build isn't the approved test list.
- **Takeaway:** the test list comes before the tests even when the ADR names them. Not a code-review takeaway, so no step on the escalation ladder.

### M-402, 2026-12-08: The next-up brief's uncommitted line cited backlog #163 after ADR-0114 removed it

- **What happened:** writing ADR-0114's records, I removed #163 from the backlog and in the same script wrote "backlog #163 decided" into the next-up brief's Uncommitted line, outside the Done-last section the check skips. The facts register's row on the close's race also still cited #163.
- **Caught at:** running the docs tests before reporting: `test_every_work_dependency_names_a_backlog_row` failed on #163; both places are fixed.
- **Kind:** process.
- **Pattern:** said-without-checking.
- **Guard:** `tests/docs/test_work_dependencies.py` (ADR-0091), which caught it.
- **Takeaway:** a row that leaves the backlog is searched for (`grep '#NNN'` over `docs/`) in the same step, the facts register included, which the check doesn't read.

### M-400, 2026-12-08: Backlog #123 stayed open after ADR-0110 answered it

- **What happened:** ADR-0110 made `fresh_down_distance` treat a NaN or infinite down range as missing, which was #123's own option, but the row stayed in the decision backlog.
- **Caught at:** reading the backlog to scope Airworthy; the row is now removed.
- **Kind:** process.
- **Pattern:** how-I-work.
- **Guard:** none cheap: `/decide` and `CLAUDE.md` already say a decided question leaves the backlog, but this one was decided by a review fix.
- **Takeaway:** a fix folded into an ADR also closes any backlog row about the same value.

### M-399, 2026-12-08: Both of ADR-0113's build commits carried another session's link in their trailer

- **What happened:** the two commits copied the `Claude-Session` trailer from `260c6a8`, the commit this session brought in from the session that wrote ADR-0113, instead of this session's own link from the attribution reminder.
- **Caught at:** reading the commits' log before pushing; the messages were fixed before the push.
- **Kind:** process.
- **Pattern:** said-without-checking.
- **Guard:** none needed: the commit trailers come from the session's attribution reminder, never from an earlier commit.
- **Takeaway:** a value that names this session comes from this session.

### M-397, 2026-12-08: The rescue landing's time-limit test checked 0.05 s past the limit, in the commit that moved another test to 0.01 s for that reason

- **What happened:** `a900cb6` (2026-11-22, #133 part 1) added an at-the-limit tick to `test_a_drone_that_keeps_reporting_flying_ends_it_after_the_time_limit` but kept its tick past the limit at `LANDING_TIME_LIMIT + 0.05`, in the same commit that moved row 14's to 0.01 s past so a limit 0.04 s too long is caught. With `> LANDING_TIME_LIMIT + 0.8 / 20` planted on 2026-12-08, the whole suite passed (the tour tests left out).
- **Caught at:** planning ADR-0113, 2026-12-08. Fixed the same day: the test takes its cases from `limit_cases_in_seconds` (ADR-0113's build).
- **Kind:** testing.
- **Pattern:** weak-test.
- **Guard:** ADR-0113's `limit_cases` (0.01 s past a time limit by default) and its sweep of safety code's time limits.
- **Takeaway:** applies to reviews. Third at a time limit after M-206 and M-217; ADR-0113 is the mechanism the escalation ladder asked for.

### M-395, 2026-12-07: M-386's fix ended the streaks at a take-off sent while already flying

- **What happened:** the take-off fix ended the hover and estimate-reset streaks whenever `take_off()` returned True, which includes a take-off while flying, so the reset warning could repeat within one flight. Now only a take-off that starts an initial climb ends them, with `test_a_take_off_while_flying_doesnt_end_the_streak_of_ignored_estimate_resets`.
- **Caught at:** the second project review of pull request #39's range; fixed before commit.
- **Kind:** design.
- **Pattern:** leftover-state.
- **Guard:** REVIEW.md Q-18; the new test.
- **Takeaway:** an event that ends a streak needs the same scope as the condition: a new flight, not any successful command.

### M-394, 2026-12-07: `FaultDrone`'s pass-through test checked the named call, not that it was the only one

- **What happened:** `assert_called_once_with` on the named method let a slip such as `disarm()` also calling `arm()` pass. The test now compares `mock_calls` with the one expected call.
- **Caught at:** the second project review of pull request #39's range; fixed before commit.
- **Kind:** testing.
- **Pattern:** weak-test.
- **Guard:** the stricter assertion, proven by planting a second call.
- **Takeaway:** a pass-through test asserts the whole call list, not one method's calls.

### M-393, 2026-12-07: `Streak.end()`'s docstring and the glossary's *Streak* left out the events that end a streak

- **What happened:** both said a streak ends when the condition doesn't hold, but `end()` is also called at a take-off and at each new crossing. Both reworded (glossary with Joe's OK).
- **Caught at:** the second project review of pull request #39's range; fixed before commit.
- **Kind:** communication.
- **Pattern:** said-without-checking.
- **Guard:** working rule 2; the project review's step 4.
- **Takeaway:** after adding a new caller of `end()`, re-read the definition it must still match.

### M-392, 2026-12-07: A comment said a command "goes through" where only the bad-flow check passed

- **What happened:** `is_ignored_while_crossing_the_bad_flow_zone` ended its streak with "this command goes through", but `hover()` can still ignore it on the floor. Now "not ignored for the bad-flow zone".
- **Caught at:** the second project review of pull request #39's range; fixed before commit.
- **Kind:** communication.
- **Pattern:** said-without-checking.
- **Guard:** the project review's step 4.
- **Takeaway:** a comment at a check says what that check decided, not the command's fate.

### M-391, 2026-12-07: ARCHITECTURE.md named today's importer list in prose

- **What happened:** rule 6 said "today the failsafe program", which goes stale when the Flow cut program joins the fitness function's list. Now "the programs the fitness function lists".
- **Caught at:** the second project review of pull request #39's range; fixed before commit.
- **Kind:** communication.
- **Pattern:** said-without-checking.
- **Guard:** coding style: point to the owner of a fact instead of copying it.
- **Takeaway:** a list a fitness function owns is named, not copied.

### M-390, 2026-12-07: ADR-0112 widened the commands exemption without amending ADR-0008's and ADR-0030's status lines

- **What happened:** both still said the exemption was one file. Each now says ADR-0112 widens it to `programs/faults/`.
- **Caught at:** the second project review of pull request #39's range; fixed before commit.
- **Kind:** process.
- **Pattern:** how-I-work.
- **Guard:** the `/decide` skill's step for amended ADRs' status lines.
- **Takeaway:** an ADR that widens another's exemption amends every ADR that states it.

### M-389, 2026-12-07: Relied on pytest skipping an empty parameter set without a facts register row

- **What happened:** the module-level check in `test_fault_drone.py` rests on pytest's `get_empty_parameterset_mark`; it was checked in source but not added to `docs/verified-facts.md`. Row added.
- **Caught at:** the second project review of pull request #39's range; fixed before commit.
- **Kind:** process.
- **Pattern:** said-without-checking.
- **Guard:** working rule 1.
- **Takeaway:** a fact checked in source is added to the register in the same change.

### M-388, 2026-12-07: The test list said no test reached `FaultDrone.take_snapshot`, then the build made one

- **What happened:** ADR-0112's test list kept a test that `take_snapshot` returns the wrapped drone's snapshot, since the forged low battery drone overrides `take_snapshot` and "no existing test reaches the base class's version". Building it, Claude had that drone call `super().take_snapshot()`, so 23 of its tests reach it. Joe dropped the test (ADR-0108).
- **Caught at:** the test's plant, by ADR-0108's duplicate check, before commit.
- **Kind:** testing.
- **Pattern:** said-without-checking.
- **Guard:** ADR-0108's plant and duplicate check.
- **Takeaway:** a test list's "no other test reaches it" depends on how the new code will be called: decide that before writing the list. Not a code-review takeaway, so no step on the escalation ladder.

### M-387, 2026-12-07: A Python edit script wrote Windows line endings into four records again

- **What happened:** recording ADR-0112, Claude's edit script used `read_text`/`write_text`, which on Windows write CRLF, in the backlog, the ADR index, the review queue and ADR-0041, against M-380's takeaway from the same day.
- **Caught at:** git's line-ending warnings on the next `git diff --stat`; turned back to LF with `sed` and checked with `git ls-files --eol`, before any commit.
- **Kind:** environment.
- **Pattern:** environment.
- **Guard:** working rule 11; `tests/test_line_endings.py` fails on CRLF in the working tree (2026-12-06).
- **Takeaway:** the fifth slip past this guard (M-256, M-278, M-368, M-375, M-380). A takeaway here doesn't reach the next edit script, since this log isn't read before writing one; Joe added working rule 11 to `CLAUDE.md`, which every work session reads (2026-12-07). Not a code-review takeaway, so no step on the escalation ladder.

### M-386, 2026-12-07: A take-off didn't end the ignored-estimate-reset streak, so a later flight's refusal went unlogged

- **What happened:** `reset_estimate()`'s once-per-streak warning ended its streak only when a reset went through. The hover streak also ends at each take-off; this one didn't, so a reset ignored just after a second take-off logged nothing when no reset went through between flights (ADR-0020's "never hide a failure"). Older code, from ADR-0054.
- **Caught at:** `/code-review` in ADR-0111's project review; fixed with `test_a_take_off_ends_the_streak_of_ignored_estimate_resets`, before commit.
- **Kind:** design.
- **Pattern:** leftover-state.
- **Guard:** REVIEW.md Q-18, which now names this entry; the new test.
- **Takeaway:** a streak whose condition comes back with each flight ends at each take-off. The pattern is past its third entry; no cheap mechanism finds a path that should end a streak, so Q-18 stays.

### M-384, 2026-12-07: The next-up brief said the review queue was empty after this session added ADR-0111's decisions

- **What happened:** the session that logged M-383 added ADR-0111's two decisions to the review queue and left the brief's "Review queue: empty" line, the same stale-status-line slip.
- **Caught at:** `/code-review` in ADR-0111's project review; fixed before commit.
- **Kind:** process.
- **Pattern:** how-I-work.
- **Guard:** the brief's "Keep it current" rule.
- **Takeaway:** a records step ends by re-reading the brief's status lines: last commit, uncommitted, the review queue. Not a code-review takeaway, so no step on the escalation ladder.

### M-383, 2026-12-07: The next-up brief kept a stale last commit and "nothing uncommitted", and named pull request #38 as a bare number

- **What happened:** the records for opening pull request #38 updated the brief's "In progress" and "Last reviewed" but left "Last commit" at `13ca247` and "Uncommitted: nothing" while three records files were uncommitted, and wrote "pull requests #37 and #38", which reads #38 as a backlog row.
- **Caught at:** the next work session: `tests/docs/test_work_dependencies.py` failed on the bare #38, and reading the diff showed the stale lines. Fixed before any commit.
- **Kind:** process.
- **Pattern:** how-I-work.
- **Guard:** the brief's "Keep it current" rule; `tests/docs/test_work_dependencies.py` for the bare number.
- **Takeaway:** a records edit to the brief also updates its "Last commit" and "Uncommitted" lines. Not a code-review takeaway, so no step on the escalation ladder.

### M-382, 2026-12-07: Recommended a `streak.py` in the Crazyflie adapter against ADR-0100's helpers-module rule

- **What happened:** the placement question for the `Streak` helper recommended a new `drone/crazyflie/streak.py`; ADR-0100 says a helper several modules need goes in a helpers module named for its job and ending in `helpers`. The ADR index wasn't searched before recommending.
- **Caught at:** reading ADR-0100 before writing ADR-0111, after Joe had chosen `log_helpers.py`.
- **Kind:** recommendation.
- **Pattern:** recommendation.
- **Guard:** working rule 5 (search the backlog and the ADR index before recommending).
- **Takeaway:** a new module's name is checked against ADR-0100 before it's offered. Not a code-review takeaway, so no step on the escalation ladder.

### M-381, 2026-12-07: Said the adapter hand-writes five once-per-streak flags, counting a counter the plan leaves alone

- **What happened:** told Joe the `Streak` helper would replace five flags, the 2026-11-13 draft's count, and listed `log_blocks.py`'s dropped-estimate warning; that one is `_dropped_state_count`, which the draft itself says to leave. Four flags remain.
- **Caught at:** reading `log_blocks.py` before the edit; corrected in the next message.
- **Kind:** communication.
- **Pattern:** said-without-checking.
- **Guard:** working rule 2 (read the code, not an old count of it).
- **Takeaway:** a count from an old draft is checked against the code before it's said. Not a code-review takeaway, so no step on the escalation ladder.

### M-380, 2026-12-07: A Python edit script wrote Windows line endings into eight files again

- **What happened:** the review fixes for ADR-0110 used `read_text`/`write_text`, which on Windows write CRLF, in six tracked files and the two new ones.
- **Caught at:** git's line-ending warnings on the next `git diff`; fixed with `sed` before the tests ran, and the later edits read and wrote bytes.
- **Kind:** environment.
- **Pattern:** environment.
- **Guard:** `tests/test_line_endings.py` fails on CRLF in the working tree (2026-12-06).
- **Takeaway:** the fourth slip past this guard (M-256, M-278, M-368, M-375): every edit script here reads and writes bytes. Not a code-review takeaway, so no step on the escalation ladder.

### M-379, 2026-12-07: The missing-value table's test used a term not in the glossary and named locals by their kind

- **What happened:** `MISSING_VALUE_TABLE`, its module docstring and both test names used *missing-value table* with no glossary row, and ADR-0110's glossary line didn't name it. `with_one_value_changed` named its locals `holder`, `stamped` and `changed`, and `row_id` its `detail`.
- **Caught at:** the project review of ADR-0110, before commit; Joe approved the glossary row and the locals were renamed.
- **Kind:** communication.
- **Pattern:** vocabulary.
- **Guard:** REVIEW.md Q-38 and Q-58, which now name this entry.
- **Takeaway:** a test that names a new mechanism proposes its glossary term with the ADR.

### M-378, 2026-12-07: The missing-value table's completeness test let a new value skip the not-finite case

- **What happened:** the completeness test required only a missing and a stale row for each value, though ADR-0110 said a new reading can't skip the question and the bugs it fixed (M-374) were all in the not-finite case.
- **Caught at:** the project review of ADR-0110, before commit; the test now requires a not-finite row unless `NO_NOT_FINITE_ROW` gives a reason, proven by a plant that drops the battery voltage's rows.
- **Kind:** testing.
- **Pattern:** weak-test.
- **Guard:** the completeness test itself (ADR-0110).
- **Takeaway:** a completeness check requires every case its ADR names, not only the ones that were easy to fill in.

### M-377, 2026-12-07: ADR-0110's failure lines didn't match its own table

- **What happened:** the Inputs line said a non-finite down range on the floor only refuses a take-off, but the pre-check fails and the flight ends. The Never line and "the same rule holds for every value" left out the stale previous battery voltage, which passes (ADR-0069), as the table's own row showed. `ARCHITECTURE.md` had the same overbroad Never line.
- **Caught at:** the project review of ADR-0110, before commit; corrected in ADR-0110 and `ARCHITECTURE.md` (Joe's OK).
- **Kind:** design.
- **Pattern:** records-ahead-of-code.
- **Guard:** REVIEW.md Q-24, which now names this entry.
- **Takeaway:** when a test lists the cases, an ADR's failure lines are read against it, row by row.

### M-376, 2026-12-07: The touchdown detector read a NaN down range as low, and +∞ made the final descent's time limit infinite

- **What happened:** `TouchdownDetector.observe()` tested `distance > TOUCHDOWN_DOWN_RANGE`, false for NaN, so a NaN started the touchdown hold and could stop the motors in the air; a +∞ distance made the final descent's time limit infinite. M-374 fixed the same comparison in the take-off rule's floor check that day without searching the other code that reads the down range. The real drone can't produce either value (whole millimeters); a mock or simulator running this code (#159) could.
- **Caught at:** the project review of ADR-0110, before commit; fixed under ADR-0110.
- **Kind:** safety design.
- **Pattern:** safety-judgment.
- **Guard:** `fresh_down_distance()` drops a non-finite distance for all the take-off and landing code, and `test_anything_but_a_fresh_distance_is_no_reading` has NaN and infinite cases (ADR-0110).
- **Takeaway:** a fix for a comparison that lets a non-finite value through searches every reader of that value for the same comparison. REVIEW.md Q-14 now names this entry.

### M-375, 2026-12-07: The plant script's restore wrote Windows line endings into two source files and a test file

- **What happened:** #182's plant script read and wrote each planted file with `read_text`/`write_text`, which on Windows write CRLF, so its restore left `snapshot.py` and `safety_layer.py` with Windows line endings; a one-off edit with `write_text` did the same to the new `tests/safety/test_missing_value_table.py`.
- **Caught at:** `git status` right after the plant run showed `snapshot.py` changed; fixed before anything was committed, and the script now reads and writes bytes.
- **Kind:** environment.
- **Pattern:** environment.
- **Guard:** `tests/test_line_endings.py` fails on CRLF in the working tree (2026-12-06).
- **Takeaway:** a script that restores a file writes back its bytes, not its text.

### M-374, 2026-12-07: Two safety checks let a value that isn't finite through as safe

- **What happened:** writing the missing-value table (#182) showed that the take-off rule's floor check read a NaN down range distance as the floor (`distance > limit` is false for NaN), the in-flight flow check passed a velocity uncertainty of −∞ (`not value < limit` is false for it), the take-off rule took +∞ as no flow and −∞ as flow, and the pre-check checked only the down range's age. `CLAUDE.md` and ADR-0030 say a value that isn't finite counts as missing. The Crazyflie adapter can't produce these values; the mock or a simulator can.
- **Caught at:** writing the missing-value table, before any flight relied on it; fixed under ADR-0110.
- **Kind:** safety design.
- **Pattern:** safety-judgment.
- **Guard:** the missing-value table, `tests/safety/test_missing_value_table.py` (ADR-0110).
- **Takeaway:** a comparison catches NaN only when false means unsafe, and none catches −∞ against an upper limit: check finiteness on its own line.

### M-373, 2026-12-07: A choice dialog said an option changed `CLAUDE.md`'s definition of done when it didn't

- **What happened:** asking where bug planting is required (test-rules work order), Claude's dialog said "one plant everywhere" changes `CLAUDE.md`'s definition of done. That line says new tests are "proven by bug planting (`docs/coding-style.md`)", which one plant still meets. Claude carried the work order's note, written for two other options, onto a new one without reading the line.
- **Caught at:** writing ADR-0108's consequences, before anything was committed; Joe was told in the next message.
- **Kind:** communication.
- **Pattern:** said-without-checking.
- **Guard:** working rule 2 (read a doc before quoting it).
- **Takeaway:** a cost written for one option is checked again before it's put on another.

### M-372, 2026-12-07: A commit went in with a docs test failing, its check piped through `tail`

- **What happened:** committing #158's next-up brief, Claude ran `pytest ... | tail -1 && git add ... && git commit`. The pipeline's exit code is `tail`'s, so the commit (`a1bef78`) ran although `tests/docs/test_work_dependencies.py` failed on a `#158` the brief still named.
- **Caught at:** the printed summary, right after; fixed in the next commit, before any push.
- **Kind:** process.
- **Pattern:** how-I-work.
- **Guard:** none yet.
- **Takeaway:** a command that commits only on green tests checks pytest's own exit code (`pytest -q; test $? -eq 0 && git commit`), never a piped one.

### M-368, 2026-12-06: A Python edit script wrote Windows line endings into a test file again

- **What happened:** moving `test_adapter_commands.py` onto the shared fake (#158), Claude's edit script saved it with `Path.write_text`, which on Windows writes CRLF.
- **Caught at:** `tests/test_line_endings.py`, in the full run before any commit, the same work session.
- **Kind:** environment.
- **Pattern:** environment.
- **Guard:** `tests/test_line_endings.py` fails on CRLF in the working tree (2026-12-06).
- **Takeaway:** the guard worked as built. An edit script writes bytes, or passes `newline="\n"`.

### M-367, 2026-12-06: A second work session wrote the next-up brief directly

- **What happened:** grading explain-backs while another work session was building #158, Claude edited `docs/next-up.md` itself instead of leaving the edit in `drafts/`, without checking for a second session. The two sets of edits met as `None. - **E44**`.
- **Caught at:** reading the diff before a commit, the same work session.
- **Kind:** process.
- **Pattern:** how-I-work.
- **Guard:** none yet.
- **Takeaway:** before writing a shared record, check for another live work session; uncommitted work this one didn't make is the sign.

### M-366, 2026-12-06: A review-queue line pointed at the wrong class's `sleep_until`

- **What happened:** recording #158's choices in `docs/review-queue.md`, Claude pointed the `ValueArrivesAtTheDeadlineClock` line at `test_adapter_connect.py:532`, the file's first `def sleep_until`, which is `BoundedSimClock`'s.
- **Caught at:** printing those lines in the next command, the same work session; corrected to the class's line before anything read it.
- **Kind:** process.
- **Pattern:** said-without-checking.
- **Guard:** none yet.
- **Takeaway:** a `file:line` in a record is checked by reading that line, not taken from the first search match.

### M-365, 2026-12-06: Test code with a `\n` escape sent through a Bash heredoc again, against M-256's guard

- **What happened:** adding ADR-0106's scanner tests to `tests/architecture/test_import_rules.py`, Claude sent them through a Python script in a Bash heredoc. The `"\n"` in two lines came out as a real line break, so the file didn't parse; a second try through `python -c` failed the same way. The Edit tool fixed both lines.
- **Caught at:** ruff, in the same step, before any test ran.
- **Kind:** environment.
- **Pattern:** environment.
- **Guard:** M-256's guard, unchanged: code that holds a backslash escape is written with the editor tools, never sent through a heredoc.
- **Takeaway:** the third slip past this guard (M-256, M-278), and the first that broke a file. Not a code-review takeaway, so no step on the escalation ladder.

### M-364, 2026-12-06: ADR-0106 put the fake beside "its only users" without searching the rest of `tests/`

- **What happened:** recommending ADR-0106's location, Claude said only the tests in `tests/drone/crazyflie/` use the fake, and counted the forwarding properties' users as 83 lines in 4 files. It had searched that folder alone, and not every file in it. `tests/drone/test_commands_need_a_snapshot.py` and `tests/safety/test_failsafe_with_the_crazyflie_adapter.py` use them with bare mocks too, and the connect tests on 22 lines: 104 lines in 7 files. Joe chose the folder on that claim, and a fixture in that folder's `conftest.py` can't reach the other two.
- **Caught at:** the fresh Opus pass on #158's options, the same work session, before any commit. Joe chose `tests/fake_cflib.py`, and ADR-0106 was corrected in place.
- **Kind:** recommendation.
- **Pattern:** said-without-checking.
- **Guard:** none yet.
- **Takeaway:** before saying where a name's users are, search the whole repository for it, not the folder the work starts in.

### M-363, 2026-12-06: Backlog #158's option B argued against with a cost it could fix, and the rewrite sized by file length

- **What happened:** giving the options for what #158's shared fake is built from, Claude recommended A and said B would change every stored transcript's text, leaving the sends unguarded during the rewrite. That holds only for connect's fake as it is: giving it the transcripts' parent mock is a small change inside B, which Claude didn't consider. Claude also called the rewrite "about 4,000 lines of tests", the length of the files it touches. A fresh pass counted 104 changed lines in 7 files under any option, and about 165 more in the connect tests under A.
- **Caught at:** explaining the transcript point again after Joe said he didn't follow it and that B looked easier, the same work session. Before any record or code, Claude withdrew both claims and asked a fresh Opus pass to check the options.
- **Kind:** recommendation.
- **Pattern:** recommendation.
- **Guard:** none yet.
- **Takeaway:** before writing an option's cost, ask whether a small change inside that option removes it, and size a change by the lines that change, not the files it touches.

### M-362, 2026-12-06: ADR-0105's new names and comments said more than their code

- **What happened:** building ADR-0105, Claude wrote:
  - a Commands comment saying every command but the emergency stop decides from the snapshot, though the buzzer commands and `disarm()` don't read it;
  - `NOT_COMMANDS` for a set that holds the emergency stop, which the glossary counts as a command;
  - `_time_since_the_latest_snapshot` for the time since the snapshot the latest update was given;
  - "a few milliseconds", which was never measured;
  - "handed over", the word of the glossary's Hand-over, for something else;
  - a seven-sentence docstring for `_land_at_disconnect`, against `CLAUDE.local.md`'s "a sentence or two".
- **Caught at:** the project review of ADR-0105 (`/project-review` high, `fresh`), most of them by its fresh-context read, before any commit. Fixed: reworded or renamed, and the climb setpoint's edge case moved to a comment on its line.
- **Kind:** communication.
- **Pattern:** vocabulary.
- **Guard:** the fresh-context read, and Q-38, Q-41 and Q-58.
- **Takeaway:** before the review, read each new name and docstring as someone who has only the code and the glossary.

### M-361, 2026-12-06: "Wait for touchdown" and "(proposed)" left after the rename and the glossary row

- **What happened:** after `_land_and_wait_for_touchdown` became `_land_at_disconnect`, the old name "wait for touchdown" stayed in ADR-0105's Decision, its index row and two test docstrings. ADR-0105 also still called the glossary row *Landing at disconnect* proposed after Joe approved it and it was added.
- **Caught at:** the project review of ADR-0105 (`/project-review` high, `fresh`), before any commit. Fixed: all five places.
- **Kind:** communication.
- **Pattern:** vocabulary.
- **Guard:** Q-35 caught it in the project review.
- **Takeaway:** after a rename, search the old name across `src/`, `tests/` and `docs/` before the review, not only the code.

### M-360, 2026-12-06: ADR-0105 said the landing at disconnect passes once a tick without reading its sleep

- **What happened:** ADR-0105, `timing/tick_rate.py` and ARCHITECTURE.md said the landing at disconnect passes at the tick rate, and its docstring said "every TOUCHDOWN_POLL_PERIOD". Its loop slept a full period after each pass's work (`sleep_until(now() + period)`). The tick loop sleeps to a fixed due time, so the passes came slower than ticks: 70 ms apart, not 50 ms, in a test whose passes take 20 ms of work.
- **Caught at:** the project review of ADR-0105 (`/project-review` high, `fresh`), before any commit. Joe chose to change the code: each pass now starts a tick's length after the previous one began.
- **Kind:** communication.
- **Pattern:** said-without-checking.
- **Guard:** `test_the_landing_at_disconnects_passes_start_a_tick_apart_however_long_each_takes` fails on the old sleep (2026-12-06).
- **Takeaway:** before a record says one loop does what another does, read both loops' sleeps side by side (working rule 2).

### M-359, 2026-12-06: `drone/first_snapshot.py` added without reading ARCHITECTURE.md's dependency rules

- **What happened:** building ADR-0105, Claude added `drone/first_snapshot.py` and imported it from the mock adapter, whose row in ARCHITECTURE.md's dependency table allows only "the same four rows, and `drone/crazyflie/bad_flow_zone.py`". `CLAUDE.md` says to read ARCHITECTURE.md before changing an import between packages. No fitness function checks that table, so the tests passed.
- **Caught at:** reading the table to move `TICK_RATE` into `timing/`, the same work session, before any commit. The new rows were proposed to Joe.
- **Kind:** design.
- **Pattern:** how-I-work.
- **Guard:** none yet.
- **Takeaway:** a new module, or a new import between modules, starts with ARCHITECTURE.md's tables in sections 2 and 4.

### M-358, 2026-12-06: Agreed to a test keeping `TOUCHDOWN_POLL_PERIOD` equal to a tick, against "One source for every value"

- **What happened:** recommending answers to Joe's review of pull request #35, Claude agreed to a test asserting `TOUCHDOWN_POLL_PERIOD` equals `1.0 / TICK_RATE`, and built it. `docs/coding-style.md` says a value that follows from another is never copied, "even with a test keeping the copy equal", and an import that would cross a module boundary is raised as a design decision instead.
- **Caught at:** reading `docs/coding-style.md` to add its "Patterns to avoid" section, the same work session, before any commit. Joe chose to move `TICK_RATE` to `timing/tick_rate.py`, so the adapter computes the period, and the test went (ADR-0105).
- **Kind:** recommendation.
- **Pattern:** recommendation.
- **Guard:** none yet.
- **Takeaway:** before agreeing to a review comment's fix, look in `docs/coding-style.md` and the ADRs for a rule about that kind of fix (working rule 5).

### M-357, 2026-12-06: ADR-0105 counted nine `raise_if_no_snapshot()` calls in the mock

- **What happened:** the count took in the method's own definition: the mock had eight calls. Claude said nine to Joe and wrote it in ADR-0105's Context.
- **Caught at:** writing up the build, against grep's line list, the same work session. ADR-0105 fixed.
- **Kind:** communication.
- **Pattern:** said-without-checking.
- **Guard:** none yet.
- **Takeaway:** count calls with a search that leaves out the definition.

### M-356, 2026-12-06: Python edits wrote Windows line endings again

- **What happened:** recording ADR-0105, Claude edited four docs with `Path.read_text` and `write_text`, which write CRLF on Windows (M-353's pattern).
- **Caught at:** git's warning "CRLF will be replaced by LF" on the same command, before any commit. Turned back to LF and checked with `git ls-files --eol`.
- **Kind:** environment.
- **Pattern:** environment.
- **Guard:** `tests/test_line_endings.py` fails on CRLF in the working tree (2026-12-06).
- **Takeaway:** write bytes, or `newline="
"`.

### M-354, 2026-12-05: ADR-0104's project review ran without its fresh-context read

- **What happened:** Claude ran `/project-review high` on ADR-0104's build, which touches tier-1 paths (`safety/`, `drone/crazyflie/`, `snapshot.py`), without step 7's fresh-context read, which the skill turns on for tier 1.
- **Caught at:** reading `REVIEW.md`'s tiers before the review's pull request. Joe chose to skip the read for this review; the packet says so.
- **Kind:** process.
- **Pattern:** how-I-work.
- **Guard:** none yet: the skill's argument list says it, but nothing checks it.
- **Takeaway:** before a project review, check the touched paths' review tier for `fresh`.

### M-353, 2026-12-05: Python edits wrote Windows line endings again, and a grep check called them unchanged

- **What happened:** fixing the project review's findings, Claude edited fourteen files with `Path.write_text` (M-341's pattern), then counted carriage returns with grep in Git Bash (M-346's pattern) and said the files had been CRLF before.
- **Caught at:** `git ls-files --eol`, the same work session, before any commit. Turned back to LF.
- **Kind:** environment.
- **Pattern:** environment.
- **Guard:** `tests/test_line_endings.py` fails on CRLF in the working tree (2026-12-06).
- **Takeaway:** write bytes or `newline="
"`, and check endings with `git ls-files --eol`.

### M-352, 2026-12-05: The clock fitness function didn't say it sees only direct reads

- **What happened:** building ADR-0104, Claude wrote the drone package's clock rule per function: a command that calls a listed helper (`_wait_until`) reads the clock and passes. Its docstring didn't say so.
- **Caught at:** the project review of ADR-0104 (`/project-review` high), before any commit. Fixed: the docstring says it sees only direct reads. None slips past today.
- **Kind:** testing.
- **Pattern:** weak-test.
- **Guard:** REVIEW.md Q-32.
- **Takeaway:** say what a fitness function can't see.

### M-351, 2026-12-05: A docstring quoted `TAKE_OFF_BLOCK_DURATION`'s 2 s

- **What happened:** building ADR-0104, Claude wrote "until 2 s after the first tick" in the adapter's `is_take_off_log_enabled` docstring, copying a constant's value.
- **Caught at:** the project review of ADR-0104 (`/project-review` high), before any commit. Fixed: it names the constant.
- **Kind:** communication.
- **Pattern:** how-I-work.
- **Guard:** REVIEW.md Q-46.
- **Takeaway:** name the constant, not its value.

### M-350, 2026-12-05: Three terms not in the glossary, and "readers" with two meanings

- **What happened:** building ADR-0104, Claude wrote "landing loop", "the run from connect" and "kept snapshot" in docstrings, tests and the ADR without proposing them, and named a test "two readers" (methods) beside a list and an ADR that say "three readers" (callers).
- **Caught at:** the project review of ADR-0104 (`/project-review` high), before any commit. Fixed: reworded into existing terms, and the test renamed "two reading methods".
- **Kind:** communication.
- **Pattern:** vocabulary.
- **Guard:** working rule 6; REVIEW.md Q-38.
- **Takeaway:** a phrase used as a name in more than one file is a term: check the glossary.

### M-349, 2026-12-05: ADR-0104's new command rule left ARCHITECTURE.md's tick-step row and ADR-0008's status line behind

- **What happened:** recording ADR-0104, Claude added to `interface.py` that every command but the emergency stop raises before the first update, but not to `ARCHITECTURE.md`'s "Tick step to drone" row, and didn't mark ADR-0008, the interface's ADR, as amended.
- **Caught at:** the project review of ADR-0104 (`/project-review` high), before any commit. Fixed.
- **Kind:** process.
- **Pattern:** how-I-work.
- **Guard:** REVIEW.md Q-33.
- **Takeaway:** a rule added to an interface's docstring also goes to that interface's ADR and its `ARCHITECTURE.md` row.

### M-348, 2026-12-05: `Stamped.is_stale` counted a NaN age as fresh

- **What happened:** building ADR-0104, Claude wrote `is_stale` as `age > limit`, which is False for a NaN age, against CLAUDE.md's rule to treat a non-finite value as unsafe. The safety layer uses it.
- **Caught at:** the project review of ADR-0104 (`/project-review` high), before any commit. Fixed: `not age <= limit`, with a NaN test, and a line in ADR-0104.
- **Kind:** safety design.
- **Pattern:** safety-judgment.
- **Guard:** `test_a_stamped_value_is_stale_past_its_age_limit_or_with_a_nan_age`.
- **Takeaway:** write a safety comparison so NaN lands on the unsafe side.

### M-347, 2026-12-05: disconnect()'s wait for touchdown landed after its first update had already stopped the motors

- **What happened:** building ADR-0104, Claude moved the wait for touchdown into the adapter as update, then `land()`. When that first update confirmed touchdown and stopped the motors, `land()` saw a drone not flying and stopped them a second time; during a take-off the update also sent one more of its setpoints just before the landing.
- **Caught at:** the project review of ADR-0104 (`/project-review` high), before any commit. Fixed: `land()` runs only while still airborne after the first update, with a test that touchdown on the first pass stops the motors once.
- **Kind:** safety design.
- **Pattern:** window-between-steps.
- **Guard:** `test_shutdown_that_confirms_touchdown_on_its_first_pass_stops_the_motors_once`.
- **Takeaway:** when a step runs before a command, check what it may already have done.

### M-346, 2026-12-05: Claude said four edited files had Windows line endings, from a check that counts every line

- **What happened:** after editing four records, Claude counted carriage returns with `grep -c $'\r'` in Git Bash and told me every line in them now ended in CRLF. The carriage return never reaches grep there, so the check counts every line of any file: read as bytes, none of the 41 changed files had one, and `git ls-files --eol` said LF.
- **Caught at:** the next step, before anything was changed.
- **Kind:** environment.
- **Pattern:** environment.
- **Guard:** `git ls-files --eol` (its `w/` column) or a byte count for line endings, not grep in Git Bash; M-330's `.gitattributes` keeps CRLF out of commits anyway.
- **Takeaway:** a check that flags every file is more likely broken than right, so try it on a file whose answer is known.

### M-345, 2026-12-05: M-341's guard and takeaway had a line break inside their code

- **What happened:** M-341, logged earlier the same day, had a real line break where `\n` belonged in `newline="\n"`, in its guard and its takeaway, so the index row's guard stopped at `newline="`.
- **Caught at:** logging the entry above, before any commit. Fixed.
- **Kind:** environment.
- **Pattern:** environment.
- **Guard:** none yet: how the escape became a line break wasn't found.
- **Takeaway:** after a script writes a backslash into a doc, read that line back.

### M-344, 2026-12-05: Six times moved to the snapshot had tests that couldn't tell them from the clock

- **What happened:** building ADR-0104, Claude moved six times to the snapshot's (the take-off's run of the take-off block, the low-light check's age, `arm()`'s logged age, and the mock update's setpoint timeout, final descent start and level setpoint stamp), but every test took its snapshot at the clock's own time, so a clock read planted back in failed no test. The lost-link log's "may be flying" with no snapshot yet had no test either.
- **Caught at:** bug planting, before any commit. Tests now move the clock on by a tick's work time between the snapshot and the commands, and a new test loses the link before the first tick of a taken-over flight.
- **Kind:** testing.
- **Pattern:** weak-test.
- **Guard:** `test_the_drone_package_reads_the_clock_only_where_listed` in `tests/architecture/test_snapshot_rules.py` (ADR-0104), and the work-time tests (`WORK_TIME`).
- **Takeaway:** a test that takes its snapshot at the clock's own time can't tell the two times apart, so move the clock on between them.

### M-343, 2026-12-05: The next-up brief named removed backlog rows, and a docs test failed

- **What happened:** recording ADR-0104, Claude wrote "backlog #66 and #177 out" in the brief's header, where `#N` must name a row that exists, then called the brief current without running the docs tests. `test_every_work_dependency_names_a_backlog_row` failed.
- **Caught at:** a test run in another work session, and the wrap-up, before any commit. Reworded.
- **Kind:** process.
- **Pattern:** how-I-work.
- **Guard:** `tests/docs/test_work_dependencies.py`; run `tests/docs` after editing the records.
- **Takeaway:** records have tests too, so "the brief is current" needs them run.

### M-341, 2026-12-05: Python edit scripts wrote Windows line endings into twelve files again

- **What happened:** recording ADR-0104, Claude edited docs with `Path.write_text`, which on Windows turns every newline into CRLF, the pattern of M-330.
- **Caught at:** git's CRLF warnings, before any commit. Turned back to LF.
- **Kind:** environment.
- **Pattern:** environment.
- **Guard:** `tests/test_line_endings.py` fails on CRLF in the working tree (2026-12-06).
- **Takeaway:** on Windows, write text with `newline="\n"`.

### M-340, 2026-12-05: ADR-0104's options said times from the snapshot end "up to one tick (about 50 ms)" early

- **What happened:** the #177 options and ADR-0104's first draft said a take-off's grace and the initial climb's time limit would end up to one tick, about 50 ms, early once they count from the snapshot's time. The gap is the time from the tick's snapshot to the send in the same tick: a few milliseconds of work, not a tick period.
- **Caught at:** explaining the choices made while writing, before Joe accepted it. The ADR now says a few milliseconds, more on an overrun.
- **Kind:** communication.
- **Pattern:** said-without-checking.
- **Guard:** working rule 1.
- **Takeaway:** work a timing claim through from the code's two timestamps before stating its size.

### M-339, 2026-12-04: "For example" put on a sentence that described the mechanism

- **What happened:** porting the lost-link mockup's drop-down, Claude changed "So when pytest collects the tests" to "For example, when pytest", applying the tour skill's rule about examples to a sentence that wasn't one.
- **Caught at:** rereading, before Joe saw it. Now "Instead, when pytest".
- **Kind:** communication.
- **Pattern:** how-I-work.
- **Guard:** working rule 7.
- **Takeaway:** read a rule plainly before acting on it.

### M-338, 2026-12-04: A lost-link key swatch took the page's `.stop` section style

- **What happened:** the strip's key used `<i class="stop">`, and `tour.css` styles `.stop` as a section, so the swatch drew as a tall bar.
- **Caught at:** the desktop screenshot, before the commit. The classes are now `k-before`, `k-stop` and so on.
- **Kind:** design.
- **Pattern:** environment.
- **Guard:** the project-tour skill's screenshot step.
- **Takeaway:** prefix the class names of a new figure.

### M-337, 2026-12-04: A shell command that waited for input

- **What happened:** writing two scratch files in one Bash call, Claude left a `cat >` with no heredoc in front of the real one. It waited on stdin until the 2-minute time limit, and nothing was written.
- **Caught at:** the time limit. Stopped, and redone with the Write tool.
- **Kind:** process.
- **Pattern:** how-I-work.
- **Guard:** none yet.
- **Takeaway:** write a file of more than a few lines with the Write tool.

### M-335, 2026-12-04: Shared records written while another work session held them, again

- **What happened:** adding the explain-back rule, Claude edited the next-up brief and the mistakes log (an entry, numbered with `mistakes_log.py write`) without asking whether another work session held them. Both files already had uncommitted changes from today when the session started. Joe was working in another session. Nothing was lost: the files' last changes were Claude's own, so they were undone and the edits moved to `drafts/2026-12-04-explain-back-rule-records.md`.
- **Caught at:** Joe's answer to a question about ADR-0102, that he was working in another session.
- **Kind:** process.
- **Pattern:** how-I-work.
- **Guard:** none yet.
- **Takeaway:** the second time (M-167), so the ladder's second step: a helper. Proposed to Joe: before a work session edits a shared record, it asks whether another work session is open when `git status` shows uncommitted changes to any of them at its start.

### M-334, 2026-12-04: ADR-0102 gave a wrong reason for `connect()`'s check coming before the `try`

- **What happened:** ADR-0102, the comment above the check in the Crazyflie adapter's `connect()` and E35's notes say a check inside the `try` would raise into its cleanup, which would close the open link. But `_build_parts()` runs before the `try` and replaces `self._link` with a new, unopened link part: a check there never raises, a second link opens, and the first is orphaned. The cleanup would close only the new link.
- **Caught at:** reading `connect()` and `_build_parts()` to quote them in E35's rewrite, after Joe asked that explain-backs quote their code. Nothing in the code's behavior was wrong: the check is first. ADR-0102 and the comment are unchanged for now, since another work session is working on that code.
- **Kind:** communication.
- **Pattern:** said-without-checking.
- **Guard:** working rule 2.
- **Takeaway:** a reason why lines must come in an order is a claim about the code: trace what each earlier line changes, here which object `self._link` names.

### M-333, 2026-12-04: A bug-planting script wrote Windows line endings again, against M-330's takeaway

- **What happened:** planting bugs for ADR-0101, the script used `read_text` and `write_text`, though M-330's takeaway the day before said to read and write bytes. `safety_layer.py` came out CRLF, and the script's "restored: True" compared text, which can't see line endings.
- **Caught at:** git's warning "CRLF will be replaced by LF" on the next `git diff`, before the project review. Converted back to LF; `git ls-files --eol` shows `w/lf`.
- **Kind:** environment.
- **Pattern:** environment.
- **Guard:** `tests/test_line_endings.py` fails on CRLF in the working tree (2026-12-06).
- **Takeaway:** the third time for a planting script (M-169, M-265, M-330), so the ladder's third step: a machine check. A test that fails when a tracked text file's working copy has CRLF would catch it at the planting run's own test pass. Proposed to Joe, who chose no mechanism (2026-12-04): it stays a rule, and a planting script reads and writes bytes.

### M-332, 2026-12-04: A suggested docstring wording that was wrong after a failed `connect()`

- **What happened:** asked what the drone interface's `connect()` docstring meant, Claude suggested "Raises `RuntimeError` if called again before `disconnect()`", without reading the adapter. A `connect()` that fails closes its own link, so calling it again needs no `disconnect()`. Joe quoted the suggestion in a comment on pull request #33. The line committed says the link of an earlier `connect()` is still open.
- **Caught at:** reading both adapters before making Joe's fix, before any commit.
- **Kind:** communication.
- **Pattern:** said-without-checking.
- **Guard:** working rule 2.
- **Takeaway:** a suggested rewording is a claim about the code, so read the code before offering it.

### M-331, 2026-12-03: Pushed a commit that fails its tests, because a pipe hid the failure

- **What happened:** the records commit for pull request #33 (`fbcb16e`) said "after #32", which the work-dependency test reads as a backlog row. The command ran the docs tests through `| tail -1`, which returns the pipe's status, not pytest's, so the `&&` chain went on to commit, push `main` and create the review branch. Fixed in `3b81729`; the review branch was deleted and created again at it before the pull request opened.
- **Caught at:** the test output printed by the same command, right after the push.
- **Kind:** process.
- **Pattern:** how-I-work.
- **Guard:** working rule 10; the fix's command checks pytest's own exit status before it commits or pushes.
- **Takeaway:** the second push of a failing commit (M-306), so the step is a helper: a pre-push hook that runs the tests and refuses the push when they fail. Proposed to Joe.

### M-330, 2026-12-03: A bug-planting script wrote Windows line endings into three files again

- **What happened:** planting bugs for ADR-0102 and ADR-0103, the script used `read_text` and `write_text`, which write CRLF on Windows. `adapter.py`, `mock_adapter.py` and `docs/decision-backlog.md` came out CRLF: M-319's mistake, the same day, by another script.
- **Caught at:** git's warning "CRLF will be replaced by LF" on the next `git diff`. Converted back to LF and checked for no `\r`.
- **Kind:** environment.
- **Pattern:** environment.
- **Guard:** `tests/test_line_endings.py` fails on CRLF in the working tree (2026-12-06).
- **Takeaway:** the second time, so the step is a helper: a bug-planting script reads and writes bytes (`read_bytes`, `write_bytes`), never text.

### M-328, 2026-12-03: A drafted review reply put a wait in `connect()` that is in `disconnect()`

- **What happened:** the draft reply to a comment on `adapter.py` said the clock read was inside `connect()`'s wait. The line is `_wait_for_not_flying`, which only `disconnect()` calls. Claude had written it from the diff hunk, without finding the caller.
- **Caught at:** checking the draft's claims against the code, before it was shown or posted.
- **Kind:** communication.
- **Pattern:** said-without-checking.
- **Guard:** working rule 2: read the code, and its caller, before saying where it runs.

### M-327, 2026-12-03: `_init_drivers_once` set its once-only flag on the calling class

- **What happened:** the new class method read and set `cls._are_drivers_initialized`. Called through a subclass, it would set the flag on the subclass and leave `CrazyflieLink`'s false, so the next `CrazyflieLink` would set cflib's drivers up again and list every driver twice. No subclass exists, so it was latent.
- **Caught at:** the project review of PR 31's fixes, the same day.
- **Kind:** design.
- **Pattern:** said-without-checking.
- **Guard:** the flag is read and set on `CrazyflieLink` by name, in a static method.
- **Takeaway:** in a class method, `cls` is whichever class the call came through; a flag meant to be shared names its class.

### M-326, 2026-12-03: New names, docstrings and comments broke the rules written that morning

- **What happened:** the day's coding-style rules said a bool reads as a yes-or-no question and a name says what its function does, and a term needs proposing before use. The new code still had `yes_or_no(flag: bool)`; `_reset_the_estimate_at_connect`, which also replaces the whole telemetry buffer; a docstring that copied `BATTERY_PERIOD_MS`'s value; "airborne", "battery block" and "take-off rule", none in the glossary; and docstrings a fresh reader couldn't follow, among them `go_to_relative`'s, which lost what `linear` does.
- **Caught at:** the project review's fresh read and finders, the same day.
- **Kind:** communication.
- **Pattern:** vocabulary.
- **Guard:** the project review's fresh read (step 7), which caught them. The code now uses `is_yes`, `_reset_the_estimate_and_the_telemetry_buffer` and glossary terms, and *Usable down range* goes to Joe as a glossary proposal.
- **Takeaway:** rules written during a task apply to the code written in it: reread the new names against them before the review.

### M-325, 2026-12-03: The timestamp's docstring cited a facts row that says the unit isn't checked

- **What happened:** `drone_time_from_timestamp`'s "Milliseconds since boot per the firmware: VERIFY at the bench" became "Consistent with milliseconds since boot (docs/verified-facts.md, bench 2026-11-04)". The facts row it cites says the firmware's unit isn't checked, and the bench note is in a field-test log, not the register. The VERIFY left with nothing checked.
- **Caught at:** the project review (Q-01), the same day.
- **Kind:** process.
- **Pattern:** said-without-checking.
- **Guard:** the VERIFY is back; Q-01 checks each such claim against the register.
- **Takeaway:** a VERIFY leaves only with the check that settles it, and a row is read before it's cited (working rule 2).

### M-324, 2026-12-03: Two ADRs not written: `log_helpers.py`'s rows and backlog #171's decision

- **What happened:** `ARCHITECTURE.md` gained rows for `log_helpers.py` with Joe's OK but no ADR, though it changes "in the same commit as the ADR". Backlog #171 was decided the same day and kept "ADR not yet written", where CLAUDE.md says a decision becomes an ADR when it's made.
- **Caught at:** the project review's ADR step, the same day.
- **Kind:** process.
- **Pattern:** how-I-work.
- **Guard:** ADR-0100 and ADR-0101; the project review's ADR step (3), which caught both.
- **Takeaway:** an answer from Joe that decides something becomes an ADR in the same step, even when the build waits. No cheap mechanism checks it yet.

### M-323, 2026-12-03: `VERTICAL_SPEED` kept two parts, against ADR-0099's own rule

- **What happened:** Joe answered "keep them separate, name them landing approach speed and final descent speed", and ADR-0099 said "Tuning one part's speed never moves another's". I split out only the landing approach, kept `VERTICAL_SPEED` for the move to a take-off height and the last-resort landing, wrote that into the same ADR, and left it for the end-of-task questions. Joe had taken his answer as renaming `VERTICAL_SPEED`, and asked "I thought we were renaming vertical speed?" when the review's question reached him.
- **Caught at:** the project review, the same day; Joe's question confirmed it.
- **Kind:** process.
- **Pattern:** how-I-work.
- **Guard:** `VERTICAL_SPEED` is gone, and each use has its own constant and test (ADR-0099).
- **Takeaway:** a building choice that makes an ADR contradict itself isn't a building choice: ask before writing it. When splitting a name, list every use it has and ask about each.

### M-322, 2026-12-03: Changes not followed to every record and comment that states them

- **What happened:** after ADR-0099, `FINAL_DESCENT_SPEED`'s docstring still named only the level final descent. #177's list of time-rule breaks missed the take-off block's stop check and the mock adapter's update, and #180 missed `tour.js`. ADR-0012, 0019 and 0054 still called numbers placeholders after their VERIFY marks left the code. Removing the placeholder frame left "Time limits for connecting" over constants for closing the link and an image quality.
- **Caught at:** the project review (Q-35, Q-49), the same day.
- **Kind:** process.
- **Pattern:** records-ahead-of-code.
- **Guard:** Q-35 and Q-49, which caught them.
- **Takeaway:** records-ahead-of-code is past its third entry; its mechanisms are the review questions and the docs tests. A search for each changed name and number across `src/`, `docs/` and the backlog, before the review, would have found all five.

### M-321, 2026-12-03: ADR-0099 gave the 2.0 m case's times as bounds

- **What happened:** ADR-0099 said the motors stop "at most about 8.7 s" after the final descent starts, and that shutdown blocks "up to about 16 s". The time limit uses the highest down reading in the last second, with no cap, so a higher reading gives longer; the 16 s also left out up to 4 s of waits after the landing.
- **Caught at:** the project review, the same day.
- **Kind:** safety design.
- **Pattern:** said-without-checking.
- **Guard:** the ADR now states the 2.0 m case and what lengthens it.
- **Takeaway:** a bound in an ADR's "Always eventually" comes from the code's formula over every input's range, not from one case.

### M-320, 2026-12-03: The own-speed tests missed a branch and a use

- **What happened:** after M-317, each speed constant got a test that sets it to a speed unlike the others, and ADR-0099 said each part had one. The landing approach without a position estimate reads `LANDING_APPROACH_SPEED` in a second branch no test covered, and nothing tested the last-resort landing's time: a planted swap in that branch and a doubled time each passed all 1273 tests.
- **Caught at:** the project review's planted bugs, the same day.
- **Kind:** testing.
- **Pattern:** weak-test.
- **Guard:** `test_without_a_position_estimate_the_landing_approach_still_goes_at_its_own_speed` and `test_the_last_resort_landing_takes_its_fixed_time_from_its_own_speed`, each the only test its planted bug fails. The last-resort time is worked out where it's sent, so a test can patch its speed.
- **Takeaway:** weak-test is past its third entry, and bug planting (Q-53) is its mechanism: plant at every line that reads a constant, not once per constant.

### M-319, 2026-12-03: A script wrote Windows line endings into eight files the repository keeps in LF

- **What happened:** removing the placeholder headers, I took every working file to be CRLF and had the script write `newline="\r\n"`. `.gitattributes` says `* text=auto eol=lf`, so the working tree is LF, and the eight files the script touched came out CRLF. Git converts them when it adds them, so no commit would have carried it.
- **Caught at:** the project review's scope step the same day, from git's warning "CRLF will be replaced by LF the next time Git touches it". Converted back to LF.
- **Kind:** environment.
- **Pattern:** environment.
- **Guard:** `tests/test_line_endings.py` fails on CRLF in the working tree (2026-12-06).
- **Takeaway:** a script that rewrites files writes back the line endings it read (open with `newline=""`), and `.gitattributes` is read before saying what Windows does to a file.

### M-318, 2026-12-03: Backlog #158 waited on the transcript cut, built five days before

- **What happened:** moving #158 after the snapshot revision, I rewrote its Needed-by as "After the snapshot revision (#177) and the transcript cut (#165)", reading the old "Due: the transcripts are cut" as a step still to come. `8a9bc95` built the cut on 2026-11-28, and #165 left the backlog then.
- **Caught at:** the full checks the same day: `test_every_work_dependency_names_a_backlog_row` failed on #165.
- **Kind:** process.
- **Pattern:** said-without-checking.
- **Guard:** `tests/docs/test_work_dependencies.py` (ADR-0091), which caught it.
- **Takeaway:** said-without-checking is past its third entry, and for backlog citations the work-dependency test is its mechanism; it caught this before a commit. A Needed-by that says "Due" means its condition is met.

### M-317, 2026-12-03: Equal speed constants left the final descent's speed test unable to tell them apart

- **What happened:** ADR-0099 gave the high-level final descent `FINAL_DESCENT_SPEED`, the same 0.3 m/s as `VERTICAL_SPEED`, and its test, renamed "...at the final descent speed", checked the move against `FINAL_DESCENT_SPEED`. A planted `VERTICAL_SPEED` in the move passed every test. Any swap among the three 0.3 m/s constants would have, once the landing approach got its own.
- **Caught at:** planting a swap while giving the landing approach its own speed, the same day.
- **Kind:** testing.
- **Pattern:** weak-test.
- **Guard:** the four tests that set one speed constant to a value unlike the others, in `tests/drone/crazyflie/test_adapter_landing.py` and `tests/drone/crazyflie/test_adapter_take_off.py`; each is the only test a swap of its constant fails.
- **Takeaway:** weak-test is past its third entry, and bug planting (Q-53) is its mechanism: a test can't tell two constants apart while they're equal, so it sets the one it checks to a value no other has.

### M-316, 2026-12-03: Backlog #30 asked to rename a function removed a month before

- **What happened:** #30's ride-along (decided 2026-11-03) listed `_finish_landing` for a rename. `9deb5a4` removed the function on 2026-11-07, and the row kept naming it until 2026-12-03.
- **Caught at:** updating #30 after `_settle_whether_the_drone_is_flying` was split.
- **Kind:** process.
- **Pattern:** records-ahead-of-code.
- **Guard:** none yet.
- **Takeaway:** a change that removes or renames a function searches the backlog for its name too; Q-35's search names the code, the glossary and the ADRs, not the backlog.

### M-315, 2026-12-03: The failed-down-sensor test passed with a time limit three times too long

- **What happened:** `test_a_failed_down_sensor_still_stops_the_motors_after_the_time_limit` checked only that the motors stopped once the time limit had passed, so a limit three times as long passed it. Now it checks both sides: the stop comes at the limit, within one tick. Plants R1-R3 were caught, R3 only by this test; R4 (`>` for `>=`) survives, since no tick lands exactly on the limit.
- **Caught at:** planting bugs for ADR-0099's change.
- **Kind:** testing.
- **Pattern:** weak-test.
- **Guard:** `tests/drone/crazyflie/test_adapter_landing.py` (`test_a_failed_down_sensor_still_stops_the_motors_after_the_time_limit`).
- **Takeaway:** weak-test is past its third entry, and bug planting (Q-53) is its mechanism: a test of a time limit plants a longer limit as well as a shorter one.

### M-436, 2026-12-01: A hero drawing's range-beam animation lost to an older rule with the same specificity

- **What happened:** Chapter 1's landing drawing gave its range beam two animations in one new rule, `.blueprint .bp-range`. The existing `.blueprint .bp-beam` rule, later in `tour.css` and as specific, set only the dash animation, so the beam stayed at its still length while the drone hovered. Seen in a stepped screenshot of the animation; fixed with `.blueprint .bp-beam.bp-range` before Joe saw the page. That drawing was later replaced.
- **Caught at:** Claude's frame-by-frame screenshots.
- **Kind:** testing.
- **Pattern:** said-without-checking.
- **Guard:** the project-tour skill's check step: look at a new animation at several moments, not one still.
- **Takeaway:** not a code-review takeaway, so no step on the escalation ladder.
