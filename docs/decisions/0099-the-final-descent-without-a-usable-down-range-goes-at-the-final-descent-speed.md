# 0099: The final descent without a fresh down range distance goes at the final descent speed

- **Status:** Accepted. Amends [ADR-0019](0019-final-descent-when-touchdown-unconfirmed.md): its slow descent's 0.1 m/s placeholder, and the risks stated at that speed. Amends [ADR-0084](0084-a-lost-link-is-an-error-and-the-firmware-land-is-a-last-resort.md): the last-resort landing's fixed time comes from a speed constant of its own.
- **Date:** 2026-12-03
- **Origin:** Mixed. The question, and dropping the slow speed so both final descents share one speed, were mine. 0.3 m/s, the level final descent's speed, was an AI recommendation accepted. Giving the landing approach its own speed constant, and retiring `VERTICAL_SPEED`, were mine; the names for its other two uses were an AI recommendation accepted.

## Context

Without a fresh down range distance as the final descent starts, the drone
goes down by one high-level move (ADR-0019), at `SLOW_DESCENT_SPEED`, 0.1 m/s.
ADR-0019 called that a placeholder to verify at the bench, and no reason for
it was recorded. The level final descent goes at 0.3 m/s (ADR-0072). A slow
descent leaves more time to drift while the down range, and with it the flow,
is off at low height.

## Options considered

- **A. Keep 0.1 m/s:** a gentler floor contact; the longest time to drift, and
  the longest final descent (22 s from an unknown height).
- **B. 0.3 m/s:** the level final descent's speed, as its own constant.
- **C. 0.2 m/s:** in between.
- **D. No slow speed:** both final descents use the final descent speed
  (`FINAL_DESCENT_SPEED`, 0.3 m/s).

## Decision

Option D. A descent with no fresh down range distance should be short, not slow: it
drifts for as long as it lasts. One speed for both final descents leaves one
number to tune, and the drone already touches down at it in every level final
descent.

Each part keeps a speed constant of its own, named for it, all 0.3 m/s:
`FINAL_DESCENT_SPEED` for both final descents, `LANDING_APPROACH_SPEED` for
the landing approach, `TAKE_OFF_HEIGHT_SPEED` for the move to a take-off
height, and `LAST_RESORT_LANDING_SPEED` for the last-resort landing's fixed
time (ADR-0084). The last three replace `VERTICAL_SPEED`, which timed all
three. Tuning one part's speed never moves another's. One `DESCENT_SPEED` for every descent
was considered and dropped.

## Failure modes

- **Inputs:** there's no fresh down range distance here, by definition. The time limit
  comes from the highest down reading in the last second, or 2.0 m without one
  (ADR-0019). A drone higher than that, or one trailing the move, still has
  the time limit's 2 s margin, which now covers 0.6 m at 0.3 m/s instead of
  0.2 m.
- **Backups:** the time limit needs no down range; it shares only the
  assumption that the drone follows the move's speed.
- **Never:** the motors stop above the floor before touchdown or the time
  limit: unchanged.
- **Always eventually:** the motors stop at the time limit: the time to come
  down from the highest down reading in the last second, or from 2.0 m
  without one, at 0.3 m/s, plus the 2 s margin. From 2.0 m that's about
  8.7 s after this final descent starts, not 22 s; a higher reading gives
  longer.

## Consequences

- `SLOW_DESCENT_SPEED` leaves `touchdown.py`. Take-off and landing's
  high-level final descent and its time limit use `FINAL_DESCENT_SPEED`.
- The landing approach's high-level move uses `LANDING_APPROACH_SPEED`, with
  or without a position estimate; the move to a take-off height,
  `TAKE_OFF_HEIGHT_SPEED`; the last-resort landing, `LAST_RESORT_LANDING_SPEED`,
  worked out where it's sent. Every use of a speed constant has a test that
  sets the constant to a speed unlike the others, and each is the only test
  a swap there fails.
- The floor contact with no fresh down range distance is three times faster than
  before: the same as every level final descent.
- Shutdown's landing from an unknown height blocks for about 16 s, not
  ADR-0019's 29 s: 7.7 s for the landing approach with its backup
  (ADR-0068), then 8.7 s for this final descent from 2.0 m. That isn't a
  bound: a down reading above 2.0 m lengthens the final descent's time
  limit, and closing the link then waits up to 4 s more, 1 s after the
  silence (ADR-0085) and up to 3 s for the drone to report not flying
  (ADR-0058).
- ADR-0019's first risk, that the drone really descends at the set speed, now
  reads at 0.3 m/s.
- Backlog #172 (closed) is settled. The glossary's *Final descent* drops "slow".
