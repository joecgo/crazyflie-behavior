"""One-off: convert format version 2 recordings to version 3 (ADR-0121).

Version 3 adds each tick's take-off and landing events and the header's converted mark. A version 2 recording
has no events to add, so each tick gets an empty list, and the header is marked as converted from format
version 2, so the recording never reads as a run where no take-off or landing event happened. Everything else
is copied as it is, including each header's code version and tuning values.

The reader refuses version 2, so this script reads those lines itself, as plain JSON, and checks that each has
exactly version 2's keys. It then checks its output by reading it back with the version 3 reader, and only then
replaces the file. A file already at version 3 is left alone, so running it twice is harmless. A file at any other
version, or one that fails a check, is left unchanged and the script exits with status 1.

A plain file's final line that isn't whole JSON was cut off during its run; it is copied unchanged, and the reader
leaves it out as before. Compressed files (`.jsonl.gz`) stay compressed.

Run from the repository root, on the recordings folder or on single files:
    .venv\\Scripts\\python tools\\convert_recordings_v2_to_v3.py recordings
"""

import argparse
import gzip
import json
import sys
import zlib
from collections.abc import Iterable
from pathlib import Path
from typing import cast

from crazyflie_behavior.recording.encoding import FORMAT_VERSION, read_recording

FROM_VERSION = 2
TO_VERSION = 3
CONVERTED_FROM = "format version 2"
"""The header's converted mark (ADR-0121)."""

HEADER_KEYS = ("kind", "format_version", "code_version", "program", "adapter", "arguments", "tuning")
"""Version 2's header keys, in the order the recorder wrote them."""
TICK_KEYS = (
    "kind",
    "tick_number",
    "snapshot",
    "requests",
    "pre_check_failures",
    "replaced_requests",
    "flight_end_reason",
    "lateness",
    "work_time",
)
"""Version 2's tick keys, in the order the recorder wrote them."""
LAST_LINE_KEYS = ("kind", "error")


class ConversionError(ValueError):
    """A file this script won't convert; it is left unchanged."""


def _read_text(path: Path) -> str:
    """Bytes decoded as they are, with no newline translation (CLAUDE.md rule 11)."""
    if path.suffix == ".gz":
        with gzip.open(path, "rb") as file:
            return file.read().decode("utf-8")
    return path.read_bytes().decode("utf-8")


def _write_text(path: Path, text: str) -> None:
    if path.name.endswith(".gz"):
        with gzip.open(path, "wt", encoding="utf-8", newline="\n") as file:
            file.write(text)
    else:
        path.write_bytes(text.encode("utf-8"))


def _encode_line(line: dict[str, object]) -> str:
    """As the recorder writes a line (ADR-0034)."""
    return json.dumps(line, allow_nan=False, separators=(",", ":"))


def _refuse_constant(name: str) -> object:
    """The recorder never writes NaN or Infinity as JSON: a non-finite float is a string (ADR-0087)."""
    raise ValueError(f"{name} in a line: not a recording's JSON")


def _parse_object(line: str) -> dict[str, object] | None:
    """A line's JSON object, or None for JSON that isn't one. Raises json.JSONDecodeError for a line that isn't
    JSON, and ValueError for NaN or Infinity."""
    value: object = json.loads(line, parse_constant=_refuse_constant)
    if not isinstance(value, dict):
        return None
    return cast("dict[str, object]", value)  # a JSON object's keys are always strings


def _check_keys(line: dict[str, object], keys: tuple[str, ...], what: str, path: Path) -> None:
    if set(line) != set(keys):
        raise ConversionError(f"A version {FROM_VERSION} {what} has keys {sorted(line)}, not {sorted(keys)}: {path}")


def convert_header(header: dict[str, object], path: Path) -> dict[str, object]:
    _check_keys(header, HEADER_KEYS, "header", path)
    converted = {key: header[key] for key in HEADER_KEYS}
    converted["format_version"] = TO_VERSION
    converted["converted_from"] = CONVERTED_FROM
    return converted


