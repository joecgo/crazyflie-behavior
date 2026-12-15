# pyright: basic
# Basic mode because cflib has no type hints (ADR-0004: tools/ runs in basic mode).
"""Bench probe for backlog #193: what the Crazyradio's USB calls return when it's unplugged.

Needs only the Crazyradio, no drone, and nothing else using the radio. It makes
the same write and read calls as cflib's `Crazyradio.send_packet()` and prints
each new kind of result. Pull the dongle out when it says "unplug now".

- `read: returned 0 bytes`: cflib's `data[0]` raises IndexError, and closing
  the link can hang forever.
- `raised ...USBError` or `...USBTimeoutError`: cflib catches it.
- `BLOCKED`: a call didn't return within 5 s.

Everything it prints also goes to a log file in `logs/`, named like the
programs' logs (`2026-12-15_21-04-33_crazyradio_unplug_probe.log`), with the
git commit on its first line, so the lines are read at the debrief rather
than copied by hand.

Run from the repository root:
    .venv\\Scripts\\python tools\\crazyradio_unplug_probe.py
"""

import os
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any, TextIO

from cflib.drivers.crazyradio import Crazyradio

USB_TIMEOUT_MS = 1000
"""The same limit cflib passes to each write and read."""
STUCK_LIMIT_S = 5.0
"""A call running longer than this counts as blocked."""
AFTER_FIRST_FAILURE_S = 3.0
"""How long to keep recording after the first failure."""
NO_UNPLUG_LIMIT_S = 60.0
"""Give up if nothing fails in this long."""
LOG_DIRECTORY = Path("logs")
"""The programs' log folder. Copied, not imported, like the file name format below, so this script stays
independent of project code."""
PROBE_NAME = "crazyradio_unplug_probe"


def log_path_for_run(now: datetime, log_directory: Path = LOG_DIRECTORY) -> Path:
    """The run's log file: the programs' name format, `<date>_<time>_<name>.log`."""
    return log_directory / f"{now:%Y-%m-%d_%H-%M-%S}_{PROBE_NAME}.log"


def git_commit() -> str:
    """The commit checked out, or "unknown" when git can't say."""
    try:
        result = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, timeout=5, check=True)
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    return result.stdout.strip() or "unknown"


class Output:
    """Prints each line to the terminal and writes it to the log file, flushed at once: the probe ends with
    `os._exit`, which skips Python's own flushing."""

    def __init__(self, log_file: TextIO, console: TextIO = sys.stdout) -> None:
        self._log_file = log_file
        self._console = console
        self._lock = threading.Lock()

    def say(self, text: str = "") -> None:
        with self._lock:
            for stream in (self._console, self._log_file):
                stream.write(text + "\n")
                stream.flush()


class _Probe:
    def __init__(self, handle: Any, output: Output) -> None:
        self._handle = handle
        self._say = output.say
        self._lock = threading.Lock()
        self._start_s = time.monotonic()
        self._call_started_s: float | None = None
        self._call_name = ""
        self._first_failure_s: float | None = None

    def run_calls(self) -> None:
        """Loop the write and the read, printing each new kind of result. Runs on its own thread."""
        calls: list[tuple[str, Callable[[], Any]]] = [
            ("write", lambda: self._handle.write(endpoint=1, data=(0xFF,), timeout=USB_TIMEOUT_MS)),
            ("read", lambda: self._handle.read(0x81, 64, timeout=USB_TIMEOUT_MS)),
        ]
        last_kind = ""
        count = 0
        while True:
            for name, call in calls:
                kind, duration_ms = self._timed(name, call)
                count += 1
                if kind != last_kind:
                    self._say(
                        f"t={time.monotonic() - self._start_s:6.2f} s  call {count}  {kind} ({duration_ms:.0f} ms)"
                    )
                    last_kind = kind

    def _timed(self, name: str, call: Callable[[], Any]) -> tuple[str, float]:
        with self._lock:
            self._call_name = name
            self._call_started_s = time.monotonic()
        started_s = time.monotonic()
        is_failure = False
        try:
            result = call()
            if isinstance(result, int):
                kind = f"{name}: returned {result}"
            else:
                kind = f"{name}: returned {len(result)} bytes"
                is_failure = len(result) == 0
        except Exception as error:  # noqa: BLE001 -- every kind is reported: that's the point
            kind = f"{name}: raised {type(error).__module__}.{type(error).__name__}: {error}"
            is_failure = True
        duration_ms = (time.monotonic() - started_s) * 1000
        if duration_ms >= 0.9 * USB_TIMEOUT_MS:
            kind += ", near the timeout"
        with self._lock:
            self._call_started_s = None
            if is_failure and self._first_failure_s is None:
                self._first_failure_s = time.monotonic()
        return kind, duration_ms

    def watch(self) -> int:
        """Wait until the probe has its answer, and return the exit code."""
        while True:
            time.sleep(0.05)
            now_s = time.monotonic()
            with self._lock:
                call_started_s = self._call_started_s
                first_failure_s = self._first_failure_s
                call_name = self._call_name
            if call_started_s is not None and now_s - call_started_s > STUCK_LIMIT_S:
                self._say(f"\nBLOCKED: {call_name} hasn't returned after {STUCK_LIMIT_S:.0f} s")
                return 2
            if first_failure_s is not None and now_s - first_failure_s > AFTER_FIRST_FAILURE_S:
                self._say("\nDone: the results after the unplug are above.")
                return 0
            if now_s - self._start_s > NO_UNPLUG_LIMIT_S:
                self._say(f"\nNothing failed in {NO_UNPLUG_LIMIT_S:.0f} s: was the Crazyradio unplugged?")
                return 1


def main() -> None:
    log_path = log_path_for_run(datetime.now())
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_file = log_path.open("a", encoding="utf-8")
    output = Output(log_file)
    output.say(f"Crazyradio unplug probe, git commit {git_commit()}")
    output.say(f"Log: {log_path}")
    probe = _Probe(Crazyradio(devid=0).handle, output)
    threading.Thread(target=probe.run_calls, name="UnplugProbe", daemon=True).start()
    time.sleep(1.0)
    output.say("\n>>> unplug now\n")
    exit_code = probe.watch()
    # os._exit, not sys.exit: a blocked USB call on the daemon thread could hold up a normal exit.
    os._exit(exit_code)


if __name__ == "__main__":
    main()
