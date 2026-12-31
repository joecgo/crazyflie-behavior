"""The recorder: writes one run's recording (ADR-0034, ADR-0087, ADR-0088).

The program starts it and has it write the last line. The tick step hands it one record per tick. The tick loop's
`on_tick_measured` makes it write the tick's line with the tick's timing. Everything runs on the tick's thread, one
write and a flush per line.

It never raises: its first error is logged with the stack trace, recording stops, and the flight goes on
(ADR-0020, ADR-0088).
"""

import json
import logging
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TextIO

from crazyflie_behavior.flight_state import FlightState, PhaseEndReason
from crazyflie_behavior.recording.encoding import (
    FORMAT_VERSION,
    CodeVersion,
    Json,
    LastLine,
    RecordedApproved,
    RecordedAttempt,
    RecordedBrokenRule,
    RecordedError,
    RecordedJudgedRequest,
    RecordedRefused,
    RecordedTick,
    RecordedVerdict,
    RecordingHeader,
    TuningGroupRecord,
    encode_header,
    encode_last_line,
    encode_tick,
)
from crazyflie_behavior.safety.approved_commands import Attempt, JudgedRequest, Verdict
from crazyflie_behavior.safety.requests import BrokenRule, FlightEndReason, Refused
from crazyflie_behavior.snapshot import Snapshot

logger = logging.getLogger(__name__)

GIT_TIME_LIMIT = 5.0
"""Seconds to wait for git at start-up. Past it, the code version is unknown."""

_SOURCE_FOLDER = Path(__file__).resolve().parent
"""Where git looks for the commit: the code's own folder, wherever the program runs from."""


