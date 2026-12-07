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

- 2026-12-06, [ADR-0106](decisions/0106-shared-test-code-goes-in-a-plain-module-beside-its-tests-imported-by-its-path.md), no code yet (#158): shared test code goes in a plain module beside its tests, imported by its path; the cflib fake is `tests/fake_cflib.py`, its fixtures in `tests/conftest.py`.
- 2026-12-06, [ADR-0107](decisions/0107-the-shared-cflib-fake-grows-from-connects-fake-with-a-plain-parent-mock.md), no code yet (#158): the shared fake grows from connect's `FakeCflib` under a plain parent mock, so the connect tests and the stored transcripts don't change.
- 2026-12-06, [ADR-0107](decisions/0107-the-shared-cflib-fake-grows-from-connects-fake-with-a-plain-parent-mock.md), `tests/fake_cflib.py:157` (#158): the fake's `before_each_packet` hook and `timestamp_ms` (1000 unless set), where the transcripts' fake drone writes its samples and clock time; decided while building (my call).
- 2026-12-06, [ADR-0107](decisions/0107-the-shared-cflib-fake-grows-from-connects-fake-with-a-plain-parent-mock.md), `tests/drone/crazyflie/test_adapter_connect.py:868` (#158): `ValueArrivesAtTheDeadlineClock` ignores clock reads during a sleep, now that the shared clock streams after each wait; decided while building (my call).
- 2026-12-06, [ADR-0107](decisions/0107-the-shared-cflib-fake-grows-from-connects-fake-with-a-plain-parent-mock.md), no code (`drafts/158-plants/`) (#158): the before-and-after plants are 205 made by a script (each condition negated, each comparison flipped), plus a time-limit plant by hand for each limit the rewritten files test; decided while building (my call).
- 2026-12-06, [ADR-0106](decisions/0106-shared-test-code-goes-in-a-plain-module-beside-its-tests-imported-by-its-path.md), `tests/architecture/test_import_rules.py:213`: the no-`test_*`-import rule checks every part of every module and name a statement imports, in `src/`, `tests/`, `tools/` and `analysis/`; Claude's detail.
- 2026-12-06, [ADR-0107](decisions/0107-the-shared-cflib-fake-grows-from-connects-fake-with-a-plain-parent-mock.md), `tests/drone/crazyflie/test_adapter_transcripts.py:39` (#158): the transcripts' rename is two patterns, used for call names and arguments alike (`SyncCrazyflie().cf` as `Crazyflie()`, and `SyncCrazyflie().` dropped before a log block), where the ADR says three rules; Claude's detail.
- 2026-12-06, [ADR-0107](decisions/0107-the-shared-cflib-fake-grows-from-connects-fake-with-a-plain-parent-mock.md), `tests/drone/crazyflie/test_adapter_commands.py:109` (#158): the hover test's "without a position estimate" case is dropped: it caught no planted bug of its own (ADR-0097), and a real `connect()` leaves an estimate; decided while building (my call).
- 2026-12-06, [ADR-0107](decisions/0107-the-shared-cflib-fake-grows-from-connects-fake-with-a-plain-parent-mock.md), `tests/drone/crazyflie/adapter_helpers.py:6` (#158): the status helper takes the supervisor's bit positions from cflib, with pyright's missing-stubs check off in that one file; decided while building (my call).
- 2026-12-06, [ADR-0107](decisions/0107-the-shared-cflib-fake-grows-from-connects-fake-with-a-plain-parent-mock.md), `tests/drone/crazyflie/test_adapter_telemetry.py:154` (#158): "status unknown until the first state arrives" is checked before connecting, since `connect()` waits for the status; Claude's detail.
- 2026-12-06, [ADR-0107](decisions/0107-the-shared-cflib-fake-grows-from-connects-fake-with-a-plain-parent-mock.md), `tests/fake_cflib.py:169` (#158): the names `send()`, `mark_calls()`, `call_names_since_mark()` and `calls_since_mark(name)` on the fake, and `send_state()`, `send_down_range()` and `status_flags()` in `tests/drone/crazyflie/adapter_helpers.py:43`; tests mark where the calls they check start in place of `reset_mock()`; decided while building (my call).
- 2026-12-07, [ADR-0107](decisions/0107-the-shared-cflib-fake-grows-from-connects-fake-with-a-plain-parent-mock.md), `tests/drone/crazyflie/test_take_off_and_landing.py:81` (#158): states no drone packet can produce (a non-finite down distance, a fresh distance with a stale velocity uncertainty, no velocity uncertainty at all) are tested on take-off and landing itself, fed built snapshots, in a new file named after its module; landing's three no-estimate tests join it; Joe's decision.
- 2026-12-07, [ADR-0107](decisions/0107-the-shared-cflib-fake-grows-from-connects-fake-with-a-plain-parent-mock.md), `tests/drone/crazyflie/test_adapter_take_off.py:49` (#158): "no fresh down range distance" is the deck's out-of-range reading (8 m), not `RangeReading.invalid()`, which the deck never sends; decided while building (my call).
- 2026-12-07, [ADR-0107](decisions/0107-the-shared-cflib-fake-grows-from-connects-fake-with-a-plain-parent-mock.md), `tests/drone/crazyflie/test_adapter_take_off.py:61` (#158): each adapter test file keeps its own bounded clock, built on the shared streaming clock, not one shared version; decided while building (my call).
- 2026-12-07, [ADR-0107](decisions/0107-the-shared-cflib-fake-grows-from-connects-fake-with-a-plain-parent-mock.md), `tests/drone/crazyflie/adapter_helpers.py:61` (#158): `send_down_range()` takes an optional velocity uncertainty, sent as both variances; Claude's detail.
- 2026-12-07, [ADR-0107](decisions/0107-the-shared-cflib-fake-grows-from-connects-fake-with-a-plain-parent-mock.md), `tests/fake_cflib.py:162` (#158): `muted_blocks`, a set like `silent_blocks`: streaming skips a muted block so its values age, and `send()` still sends one; kept as built (my call).
- 2026-12-07, [ADR-0107](decisions/0107-the-shared-cflib-fake-grows-from-connects-fake-with-a-plain-parent-mock.md), `tests/drone/crazyflie/test_adapter_landing.py:702` (#158): the floor-error test reaches a drone on the floor by a take-off that never left it, with the take-off log on, then a land that just stops the motors; it no longer catches plants #116 and #118, which connect and the transcripts do; kept as built (my call).
- 2026-12-07, [ADR-0107](decisions/0107-the-shared-cflib-fake-grows-from-connects-fake-with-a-plain-parent-mock.md), `tests/drone/crazyflie/test_adapter_landing.py:966` (#158): "shutdown without a motor stop" uses a stale status (the state block muted), since `connect()` always leaves one; kept as built (my call).
- 2026-12-07, [ADR-0107](decisions/0107-the-shared-cflib-fake-grows-from-connects-fake-with-a-plain-parent-mock.md), `tests/drone/crazyflie/test_take_off_and_landing.py:137` (#158): the three no-estimate landing tests start from `take_over_flight()`, not a climb; plant #144 is caught by take-off and the transcripts; kept as built (my call).
- 2026-12-07, [ADR-0107](decisions/0107-the-shared-cflib-fake-grows-from-connects-fake-with-a-plain-parent-mock.md), `tests/drone/crazyflie/test_adapter_landing.py:145` (#158): `sent_since_mark()` gives the fake's calls as `list[Any]`, so the landing helpers read their `args` and `kwargs` with no type ignores; the backup test lost its estimate parameter (the no-estimate case moved); ticks send only a down-range packet, as the old ones wrote only the down range; Claude's detail.
- 2026-12-07, [ADR-0107](decisions/0107-the-shared-cflib-fake-grows-from-connects-fake-with-a-plain-parent-mock.md), `tests/drone/test_commands_need_a_snapshot.py:49` (#158): each adapter factory takes the fake cflib, which the mock adapter's ignores, and the tests ask for the `fake_cflib` fixture; the file caught no plant before, so none was run; kept as built (my call).
- 2026-12-07, [ADR-0107](decisions/0107-the-shared-cflib-fake-grows-from-connects-fake-with-a-plain-parent-mock.md), `tests/drone/crazyflie/test_failsafe_with_the_crazyflie_adapter.py:1` (#158): moved from `tests/safety/`, since sending a status needs `send_state()`, whose bit positions come from cflib; Joe's decision.
- 2026-12-07, [ADR-0107](decisions/0107-the-shared-cflib-fake-grows-from-connects-fake-with-a-plain-parent-mock.md), `tests/drone/crazyflie/test_failsafe_with_the_crazyflie_adapter.py:56` (#158): the low battery is sent twice, since the low-battery limit needs two readings in a row (ADR-0069) and connect's 4.0 V reading is the one before; plants #36 and #37 are no longer caught there (the old empty mock's crash), take-off still catches them; Claude's detail.

## Project reviews

One line for each project review, even one that found nothing: date, what it
reviewed (a commit or range, or "uncommitted" and the files), its level, and
`fresh` if it ran.

- 2026-12-07: uncommitted, #158 step 3 (`adapter.py`'s test-only forwards
  and re-exports removed; the tests in `tests/drone/crazyflie/`,
  `test_snapshot_rules.py` and `test_hover_test.py` reach the parts). Low, no
  `fresh`, at Joe's call to save usage (`adapter.py` is tier 1). Two nits.

## Findings

One line each: date, `file:line`, the finding in a few words, its outcome
(fixed in `<hash>`, open, or the user's call).

- 2026-12-07: `docs/decisions/README.md:110`: ADR-0093, ADR-0106 and
  ADR-0107's Built cells and backlog row 158 still said the forwards remain.
  Fixed (uncommitted): both built, row 158 removed; ADR-0093's text kept as the record.
- 2026-12-07: `adapter.py`: tier 1 reviewed at low without `fresh`. Joe's
  call.


