# Review queue

Decisions and review findings waiting for my next code review. `/decide`
and `/project-review` add to it as they go; `/review-packet` posts each
decision and finding as a comment on the review's pull request, then empties
all three lists.
One writer at a time (`CLAUDE.md`, "One writer").

## Decisions

One line each: date, ADR link, `file:line` where it shows in the code (when
it has one), and the choice in a few words. A choice made while building says
how it was made: decided while building (my call), kept as built (a choice I
left unticked or skipped), or Claude's detail.

- 2026-12-09, [ADR-0115](decisions/0115-tuning-values-are-grouped-with-their-owners-passed-in-and-logged-at-start-up-and-in-the-recordings-header.md), phase 1 built, phase 2 is #194: tuning values grouped with their owners, passed in as required parameters, logged at start-up and in the recording's header (format version 2); both phases now, phase 1 first.
- 2026-12-09, ADR-0115 phase 1, `src/crazyflie_behavior/programs/tuning_values.py`: the groups by job, shared plus each program's own, `run_program`'s required `tuning`, `TuningGroup` written by field names; decided while building (my call).
- 2026-12-09, ADR-0115 phase 1, `src/crazyflie_behavior/programs/hover.py`, `failsafe.py`, `rescue_landing.py`: each program builds its own groups in its own file (ADR-0112's faults rule); kept as built.
- 2026-12-09, ADR-0115 phase 1, `src/crazyflie_behavior/programs/failsafe.py`: `failsafe_test` holds the flown height and the hover test's two time limits; `forged_battery_voltage` logged though derived; kept as built.
- 2026-12-09, ADR-0115 phase 1, `src/crazyflie_behavior/programs/start_up.py`: one versions line and one line per group with exact values; versions in the log only; cflib's version 'unknown' if missing; kept as built.
- 2026-12-09, ADR-0115 phase 1, `tests/architecture/test_tuning_rules.py`: number constants by name, private ones too, 35 listed facts; no test that each fact still exists; kept as built.
- 2026-12-09, ADR-0115 phase 1, `src/crazyflie_behavior/programs/hover.py:64`: `take_off_height` in the log and the header is the height flown, not the default; decided while building (my call).
- 2026-12-09, ADR-0115 phase 1, `src/crazyflie_behavior/programs/start_up.py:165`: the tuning values go to the log file only, the versions line to the console too; decided while building (my call).
- 2026-12-09, ADR-0115 phase 1, `src/crazyflie_behavior/recording/encoding.py:610`: the reader refuses any format version but its own and says which it found, until #150 decides about older ones; decided while building (my call).
- 2026-12-09, ADR-0115 phase 1, `src/crazyflie_behavior/drone/crazyflie/touchdown.py:20`: five constants renamed, since a log shows their names alone (`8954e59`); the thresholds keep theirs; decided while building (my call).
- 2026-12-09, ADR-0115 phase 1, `tests/architecture/test_tuning_rules.py:115`: four new tests, from an approved list; decided while building (my call).
- 2026-12-09, ADR-0115 phase 1, `src/crazyflie_behavior/programs/failsafe.py:67`: the functions that build groups end in `_tuning_group` or `_tuning_groups`, and the fitness function's list is `NOT_TUNING_VALUES`; Claude's detail.

## Project reviews

One line for each project review, even one that found nothing: date, what it
reviewed (a commit or range, or "uncommitted" and the files), its level, and
`fresh` if it ran.

- 2026-12-09: ADR-0115 phase 1, uncommitted at the time (`programs/`, `recording/`, their tests and records), high, `fresh`. 18 findings, all fixed. The fixes were tested and read by their author only. Not covered: `tools/crazyradio_unplug_probe.py` (`419c380`).

## Findings

One line each: date, `file:line`, the finding in a few words, its outcome
(fixed in `<hash>`, open, or the user's call).

- 2026-12-09, `src/crazyflie_behavior/programs/hover.py:64`: a run with --take-off-height logged and recorded the default height; fixed in `3068ddc`.
- 2026-12-09, `tests/architecture/test_tuning_rules.py:115`: an unlogged constant passed if another file's tuning value had its name; fixed in `3068ddc`.
- 2026-12-09, `tests/architecture/test_tuning_rules.py:126`: the fitness function passed when its scanner read no files; fixed in `3068ddc`.
- 2026-12-09, `tests/programs/test_tuning_values.py:30`: the check against the committed values couldn't tell 43000 from 43000.0; fixed in `3068ddc`.
- 2026-12-09, `src/crazyflie_behavior/recording/encoding.py:610`: a version 1 recording was refused with an error that read like a damaged file; fixed in `3068ddc`.
- 2026-12-09, `src/crazyflie_behavior/programs/start_up.py:165`: the tuning values filled the console at every start, in lines of up to 526 characters; fixed in `3068ddc`.
- 2026-12-09, `docs/glossary.md:192`: *Tuning value* said "not built yet" and had no ADR column; fixed in `3068ddc`.
- 2026-12-09, `src/crazyflie_behavior/recording/encoding.py:62`: `TuningGroup` had no glossary term, and `FACTS` clashed with *Fact*; fixed in `3068ddc`.
- 2026-12-09, `src/crazyflie_behavior/programs/tuning_values.py:6`: temporary wording had no `TODO:`; fixed in `3068ddc`.
- 2026-12-09, `src/crazyflie_behavior/programs/tuning_values.py:3`: "its own behavior's" groups was wrong for the bench and failsafe programs; fixed in `3068ddc`.
- 2026-12-09, `tests/architecture/test_tuning_rules.py:3`: the docstring and the failure message claimed more than the check does; fixed in `3068ddc`.
- 2026-12-09, `tests/programs/test_start_up.py:458`: a docstring said the tick loop connects the drone; fixed in `3068ddc`.
- 2026-12-09, `src/crazyflie_behavior/recording/recorder.py:62`: the git warnings spoke only of the recording, though the log has no commit then either; fixed in `3068ddc`.
- 2026-12-09, `src/crazyflie_behavior/programs/failsafe.py:67`: names and docstrings that were hard to follow; fixed in `3068ddc`.
- 2026-12-09, `src/crazyflie_behavior/programs/tuning_values.py:56`: some logged names misled without their docstrings (`final_descent_margin` is seconds); fixed in `8954e59` and `3068ddc`.
- 2026-12-09, `docs/next-up.md:13`: the brief contradicted itself on what was uncommitted; fixed in `3068ddc`.
- 2026-12-09, `src/crazyflie_behavior/programs/rescue_landing.py:13`: older: the exit code's docstring left out 130; fixed in `3068ddc`.
- 2026-12-09, `tests/recording/test_encoding.py:526`: older: an invisible control character in a test; fixed in `3068ddc`.

