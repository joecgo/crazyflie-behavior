"""The one-off converter from format version 2 recordings to version 3 (ADR-0121).

tools/ isn't a package that project code or tests import, so the script is loaded from its path. The version 2
recording here is the version 2 golden file (ADR-0089), kept when version 3 replaced it.
"""

import importlib.util
import json
import shutil
from collections.abc import Callable
from pathlib import Path
from types import ModuleType

import pytest

from crazyflie_behavior.recording.encoding import read_recording

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "tools" / "convert_recordings_v2_to_v3.py"
VERSION_2 = Path(__file__).resolve().parent / "format_v2_recording.jsonl"


def load_script() -> ModuleType:
    specification = importlib.util.spec_from_file_location("convert_recordings_v2_to_v3", SCRIPT)
    assert specification is not None
    assert specification.loader is not None
    module = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def script() -> ModuleType:
    return load_script()


def json_lines(path: Path) -> list[dict[str, object]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


@pytest.fixture
def recording(tmp_path: Path) -> Path:
    """A copy of the version 2 recording, in a folder of its own."""
    folder = tmp_path / "recordings"
    folder.mkdir()
    return Path(shutil.copy(VERSION_2, folder / "2026-12-15_hover.jsonl"))


def test_converting_the_recordings_folder_gives_version_3_recordings_marked_converted_with_every_value_kept(
    script: ModuleType, recording: Path
) -> None:
    second = Path(shutil.copy(recording, recording.with_name("2026-12-15_bench.jsonl")))
    before = json_lines(recording)

    assert script.main([str(recording.parent)]) == 0  # the folder, as the command runs it

    for path in (recording, second):
        converted = read_recording(path)
        assert converted.header.converted_from == "format version 2"
        assert all(tick.take_off_and_landing_events == () for tick in converted.ticks)
    [header_before, *rest_before] = before
    [header_after, *rest_after] = json_lines(recording)
    # The code version and tuning values above all: they say what flew.
    assert header_after.pop("converted_from") == "format version 2"
    assert header_after == {**header_before, "format_version": 3}
    for line_before, line_after in zip(rest_before, rest_after, strict=True):
        assert line_after.pop("take_off_and_landing_events", []) == []
        assert line_after == line_before


def test_converting_twice_leaves_a_version_3_recording_unchanged(script: ModuleType, recording: Path) -> None:
    script.main([str(recording)])
    once = recording.read_bytes()

    assert script.main([str(recording)]) == 0

    assert recording.read_bytes() == once


def test_a_cut_off_final_line_is_kept_and_left_out_by_the_reader_as_before(script: ModuleType, recording: Path) -> None:
    lines = recording.read_text(encoding="utf-8").splitlines()
    cut_off = lines[2][: len(lines[2]) // 2]
    recording.write_text("\n".join([*lines[:2], cut_off]) + "\n", encoding="utf-8")

    assert script.main([str(recording)]) == 0

    assert recording.read_text(encoding="utf-8").splitlines()[-1] == cut_off
    assert len(read_recording(recording).ticks) == 1


type Change = Callable[[list[str]], list[str]]
"""Turns a recording's lines into ones the converter should refuse."""


def at_version_1(lines: list[str]) -> list[str]:
    return [lines[0].replace('"format_version":2', '"format_version":1'), *lines[1:]]


def with_a_header_key_too_many(lines: list[str]) -> list[str]:
    return [lines[0].replace('"program":', '"extra":0,"program":'), *lines[1:]]


def with_a_tick_key_too_many(lines: list[str]) -> list[str]:
    return [lines[0], lines[1].replace('"lateness":', '"extra":0,"lateness":'), *lines[2:]]


def with_an_unknown_line(lines: list[str]) -> list[str]:
    return [lines[0], '{"kind":"something_else"}', *lines[1:]]


def with_a_bad_line_in_the_middle(lines: list[str]) -> list[str]:
    return [lines[0], "{not json", *lines[1:]]


@pytest.mark.parametrize(
    "change",
    [
        at_version_1,
        with_a_header_key_too_many,
        with_a_tick_key_too_many,
        with_an_unknown_line,
        with_a_bad_line_in_the_middle,
    ],
)
def test_anything_but_a_version_2_recording_is_left_unchanged_and_fails_the_run(
    script: ModuleType, recording: Path, change: Change
) -> None:
    lines = recording.read_text(encoding="utf-8").splitlines()
    recording.write_text("\n".join(change(lines)) + "\n", encoding="utf-8")
    before = recording.read_bytes()

    assert script.main([str(recording)]) == 1

    assert recording.read_bytes() == before
    assert not list(recording.parent.glob("*.converting*"))
