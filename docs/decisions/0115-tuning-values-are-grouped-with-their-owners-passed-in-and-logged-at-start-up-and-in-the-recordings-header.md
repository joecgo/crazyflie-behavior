# 0115: Tuning values are grouped with their owners, passed in, and logged at start-up and in the recording's header

- **Status:** Accepted. Amended by [ADR-0116](0116-a-tuning-value-is-overridden-per-run-with-set-only-within-its-override-range.md): phases 2 and 3 are one change, and phase 3's ADR came before I'd approved phase 2. Amended 2026-12-11 (my call, in place rather than a new ADR): no check of a group's values when it's built. Amended by [ADR-0132](0132-behaviors-and-the-safety-rules-decide-from-one-tick-context-the-snapshot-the-flight-state-and-the-limits.md) (2026-12-22, not built): the safety limits and the reading limits reach the safety rules and the behaviors in the tick context, not through a constructor.
- **Date:** 2026-12-09
- **Origin:** AI recommendation accepted, for all four parts (C7 of the
  2026-11-13 codebase review, `drafts/2026-11-13-code-recommendations.md`,
  and backlog #147, closed). Both phases now, not phase 2 only when a value has to
  change per run as the review first recommended (D17).

## Context

Tuning constants are spread across many modules, and no run logs the values
it flew with. Only the recording's header has the commit, and the text log
doesn't. [ADR-0088](0088-the-recorder-sits-in-the-tick-step-takes-timing-from-a-loop-callable-and-never-stops-a-flight.md)
left the values out of the header because a clean commit determines them. It
accepted that a flight from a dirty tree can't be tied to exact values. Tests
change values by patching module constants (16 places), and the safety layer
and the adapter share four limits through `drone/interface.py`.

## Options considered

- **Scope:** (A) both phases now, phase 1 first; (B) phase 1 only, phase 2
  when a value has to change per run.
- **Where phase 1 writes:** (A) the text log at start-up and a new field in
  the recording's header; (B) the text log only.
- **Where the groups live:** (A) each with the package that uses it, passed
  in through constructors; (B) one central tuning module every package
  imports.
- **Which values:** (A) only values a field test may change, with a fitness
  function for the rest; (B) every module constant.

## Decision

All four A.

- **Phase 1, first:** at start-up, before connecting, the text log gets the
  code version, the Python and cflib versions, and every tuning value. The
  recording's header gets the values too, in a new field. The format version
  goes to 2 with a new golden file (ADR-0089). This amends ADR-0088 and closes
  its dirty-tree pitfall, and a replay test can rebuild the exact values. The
  firmware version joins this line when #106 builds it.
- **Phase 2:** each group is a frozen dataclass in the package that uses it
  (for example, the safety layer's limits in `safety/`, the shared reading
  limits in `drone/interface.py`, and take-off and landing tuning in
  `drone/crazyflie/`). Its defaults are today's values. The constructors that
  use a group take it as a **required** parameter, so what's logged is what
  flew. The program builds each group once, logs it and passes it down, and
  the safety layer and the adapter get the same shared-limits object.
  Crazyflie-only values (log periods, `THRUST_BASE`) stay in the adapter's
  package (ADR-0006).
- **Tuning values** are the ones a field test may change: speeds, heights,
  flight time limits, thresholds, log periods and `THRUST_BASE`. Protocol and
  physical facts (such as `ALT_HOLD_SETPOINT_TYPE`), program plumbing (such
  as `EXIT_OK` and `GIT_TIME_LIMIT`), `TICK_RATE` and the mock's simulated
  world stay module constants. A fitness function fails on any module
  constant in `src/` that is neither in a group nor on a short list of facts.
- **Phase 3,** per-run overrides, comes next after phase 2, because field
  testing will need it soon (Joe, 2026-12-09; first decided as "only when
  something needs it"). It gets its own ADR, planned after Joe has approved
  phases 1 and 2.
- **Settled before phase 1 (2026-12-09, Joe's choices):** groups by job:
  seven shared ones, `reading_limits`, `safety`, `take_off_and_landing`,
  `link`, `log_periods`, `drone_profile` and `tick`, and each program's own
  (`hover_test`; `failsafe_test` and `forged_low_battery`; `rescue_landing`).
  Each value is named as its constant in lower case. A run logs and records the
  shared groups and its own. `run_program` takes them as a required
  parameter, `tuning`. They cross into the recording as `TuningGroup`
  records, written by their field names like every other record. The dump
  test goes when phase 2 lands.
- **Phase 1 as built (2026-12-09):** the shared groups are in
  `programs/tuning_values.py`, and each program builds its own in its own
  file: a module every program imports may not import the faults package
  (ADR-0112). The versions go to the log only, not the header. The fitness
  function is `tests/architecture/test_tuning_rules.py`, and the dump is
  `tests/programs/tuning_values_before_phase_2.json`.
- **After phase 1's project review (2026-12-09, Joe's choices):** the hover
  program's `take_off_height` is the height it flew, as in the failsafe
  program, not the default. The tuning values go to the log file only; the
  console gets the versions line. Five constants were renamed, because in a
  log their names stand alone: `FINAL_DESCENT_TIME_MARGIN`,
  `LANDING_APPROACH_BACKUP_TIME`, `CHARGE_MELODY_WAIT`,
  `TAKE_OFF_BLOCK_PERIOD_MS` and `RECENT_DOWN_RANGE_WINDOW`. The reader
  refuses any format version but its own, and says which it found
  ([ADR-0034](0034-recorded-flights-as-json-lines.md), amended 2026-12-11).
- **Settled before phase 2 (2026-12-11, my choices):** the adapter's four
  groups go in a new `drone/crazyflie/adapter_tuning.py`, which the mock
  imports instead of `bad_flow_zone.py`. The `tick` group goes in
  `loop/tick_step.py`, and the hang watchdog takes its time limit as a
  number, so `loop/tick_loop.py` still imports only the clock. Every group
  inherits a base class in a new top-level `tuning.py`, which carries its
  name, and the recording's record becomes `TuningGroupRecord`. The seven
  shared groups travel together as one `SharedTuning`, and each constructor
  takes only the groups it uses. Separate file names, so I can tell them
  apart in conversation.
- **Amended 2026-12-11 (my call):** a group doesn't check its values when
  it's built. Defaults are code that's reviewed, so they're trusted; a
  `--set` value is checked against its override range (ADR-0116). I first
  approved the check without understanding it.

## Failure modes

- **Inputs:** a program can't forget to pass a group, because the parameter
  is required. **Risk I accepted:** a bad default (zero, negative, not
  finite) isn't caught at start-up; it fails where it's used, which can be
  mid-flight.
- **Backups:** the shared limits are one object, so the safety layer and the
  adapter can't disagree on `STALE_AFTER` or the touchdown range.
- **Never:** phase 2 changes a value. Phase 1's dump of today's values is
  committed, and a test checks that phase 2's defaults produce it exactly.
- **Always eventually:** the drone flies and lands with the same values as
  before. The regression flights (#185, closed) fly phase 2.

## Consequences

- Phase 2 is a wide change to the safety layer, the adapter and the
  take-off and landing code: a project review at max before its commit.
- Tests build a variant instead of patching a module. #159 (closed) (the mock runs
  the real take-off and landing code) can hand the mock the same landing
  group.
- `ARCHITECTURE.md`'s target row for tuning values changes when this is
  built.
- Backlog: #147 is answered; #194 (closed) builds this, and #195 (closed) holds phase 3's ADR.
- Glossary: *Tuning value* and *Tuning group* added, and *Recording*'s header
  lists the tuning values.
