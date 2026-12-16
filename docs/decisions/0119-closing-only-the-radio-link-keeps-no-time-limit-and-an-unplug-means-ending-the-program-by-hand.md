# 0119: Closing only the radio link keeps no time limit, and an unplug means ending the program by hand

- **Status:** Accepted. Leaves out of [ADR-0114](0114-the-link-close-has-a-5-s-time-limit-and-past-it-is-abandoned-with-a-warning.md)'s time limit the close it didn't cover. Answers backlog #193 (closed).
- **Date:** 2026-12-15
- **Origin:** AI recommendation overridden: the AI recommended the same 5 s limit; leaving the code and writing the steps down is my choice.

## Context

While the drone may be flying, only the radio link is closed (ADR-0038):
`close_radio_link_only()`, which joins cflib's radio thread with no time
limit. [Airworthy 1](../field-testing/sessions/2026-12-15-airworthy-1.md)'s
unplug probe showed what an unplugged Crazyradio answers on Joe's laptop, in
three pulls: 3 `USBError`s, then reads of 0 bytes. cflib doesn't catch an
empty read: its Shared Radio thread ends with an `IndexError`, and the radio
thread waits for it forever (facts register). Reproduced on 2026-12-15 with
cflib's real threads over a fake dongle giving those answers
(`drafts/a1/unplug_hang.py`, not in the repository): the second command after
the unplug took 2 s and reported the lost link, and the close hadn't returned
after 10 s.

## Options considered

- **A. The 5 s limit of ADR-0114** around `link.close()`: the program ends by
  itself and frees the Crazyradio. A stuck helper thread until it exits.
- **B. Leave it, and write the steps down:** no change to the Crazyflie
  adapter, but someone has to remember them while a drone hovers.

## Decision

B. The code stays. `docs/field-testing/README.md` says what to do: end the
hung program first, then plug the Crazyradio in and run the rescue landing.

## Failure modes

- **Inputs:** the close reads none. It hangs only once cflib's Shared Radio
  thread has ended, which an unplug on Windows does.
- **Backups:** the rescue landing and `tools/emergency_stop.py` both need the
  Crazyradio, which the hung program may still hold, so neither is sure to
  work until that program has ended.
- **Never:** the hang doesn't touch the drone. Nothing reaches it while the
  Crazyradio is out, whatever the program does.
- **Always eventually (risk accepted):** the program does *not* end by
  itself, and Ctrl+C can't end the wait on Windows (ADR-0029). The drone
  keeps its high-level hover until someone ends the program and runs the
  rescue landing, or the battery runs out.

## Consequences

- Nothing to build. The steps are in the field-testing README ("If a program
  dies with the drone in the air").
- `connect()`'s cleanup and the last-resort landing (ADR-0084) use the same
  close, so they can hang the same way.
- No glossary change.
