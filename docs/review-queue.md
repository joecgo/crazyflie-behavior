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

- 2026-12-09, [ADR-0115](decisions/0115-tuning-values-are-grouped-with-their-owners-passed-in-and-logged-at-start-up-and-in-the-recordings-header.md), `src/crazyflie_behavior/programs/start_up.py:164`: the log gives each tuning value its own line under its group's name (my call).
- 2026-12-09, [ADR-0115](decisions/0115-tuning-values-are-grouped-with-their-owners-passed-in-and-logged-at-start-up-and-in-the-recordings-header.md): phase 3 (per-run overrides) comes next after phase 2, with its own ADR once I've approved phases 1 and 2 (my call).
- 2026-12-11, [ADR-0034](decisions/0034-recorded-flights-as-json-lines.md), `src/crazyflie_behavior/recording/encoding.py:609`: a reader refuses any recording format version but its own; amended there rather than in a new ADR, a one-time exception (my call).
- 2026-12-11, [ADR-0116](decisions/0116-a-tuning-value-is-overridden-per-run-with-set-only-within-its-override-range.md): per-run overrides with `--set`, only within a value's override range; ranges for the take-off height and hover duration only (no maximum on the duration); old flags dropped; built in one change with phase 2 (my call).
- 2026-12-11, [ADR-0116](decisions/0116-a-tuning-value-is-overridden-per-run-with-set-only-within-its-override-range.md): every program takes `--set`; the log marks an override with its default and the header stays as is (format version 2); a default outside its range fails at start-up; the group is always named; a refusal exits 2; a missing bound is infinity (my call).
- 2026-12-11, [ADR-0115](decisions/0115-tuning-values-are-grouped-with-their-owners-passed-in-and-logged-at-start-up-and-in-the-recordings-header.md): the adapter's four groups in a new `drone/crazyflie/adapter_tuning.py` (the mock imports it instead of `bad_flow_zone.py`); the `tick` group in `loop/tick_step.py`, with the hang watchdog taking a number; a base class for every group in a new top-level `tuning.py`, the record renamed `TuningGroupRecord`; the shared groups travel as one `SharedTuning` (decided while building, my call; the file names mine).
- 2026-12-11, [ADR-0115](decisions/0115-tuning-values-are-grouped-with-their-owners-passed-in-and-logged-at-start-up-and-in-the-recordings-header.md) and [ADR-0116](decisions/0116-a-tuning-value-is-overridden-per-run-with-set-only-within-its-override-range.md), amended in place: no check of a group's values when it's built; defaults are trusted as reviewed code, and only a `--set` value is checked, against its override range (my call).
- 2026-12-11, [ADR-0108](decisions/0108-new-tests-come-from-an-approved-list-and-must-catch-their-planted-bug-alone-in-their-test-folder.md), the test list for ADR-0115's phase 2 and ADR-0116: kept a refused `--set` with its reason, a shared value reaching its group, and every tuning group in a run; cut the override range's own tests, the log's override mark and unique group names (my call).
- 2026-12-11, [ADR-0071](decisions/0071-hover-program-sets-the-take-off-height.md) amended in place, `src/crazyflie_behavior/behaviors/failsafe_test.py`: the failsafe test's take-off height gets the hover test's 0.4-1.0 m override range instead of a check that it's positive, and the check and its test go (my call; I first asked for 5 cm and up, and chose this after the pitfalls).
- 2026-12-11, [ADR-0116](decisions/0116-a-tuning-value-is-overridden-per-run-with-set-only-within-its-override-range.md), `src/crazyflie_behavior/programs/faults/forged_low_battery.py`: the hover before the fault gets an override range of 0 s or more, so the failsafe program's tests use `--set` instead of patching the program's groups (my call).
- 2026-12-11, [ADR-0116](decisions/0116-a-tuning-value-is-overridden-per-run-with-set-only-within-its-override-range.md), `src/crazyflie_behavior/programs/start_up.py`: the log marks an override as `take_off_height = 0.8 (default 0.5)` (my call).
- 2026-12-11, [ADR-0115](decisions/0115-tuning-values-are-grouped-with-their-owners-passed-in-and-logged-at-start-up-and-in-the-recordings-header.md), `tests/default_tuning.py`: each default group's constant is named after its class (`LINK_TUNING`, `READING_LIMITS`) (my call); `final_descent_deadline` taking the group, `is_at_take_off_height` taking the tolerance as a number, and the fault trigger losing its default, kept as built (Claude's details).

## Project reviews

One line for each project review, even one that found nothing: date, what it
reviewed (a commit or range, or "uncommitted" and the files), its level, and
`fresh` if it ran.

- 2026-12-11: uncommitted, ADR-0115's phase 2 and ADR-0116 (67 files: the tuning modules, the safety layer, the Crazyflie adapter and its parts, the mock adapter, the tick loop and step, the behaviors, the programs, the recording's record name, the tests and docs). High, not max as ADR-0116 says: Joe's call, for usage. No `fresh`: it wasn't run. Five findings, no correctness bugs.

## Findings

One line each: date, `file:line`, the finding in a few words, its outcome
(fixed in `<hash>`, open, or the user's call).

- 2026-12-11: `docs/decisions/0116-...md` (Decision, "one review at max"): the review ran at high, Joe's call. The ADR still says max. Fixed in `cb7ade4`.
- 2026-12-11: `behaviors/failsafe_test.py:52`: the failsafe test's override range copies the hover test's bounds as literals (0.4, 1.0), so changing ADR-0071's range in one place leaves the other behind (Q-47, Q-48). Fixed in `cb7ade4`.
- 2026-12-11: `behaviors/failsafe_test.py:53`: the take-off height's docstring says it is "the Hover test's", but `--set failsafe_test.take_off_height` can now make it differ; only its default is the Hover test's (Q-35). Fixed in `cb7ade4`.
- 2026-12-11: `tuning.py:38`: a range refusal lost its unit: "must be 0.4-1: 1.1" where the old flag said "0.4-1 m" (Q-44). Fixed in `cb7ade4`.
- 2026-12-11: `tests/limit_test_helpers.py:5`, backlog #23 and #77: they still name removed constants or the removed flag (`LANDING_TIME_LIMIT`, `HEIGHT_IF_UNKNOWN` in `touchdown.py`, `--hover-seconds 13`) (Q-35). Fixed in `cb7ade4`.

## Explain-backs

Explain-back questions that didn't fit in the work session they came up in.
One bullet each: its number, topic and date, then the question with the code
it needs. What a full answer covers goes in `drafts/explain-back-notes.md`
under the same number. I can answer by number in any work session.

- E55, ADR-0116's refusal, 2026-12-11: this run is refused before connecting.

  ```python
  # hover --crazyflie --set hover_test.height_tolerance=0.2
  height_tolerance: float = 0.1  # this field has no override_range
  ```

  (1) Why refuse the run instead of flying with the value clamped to a
  safe one? (2) Why refuse at all, when 0.2 m sounds harmless?

- E56, ADR-0115's shared groups, 2026-12-11: the hover program builds its parts like this.

  ```python
  shared = tuning.shared  # the shared tuning groups, after any --set
  drone = make_drone(use_crazyflie, clock, shared)  # the adapter gets shared.reading_limits
  safety_layer = SafetyLayer(drone, safety=shared.safety, reading_limits=shared.reading_limits)
  ```

  Suppose the adapter built its own `ReadingLimits()` instead of taking
  `shared.reading_limits`. Once a reading limit such as `stale_after` has an
  override range, what could go wrong in a run that sets it?

The next one is E57.
