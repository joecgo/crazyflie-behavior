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

- 2026-12-08, [ADR-0114](decisions/0114-the-link-close-has-a-5-s-time-limit-and-past-it-is-abandoned-with-a-warning.md), `link.py:134`: the link close runs through `run_with_time_limit` with a 5 s limit; past it, a warning and the close abandoned, never retried or raised.
- 2026-12-08, [ADR-0114](decisions/0114-the-link-close-has-a-5-s-time-limit-and-past-it-is-abandoned-with-a-warning.md), `test_adapter_connect.py:527`, decided while building (my call): no test of a stuck close in connect()'s cleanup; it caught no planted bug the disconnect test missed (ADR-0108).
- 2026-12-08, [ADR-0114](decisions/0114-the-link-close-has-a-5-s-time-limit-and-past-it-is-abandoned-with-a-warning.md), `link.py:138` and `time_limit.py:37`, decided while building (my call): the warning's "Abandoned: the drone is on the floor, and the radio is freed when the program exits.", and the helper thread named `time limit: <step>`, not `connect: <step>`.
- 2026-12-08, backlog #132, `test_adapter_connect.py:582` and the landing and take-off tests' `BoundedSimClock`: they fail the test with `pytest.fail`, not an `AssertionError`, which connect()'s cleanup and the landing at disconnect catch (the row's own fix).
- 2026-12-09, [ADR-0114](decisions/0114-the-link-close-has-a-5-s-time-limit-and-past-it-is-abandoned-with-a-warning.md), `link.py:152`: a close counts as done however it ends: a `finally` clears the link around both closes, so `disconnect()` never closes it again, and a close that fails with its own error isn't retried (Joe's call on the project review's first finding).
- 2026-12-09, [ADR-0114](decisions/0114-the-link-close-has-a-5-s-time-limit-and-past-it-is-abandoned-with-a-warning.md), `link.py:24` and `:29`, `time_limit.py:77`, `test_adapter_connect.py:503`, decided while building (my call): `OPEN_LINK_TIME_LIMIT` and `CLOSE_LINK_TIME_LIMIT` (were `LINK_TIME_LIMIT` and `CLOSE_TIME_LIMIT`), the parameter `advice` (was `what_to_check`), `link_close_held_past_its_time_limit`, and the glossary's new *Abandoned call*.
- 2026-12-09, [ADR-0114](decisions/0114-the-link-close-has-a-5-s-time-limit-and-past-it-is-abandoned-with-a-warning.md), `test_adapter_connect.py:553` and `:573`, decided while building (my call): two tests that a close cut short by the interrupt signal leaves `disconnect()` nothing to do, through cflib's close and through closing only the radio link.

## Project reviews

One line for each project review, even one that found nothing: date, what it
reviewed (a commit or range, or "uncommitted" and the files), its level, and
`fresh` if it ran.

- 2026-12-08, uncommitted: ADR-0114's build and the test clocks' `pytest.fail` (`link.py`, `time_limit.py`, `tests/architecture/test_blocking_call_rules.py`, `tests/drone/crazyflie/test_adapter_connect.py`, `test_adapter_landing.py`, `test_adapter_take_off.py`) with their records; max, run inline at Joe's choice (no `/code-review` subagents); `fresh`. 17 findings; seven of the fresh read's 19 points left out (six on lines the change didn't touch, one judged fine).

## Findings

One line each: date, `file:line`, the finding in a few words, its outcome
(fixed in `<hash>`, open, or the user's call).

- 2026-12-08, `link.py:146`: a Ctrl+C during connect()'s cleanup close cuts it short and leaves the link to close, so `run_tick_loop`'s `disconnect()` closes it again while the first close may still run; no ADR records it. Joe's call: a close counts as done however it ends (a `finally`); fixed, uncommitted, with two tests.
- 2026-12-08, `link.py:166`: the radio-only close still joins cflib's radio thread with no time limit, and no backlog row tracks it (pre-existing). Fixed, uncommitted: backlog #193.
- 2026-12-08, [ADR-0114](decisions/0114-the-link-close-has-a-5-s-time-limit-and-past-it-is-abandoned-with-a-warning.md) line 17: "By then the interrupt signal is a stop request" is wrong for connect()'s cleanup (`start_up.py:359`). Fixed, uncommitted.
- 2026-12-08, [ADR-0114](decisions/0114-the-link-close-has-a-5-s-time-limit-and-past-it-is-abandoned-with-a-warning.md) line 53: "a test clock's `AssertionError`" is out of date; the test clocks now call `pytest.fail` (Q-35). Fixed, uncommitted.
- 2026-12-08, `verified-facts.md:68`: `syncCrazyflie.py` 122-128 should be 123-129, and pyusb's `USBTimeoutError` isn't a `TimeoutError` (`usb/core.py` 288, 307) (Q-01). Fixed, uncommitted.
- 2026-12-08, `link.py:30`: the close's 1 s wait for cflib's packet handler has no facts-register row, and ADR-0114 names no file for the close's waits (Q-01). Fixed, uncommitted.
- 2026-12-08, `decision-backlog.md:27`: #25 names only the connect time limits, not the close's (Q-49). Fixed, uncommitted.
- 2026-12-08, `test_adapter_connect.py:497`: the expected warning copies `CLOSE_TIME_LIMIT`'s 5 s (Q-47). Fixed, uncommitted: built from the constant.
- 2026-12-08, `link.py:138`: `what_to_check` gets what happened, not something to check. Fixed, uncommitted: `advice`.
- 2026-12-08, `link.py:127`, `:138`, `:141`, `:144` and `:30`: "abandoned", "the radio", "radio thread", "test clock" and "packet handler" aren't glossary terms (Q-38). Fixed, uncommitted: the glossary's *Abandoned call* (Joe's wording), Crazyradio, sim clock, and the rest reworded.
- 2026-12-08, `link.py:30`: `CLOSE_TIME_LIMIT`'s docstring quotes cflib's waits, unseen here, and not the wait with no end; point to ADR-0114. Fixed, uncommitted.
- 2026-12-08, `link.py:136` and `test_adapter_connect.py:504`: "a lost link can leave its wait with no end" reads as any close after a lost link; only a loss during the close can (Q-02). Fixed, uncommitted.
- 2026-12-08, `link.py:141` and `test_adapter_connect.py:541`: "the same radio thread" points to a wait inside cflib that the reader can't see. Fixed, uncommitted.
- 2026-12-08, `link.py:29`: `CLOSE_TIME_LIMIT` bounds only cflib's full close, and beside it `LINK_TIME_LIMIT` reads as the whole link's limit. Fixed, uncommitted: `CLOSE_LINK_TIME_LIMIT` and `OPEN_LINK_TIME_LIMIT`.
- 2026-12-08, `test_adapter_connect.py:503` and `:527`: `link_close_that_never_returns` returns, and the test checks only the radio link, not "nothing after it". Fixed, uncommitted: `link_close_held_past_its_time_limit` and `..._and_no_radio_only_close_after_it`.
- 2026-12-08, `time_limit.py:37`: the helper thread is named for the time limit, not the step it runs (a name Joe kept today). Kept: Joe's name from 2026-12-08.
- 2026-12-08, `test_adapter_connect.py:585` and the landing and take-off clocks: the docstrings don't say `pytest.fail` raises a `BaseException`, and connect's reason needs a lost link. Fixed, uncommitted.
