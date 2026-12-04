# Review queue

Decisions and review findings waiting for my next code review. `/decide`
and `/project-review` add to it as they go; `/review-packet` posts each
decision and finding as a comment on the review's pull request, then empties
all three lists.
One writer at a time (`CLAUDE.md`, "One writer").

## Decisions

One line each: date, ADR link, the choice in a few words.

- 2026-12-03, no ADR ([coding style](coding-style.md), "Module boundaries"): no global data; data that changes belongs to a class, and a helper that keeps none needn't be in one.
- 2026-12-03, [ADR-0102](decisions/0102-connect-raises-while-a-link-is-still-open.md): `connect()` raises while a link is open, after a lost link too, in both adapters.
- 2026-12-03, [ADR-0103](decisions/0103-hover-is-always-a-relative-zero-go-to.md): `hover()` is always a relative zero `go_to`, keeping the current yaw.

## Project reviews

One line for each project review, even one that found nothing: date, what it
reviewed (a commit or range, or "uncommitted" and the files), its level, and
`fresh` if it ran.

- 2026-12-03, uncommitted (ADR-0102, ADR-0103, the drone status rename: `adapter.py`, `log_blocks.py`, `interface.py`, `mock_adapter.py` and their tests), high, `fresh`.

## Findings

One line each: date, `file:line`, the finding in a few words, its outcome
(fixed in `<hash>`, open, or the user's call).

- 2026-12-03, `src/crazyflie_behavior/drone/crazyflie/adapter.py:180`: the local `bitfield` named its type, not what it holds (Joe on PR 32, M-329). Fixed in `b777fb7`: `_wait_for_drone_status` returns a `DroneStatus` held in `drone_status`; the other raw values are `status_flags` (`adapter.py` 534, 650; `log_blocks.py` 280). Q-58 asks it from now on.
- 2026-12-03, `src/crazyflie_behavior/drone/crazyflie/adapter.py:445`: the raw status has two names, `status_flags` in the locals and `bitfield` in the setter, the `latest_status_bitfield` attribute and `drone_status_from_bitfield` (Q-58). Decided by Joe: `status_flags` everywhere (`latest_status_flags`, `drone_status_from_flags`). Fixed in `b777fb7`.
- 2026-12-03, `src/crazyflie_behavior/drone/crazyflie/adapter.py:306`: the hover comment's "after a stream" and the hover test's "our estimate" aren't glossary terms (Q-38). Fixed in `bef130b`: "after a setpoint stream", "Our position estimate arrives late".
- 2026-12-03, `src/crazyflie_behavior/drone/crazyflie/adapter.py:168`: the guard's comment says "orphan" and "the cleanup below" without naming the `except` branch. Fixed in `4d113df`: "lose track of the open link, and the except branch below would close it".
- 2026-12-03, `tests/drone/crazyflie/test_adapter_commands.py:114`: the hover test's name doesn't read as a sentence. Fixed in `bef130b`: `test_hover_is_a_relative_zero_go_to_with_or_without_a_position_estimate`.
- 2026-12-03, `src/crazyflie_behavior/drone/crazyflie/adapter.py:167`: a link close that raises in `connect()`'s `except` branch leaves later connects refused until `disconnect()`; no program retries today. Decided by Joe: left as it is, since it follows ADR-0102.
