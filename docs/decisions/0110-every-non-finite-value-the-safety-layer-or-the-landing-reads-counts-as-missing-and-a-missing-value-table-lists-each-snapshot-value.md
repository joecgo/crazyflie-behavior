# 0110: Every non-finite value the safety layer or the landing reads counts as missing, and a missing-value table lists each snapshot value

- **Status:** Accepted. Amends [ADR-0030](0030-minimal-safety-layer-for-first-flight.md)
  (the pre-check also fails on a down range distance that isn't finite),
  [ADR-0054](0054-a-fresh-estimate-for-every-take-off.md) (a velocity
  uncertainty that isn't finite counts as missing in the in-flight check and
  the take-off rule, and a down range distance that isn't finite doesn't read
  the floor) and [ADR-0019](0019-final-descent-when-touchdown-unconfirmed.md)
  (in the landing, such a distance breaks the touchdown hold and doesn't set
  the final descent's time limit).
- **Date:** 2026-12-07
- **Origin:** Mixed. The table is C9 item 5 of the
  2026-11-13 codebase review, kept by Joe on 2026-11-21. Counting both values
  as missing, and judging the table's take-off through the safety layer:
  recommendations Joe accepted on 2026-12-07. Requiring a not-finite row
  for each value: an AI recommendation from the project review, accepted the
  same day. The landing's fix, also from the project review: fixing it now
  rather than as a backlog row before #159 (closed), and keeping it in this ADR, were
  Joe's; dropping the value in `get_fresh_down_distance()` was an AI
  recommendation accepted.

## Context

Filling in the missing-value table (backlog #182, closed) by reading the pre-check
and the take-off rule found three values that weren't finite but still
counted as safe. The take-off rule read a NaN down range distance as the
floor. The in-flight check passed a velocity uncertainty of −∞. The take-off
rule took +∞ as no flow and −∞ as flow. And the pre-check checked only the
down range's age, not its distance. ADR-0030 counts a non-finite position
estimate or battery voltage as missing, and `CLAUDE.md` says any non-finite
value is unsafe. The Crazyflie adapter can't produce these values, but the
mock or a simulator can.

The project review of this work found the same pattern in the Crazyflie
adapter's landing. The touchdown detector tested `distance >
TOUCHDOWN_DOWN_RANGE`, false for NaN, so a NaN down range started the
touchdown hold and could stop the motors in the air, and a +∞ distance made
the final descent's time limit infinite. A mock or simulator that runs this
code (#159, closed) could produce them.

## Options considered

- **The down range distance:** counts as missing (the pre-check fails, and a
  take-off or estimate reset is refused); refused by the floor check only; or
  recorded as it is.
- **The velocity uncertainty:** any non-finite value counts as missing; only
  −∞ does (+∞ stays no flow); or recorded as it is.
- **The table's take-off column:** a take-off request through the safety layer,
  pre-check first, as on the drone; or the take-off rule alone, which would
  show the values it leaves to the pre-check.
- **The landing's down range** (from the project review): fix it now, or a
  backlog row before #159 (closed); in `get_fresh_down_distance()`, which every down range
  read in the take-off and landing code goes through, or at each comparison.

## Decision

- **A down range distance that isn't finite counts as missing:** the
  pre-check fails, and the floor check (take-off and estimate reset) doesn't
  read it as the floor.
- **A velocity uncertainty that isn't finite counts as missing:** the
  in-flight check fails, and a take-off is refused, as for NaN before.
- **The landing counts a down range distance that isn't finite as missing:**
  `get_fresh_down_distance()` drops it, as it drops a missing, stale or invalid
  reading. So it breaks the touchdown hold, stays out of the final descent's
  time limit, and at the start of the final descent gives the high-level
  descent, not the level one (ADR-0099). The initial climb's own finite check
  goes, since the helper covers it.
- **The missing-value table** (`tests/safety/test_missing_value_table.py`)
  lists, for each snapshot value, what the pre-check (on the floor and in
  flight) and a take-off request through the safety layer do when it's
  missing, stale or not finite. A completeness test fails when a snapshot
  field has no row and no listed reason, or a value lacks a missing, a stale
  or a not-finite row with no listed reason (`drone_status` is flags, never a
  number). `time`, `dt` and the two flags are listed with their reasons.

The same rule now holds for every value the safety layer reads but one: the
previous battery voltage counts whatever its age, since ADR-0069 compares the
two latest readings received. The table is the place to see it.

## Failure modes

- **Inputs:** a non-finite down range distance fails the pre-check, as a
  missing one does: in flight the failsafe lands, and on the floor the flight
  ends for good. A non-finite velocity uncertainty fails the pre-check in
  flight and starts the failsafe landing; on the floor it refuses a take-off,
  which can be requested again. In a landing, a non-finite down range counts
  as no reading: the hold starts over, and the time limit comes from the
  finite readings, or `HEIGHT_IF_UNKNOWN` without one.
- **Never:** a take-off approved, or the pre-check passed, on a value it reads
  that is missing, stale or not finite, except a stale previous battery
  voltage (ADR-0069). The motors stopped because of a down range distance
  that isn't finite.
- **Backups:** the floor check refuses a NaN or missing down range on its
  own, behind the pre-check. The table can't see that through the safety
  layer, so the existing floor test checks the take-off rule alone for both.
  In the landing, the final descent's time limit, now always finite.

## Consequences

- A new snapshot field must get a missing, a stale and a not-finite row in the
  table (or a reason) before the tests pass, so a new reading can't skip the
  question.
- The table overlaps the safety layer's existing tests, which stay. The floor
  test gains two refused cases, a NaN distance and a missing down range: no new
  test function, at Joe's wish to keep the tests lean.
- New failure and refusal reasons: "down range distance isn't finite" and
  "velocity uncertainty isn't finite" (this replaces "isn't a number").
- One place decides what a usable down range distance is for the take-off and
  landing code. The test of `get_fresh_down_distance()` gains a NaN and an
  infinite case.
- Glossary: *Safety pre-check* and *Take-off rule* reworded; *Missing-value
  table* added.
