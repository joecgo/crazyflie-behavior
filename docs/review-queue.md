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

## Project reviews

One line for each project review, even one that found nothing: date, what it
reviewed (a commit or range, or "uncommitted" and the files), its level, and
`fresh` if it ran.


## Findings

One line each: date, `file:line`, the finding in a few words, its outcome
(fixed in `<hash>`, open, or the user's call).