def read_code_version(folder: Path = _SOURCE_FOLDER) -> CodeVersion:
    """The git commit and whether the tree is clean, from one git call before connecting (ADR-0088).

    Without git, outside a repository or after `GIT_TIME_LIMIT`, both are None and the log warns.
    """
    try:
        result = subprocess.run(
            ["git", "--no-optional-locks", "status", "--porcelain=v2", "--branch"],
            cwd=folder,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=GIT_TIME_LIMIT,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        logger.warning("Couldn't run git: the code version is unknown", exc_info=True)
        return CodeVersion(None, None)
    if result.returncode != 0:
        logger.warning("Git couldn't read the commit, so the code version is unknown: %s", result.stderr.strip())
        return CodeVersion(None, None)
    return make_code_version_from_git_status(result.stdout)


def make_code_version_from_git_status(status: str) -> CodeVersion:
    """From `git status --porcelain=v2 --branch`: a `# branch.oid` line, then one line per changed or untracked file."""
    commit: str | None = None
    is_tree_clean = True
    for line in status.splitlines():
        if line.startswith("# branch.oid "):
            object_name = line.removeprefix("# branch.oid ")
            commit = None if object_name == "(initial)" else object_name  # "(initial)": no commit yet
        elif line and not line.startswith("#"):
            is_tree_clean = False
    return CodeVersion(commit, is_tree_clean)


def _open_new_file(path: Path) -> TextIO:
    """A new file only, so a second run in the same second can't write into the first one's recording."""
    return path.open("x", encoding="utf-8", newline="\n")


def _make_recorded_broken_rules(broken_rules: tuple[BrokenRule, ...]) -> tuple[RecordedBrokenRule, ...]:
    return tuple(RecordedBrokenRule(broken_rule.rule.value, broken_rule.message) for broken_rule in broken_rules)


def _make_recorded_verdict(verdict: Verdict) -> RecordedVerdict:
    if isinstance(verdict, Refused):
        return RecordedRefused(_make_recorded_broken_rules(verdict.broken_rules))
    return RecordedApproved(verdict.command)


def _make_recorded_judged_request(judged: JudgedRequest) -> RecordedJudgedRequest:
    return RecordedJudgedRequest(judged.request, _make_recorded_verdict(judged.verdict))


def _make_recorded_attempt(attempt: Attempt) -> RecordedAttempt:
    return tuple(_make_recorded_judged_request(judged) for judged in attempt.judged_requests)


@dataclass(frozen=True, slots=True)
class TickStepRecord:
    """What the tick step hands over once its tick is done (glossary: Tick step record)."""

    snapshot: Snapshot
    flight_state: FlightState
    """With the snapshot added."""
    phase_end_reason: PhaseEndReason | None = None
    attempts: tuple[Attempt, ...] = ()
    failsafe_landing_request: JudgedRequest | None = None
    pre_check_failures: tuple[BrokenRule, ...] = ()
    """Kept for the rest of the run, as the flight end reason is. Each is recorded only on the tick it was set."""
    flight_end_reason: FlightEndReason | None = None


class Recorder:
    """Writes one run's recording: the header, a line per tick and the last line (glossary: Recorder).

    Records nothing until `start()`, and nothing after `finish()` or an error.
    """

    def __init__(self, adapter: str, arguments: Sequence[str]) -> None:
        """`adapter` and the program's command-line `arguments`, as given, go in the header."""
        self._adapter = adapter
        self._arguments = tuple(arguments)
        self._file: TextIO | None = None
        self._tick_number = 0
        self._tick_step_record: TickStepRecord | None = None
        self._is_flight_end_recorded = False

    @property
    def is_recording(self) -> bool:
        """Whether lines still go to the file: from `start()` until `finish()` or an error."""
        return self._file is not None

    def start(self, path: Path, program: str, code_version: CodeVersion, tuning: tuple[TuningGroupRecord, ...]) -> None:
        """Create the recording at `path` and write its header."""
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            self._file = _open_new_file(path)
            self._write(
                encode_header(
                    RecordingHeader(
                        FORMAT_VERSION,
                        code_version,
                        program,
                        self._adapter,
                        self._arguments,
                        tuning,
                        converted_from=None,
                    )
                )
            )
        except Exception:
            logger.exception("Couldn't start the recording at %s. The flight goes on without one.", path)
            self._stop()
            return
        logger.info("Recording to %s", path)

    def record_tick(self, record: TickStepRecord) -> None:
        """Keep what the tick step hands over once its tick is done, until `write_tick` writes the tick's line."""
        if self._file is not None:
            self._tick_step_record = record

    def write_tick(self, lateness: float, work_time: float) -> None:
        """Write this tick's line, with the timing: the tick loop's `on_tick_measured` (ADR-0088).

        A tick with no snapshot handed over, as when taking the snapshot raised, gets a line with the timing only.
        After `finish()` or an error it writes nothing, but still counts the tick and drops what it held.
        """
        record = self._tick_step_record
        self._tick_step_record = None
        tick_number = self._tick_number
        self._tick_number += 1
        if self._file is None:
            return
        try:
            recorded_tick = self._make_recorded_tick(tick_number, record, lateness, work_time)
            if record is not None:
                self._is_flight_end_recorded = record.flight_end_reason is not None
            self._write(encode_tick(recorded_tick))
        except Exception:
            logger.exception(
                "Couldn't write tick %d to the recording. Recording stopped; the flight goes on.", tick_number
            )
            self._stop()

    def _make_recorded_tick(
        self, tick_number: int, record: TickStepRecord | None, lateness: float, work_time: float
    ) -> RecordedTick:
        if record is None:
            return RecordedTick(
                tick_number=tick_number,
                snapshot=None,
                flight_state=None,
                phase_end_reason=None,
                attempts=(),
                failsafe_landing=None,
                pre_check_failures=(),
                flight_end_reason=None,
                lateness=lateness,
                work_time=work_time,
            )
        # The flight end is recorded on the tick it was set, with the broken rules that set it, and not on every tick
        # after.
        is_flight_end_new = record.flight_end_reason is not None and not self._is_flight_end_recorded
        landing = record.failsafe_landing_request
        return RecordedTick(
            tick_number=tick_number,
            snapshot=record.snapshot,
            flight_state=record.flight_state,
            phase_end_reason=record.phase_end_reason,
            attempts=tuple(_make_recorded_attempt(attempt) for attempt in record.attempts),
            failsafe_landing=None if landing is None else _make_recorded_judged_request(landing),
            pre_check_failures=_make_recorded_broken_rules(record.pre_check_failures) if is_flight_end_new else (),
            flight_end_reason=record.flight_end_reason if is_flight_end_new else None,
            lateness=lateness,
            work_time=work_time,
        )

    def finish(self, error: BaseException | None) -> None:
        """Write the last line, saying how the run ended, and close the recording (ADR-0087)."""
        if self._file is None:
            return
        try:
            recorded_error = None if error is None else RecordedError(type(error).__name__, str(error))
            self._write(encode_last_line(LastLine(recorded_error)))
            file = self._file
            self._file = None
            file.close()
        except Exception:
            logger.exception("Couldn't finish the recording")
            self._stop()
            return
        logger.info("Recording finished")

    def _write(self, line: dict[str, Json]) -> None:
        if self._file is None:
            return
        # allow_nan=False: a float that isn't finite and isn't encoded as a string is a bug, never a bare NaN.
        self._file.write(json.dumps(line, allow_nan=False, separators=(",", ":")) + "\n")
        self._file.flush()

    def _stop(self) -> None:
        """Stop recording after an error, closing what's left of the file."""
        file = self._file
        self._file = None
        if file is None:
            return
        try:
            file.close()
        except Exception:
            logger.debug("Closing the recording failed too", exc_info=True)
