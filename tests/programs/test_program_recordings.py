"""Each program records its run (ADR-0088): its name, adapter, arguments and tuning values (ADR-0115), and what
each tick saw."""

from collections.abc import Callable
from pathlib import Path

import pytest

from crazyflie_behavior.programs import bench, failsafe, hover, rescue_landing
from crazyflie_behavior.programs.tuning_values import SharedFlightTuning
from crazyflie_behavior.recording.encoding import Recording, read_recording
from crazyflie_behavior.timing.clock import Clock, SimClock

SHARED_GROUP_NAMES = [group.NAME for group in SharedFlightTuning().get_groups()]
"""The tuning groups every run records, before its program's own (ADR-0115)."""


def the_recording(tmp_path: Path) -> Recording:
    [path] = (tmp_path / "recordings").glob("*.jsonl")
    return read_recording(path)


@pytest.mark.parametrize(
    ("main", "arguments", "program_name", "own_groups"),
    [
        (hover.main, ["--set", "hover_test.hover_duration=0.1"], "hover", ["hover_test"]),
        (failsafe.main, ["--fault-at", "hover"], "failsafe", ["failsafe_test", "forged_low_battery"]),
        (rescue_landing.main, [], "rescue_landing", ["rescue_landing"]),
    ],
    ids=["hover", "failsafe", "rescue landing"],
)
def test_each_flying_program_records_its_run_with_every_snapshot_and_its_attempts(
    main: Callable[..., int],
    arguments: list[str],
    program_name: str,
    own_groups: list[str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    sim_clock: Clock,
) -> None:
    monkeypatch.chdir(tmp_path)

    main(arguments, clock=sim_clock)

    recording = the_recording(tmp_path)
    assert recording.header.program == program_name
    assert recording.header.adapter == "mock"
    assert recording.header.arguments == tuple(arguments)
    assert [group.name for group in recording.header.tuning] == [*SHARED_GROUP_NAMES, *own_groups]
    assert recording.ticks
    assert all(tick.snapshot is not None for tick in recording.ticks)
    assert any(attempt for tick in recording.ticks for attempt in tick.attempts)
    assert recording.last_line is not None


def test_the_hover_program_records_the_take_off_height_it_flew(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sim_clock: Clock
) -> None:
    """Not the default height (ADR-0115)."""
    monkeypatch.chdir(tmp_path)

    hover.main(["--set", "hover_test.hover_duration=0.1", "--set", "hover_test.take_off_height=0.8"], clock=sim_clock)

    [hover_group] = [group for group in the_recording(tmp_path).header.tuning if group.name == "hover_test"]
    assert dict(hover_group.values)["take_off_height"] == 0.8


@pytest.mark.usefixtures("bench_interrupted_on_its_third_tick")
def test_the_bench_program_records_its_run_with_every_snapshot_and_no_attempts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sim_clock: SimClock
) -> None:
    monkeypatch.chdir(tmp_path)

    assert bench.main([], clock=sim_clock) == 0

    recording = the_recording(tmp_path)
    assert recording.header.program == "bench"
    assert recording.header.adapter == "mock"
    assert recording.header.arguments == ()
    assert [group.name for group in recording.header.tuning] == SHARED_GROUP_NAMES
    assert len(recording.ticks) == 4  # the stop request ends the run on the next tick
    assert all(tick.snapshot is not None and tick.attempts == () for tick in recording.ticks)
    assert recording.last_line is not None