def convert_tick(tick: dict[str, object], path: Path) -> dict[str, object]:
    _check_keys(tick, TICK_KEYS, "tick", path)
    converted: dict[str, object] = {}
    for key in TICK_KEYS:
        converted[key] = tick[key]
        if key == "replaced_requests":
            converted["take_off_and_landing_events"] = []  # none were recorded in version 2
    return converted


def convert_text(text: str, path: Path) -> str:
    """Version 2 text as version 3 text. Raises ConversionError for anything but a version 2 recording."""
    lines = [line for line in text.split("\n") if line]
    if not lines:
        raise ConversionError(f"No header: {path}")
    try:
        header = _parse_object(lines[0])
    except json.JSONDecodeError:
        raise ConversionError(f"The header isn't JSON: {path}") from None
    if header is None or header.get("kind") != "header":
        raise ConversionError(f"A recording starts with its header: {path}")
    if header.get("format_version") != FROM_VERSION:
        raise ConversionError(f"Format version {header.get('format_version')!r}, not {FROM_VERSION}: {path}")
    out = [_encode_line(convert_header(header, path))]
    for index, line in enumerate(lines[1:], start=1):
        try:
            fields = _parse_object(line)
        except json.JSONDecodeError:
            if index == len(lines) - 1 and path.suffix != ".gz":
                out.append(line)  # cut off during its run: the reader leaves it out, as before
                break
            raise ConversionError(f"Line {index + 1} isn't JSON: {path}") from None
        kind = None if fields is None else fields.get("kind")
        if fields is not None and kind == "tick":
            out.append(_encode_line(convert_tick(fields, path)))
        elif fields is not None and kind == "last_line":
            _check_keys(fields, LAST_LINE_KEYS, "last line", path)
            out.append(_encode_line(fields))
        else:
            raise ConversionError(f"Not a recording's line: kind {kind!r} on line {index + 1} of {path}")
    return "\n".join(out) + "\n"


def convert_file(path: Path) -> bool:
    """Convert one recording in place. Returns False for one already at version 3. Raises ConversionError, leaving
    the file unchanged, for anything else that isn't a whole version 2 recording, or whose output the reader
    refuses."""
    text = _read_text(path)
    try:
        first = _parse_object(text.split("\n", 1)[0])
    except json.JSONDecodeError:
        raise ConversionError(f"The header isn't JSON: {path}") from None
    if first is not None and first.get("format_version") == TO_VERSION:
        return False
    converted = convert_text(text, path)
    suffixes = "".join(path.suffixes[-2:]) if path.name.endswith(".jsonl.gz") else path.suffix
    checked = path.with_name(path.name.removesuffix(suffixes) + ".converting" + suffixes)
    try:
        _write_text(checked, converted)
        try:
            recording = read_recording(checked)
        except ValueError as error:
            raise ConversionError(f"The version {TO_VERSION} reader refuses the converted {path}: {error}") from error
        if recording.header.converted_from != CONVERTED_FROM:
            raise ConversionError(f"The converted header lost its mark: {path}")
        checked.replace(path)
    finally:
        # Whatever stopped the conversion, no half-made file is left beside the recording.
        checked.unlink(missing_ok=True)
    return True


def find_recordings(paths: Iterable[Path]) -> list[Path]:
    """The recordings among `paths`: each file named, and each recording file in each folder named."""
    found: list[Path] = []
    for path in paths:
        if path.is_dir():
            found.extend(sorted([*path.glob("*.jsonl"), *path.glob("*.jsonl.gz")]))
        else:
            found.append(path)
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0] if __doc__ else None)
    parser.add_argument("paths", nargs="+", type=Path, help="recording files, or folders of them")
    arguments = parser.parse_args(argv)
    if FORMAT_VERSION != TO_VERSION:
        print(f"This code reads format version {FORMAT_VERSION}, not {TO_VERSION}: this script is out of date.")
        return 1
    converted = already = failed = 0
    for path in find_recordings(arguments.paths):
        try:
            if convert_file(path):
                converted += 1
            else:
                already += 1
        except (ValueError, OSError, EOFError, zlib.error) as error:  # ValueError: ConversionError, bad UTF-8, NaN
            failed += 1
            print(f"Not converted, left unchanged: {error}")
    print(f"Converted {converted}; already version {TO_VERSION}: {already}; not converted: {failed}.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
