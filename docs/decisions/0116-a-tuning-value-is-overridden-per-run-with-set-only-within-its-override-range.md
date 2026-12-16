# 0116: A tuning value is overridden per run with `--set`, only within its override range

- **Status:** Accepted. Amended 2026-12-11 (my call, in place rather than a new ADR): no backup check behind the override range. Ranges added 2026-12-11 (my call): the failsafe test's take-off height (0.4-1.0 m, ADR-0071's) and the forged low battery's hover before the fault (0 s or more). Reviewed at high, not max (2026-12-11, my call, for usage)
- **Date:** 2026-12-11
- **Origin:** Mixed. Refusing every value without a range, ranges only for
  the values a flag sets today, ranges with one or both bounds, building it
  in one change with phase 2, and dropping the old flags: mine (the last
  two overrode AI recommendations). `--set` and the range on the dataclass
  field: AI recommendations accepted.

## Context

[ADR-0115](0115-tuning-values-are-grouped-with-their-owners-passed-in-and-logged-at-start-up-and-in-the-recordings-header.md)
left per-run overrides (phase 3, backlog #195, closed) for their own ADR, after I'd
approved phases 1 and 2. Field testing needs them soon. Today only two
values can change per run, through flags of their own: `--take-off-height`
(0.4-1.0 m, [ADR-0071](0071-hover-program-sets-the-take-off-height.md)) and
`--hover-seconds` (zero or more). Ideas vetted: `drafts/phase-3-ideas.md`.

## Options considered

- **Order:** (A) decide phase 3 now, build and commit phase 2 alone, then
  phase 3; (B) both in one change and one review.
- **Flag:** (A) `--set GROUP.NAME=VALUE`, keeping the old flags as
  shorthand; (B) `--set` only; (C) a flag of its own per value.
- **Hover duration's range:** 0-60 s, 0-120 s, 0-30 s, or no maximum.
- **Where a range lives:** (A) on the value's dataclass field; (B) one
  table of every range.

## Decision

B, B, no maximum, A.

- **Refused by default.** A tuning value can be overridden only if its
  dataclass field has an **override range**: a lowest value, a highest, or
  both. Anything else is refused before connecting: a value without a range,
  one outside its range, one that isn't finite, an unknown group or name, or
  the same value given twice. It's refused, never clamped, so a run never
  flies a value nobody asked for.
- **`--set GROUP.NAME=VALUE`**, repeatable, is the only way. `--take-off-height`
  and `--hover-seconds` go: `--set hover_test.take_off_height=0.8`. This
  amends ADR-0071's flag; its range stays.
- **Ranges only for the values a flag set before this ADR:** the hover
  test's `take_off_height`, 0.4-1.0 m (ADR-0071), and `hover_duration`, 0 s
  or more with no maximum. Ranges are added one at a time, as a field test
  needs them: choosing a safe range can take tests or flights. Each range's
  docstring says where its bounds come from. A range is what a run accepts,
  not proof that a value is safe.
- **What's logged is what flew** (ADR-0115): the hover test's
  `default_hover_duration` becomes `hover_duration`, the duration the run
  flies. The log file marks each overridden value with its default.
- **Phases 2 and 3 are one change** with one review at max. This amends
  ADR-0115's order. The dump test still runs before any phase 3 edit.
- **Settled while writing (2026-12-11, my choices):** every program takes
  `--set`, unless that adds a lot of code to a program that doesn't need it.
  The recording's header keeps the value flown and its arguments show
  `--set`, so the format version stays 2. A default outside its own range
  fails at start-up. The group is always named. A refusal is a usage error
  (exit code 2). A missing bound is stored as infinity, and a range needs at
  least one bound.

## Failure modes

- **Inputs:** a mistyped or out-of-range override never reaches the drone:
  the program exits with the reason before connecting. A value inside its
  range flies as given.
- **Backups:** none (amended 2026-12-11, my call, in place rather than a new
  ADR): ADR-0115's check of a group's values when it's built was dropped, so
  the override range is the only check on a `--set` value. **Risk I
  accepted:** a range drawn too wide flies whatever it allows.
- **Never:** a value without a range changes for one run; a refused value is
  clamped; the log shows a value that didn't fly.
- **Always eventually:** unchanged. The safety layer's failsafes don't change.
  **Risk I accepted:** with no maximum, a typo like `600` for `60` hovers
  until the low-battery failsafe lands the drone, and over a long hover the
  position estimate drifts with no geofence yet (#8) to stop it reaching a
  wall.

## Consequences

- No phase-2-only commit to roll back to (risk I accepted with option B).
- Values depend on each other: `TAKE_OFF_TIME_LIMIT` is sized for the
  highest take-off height. A new range checks the values its own depends on.
- Field-test commands use `--set`; old test logs stay as history.
- Backlog: #195 answered; #196 (closed) builds this, in one change with #194 (closed).
- Glossary: *Override range* and *Tuning override* added.
