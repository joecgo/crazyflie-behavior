"""The Crazyradio unplug probe's log file (backlog #193).

tools/ isn't a package that project code or tests import, so the script is
loaded from its path.
"""

import ast
import importlib.util
import io
import subprocess
from datetime import datetime
from pathlib import Path
from types import ModuleType

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "tools" / "crazyradio_unplug_probe.py"


@pytest.fixture
def probe() -> ModuleType:
    specification = importlib.util.spec_from_file_location("crazyradio_unplug_probe", SCRIPT)
    assert specification is not None
    assert specification.loader is not None
    module = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(module)
    return module


def test_the_log_is_named_like_the_programs_logs(probe: ModuleType) -> None:
    path = probe.log_path_for_run(datetime(2026, 12, 15, 21, 4, 33))
    assert path == Path("logs") / "2026-12-15_21-04-33_crazyradio_unplug_probe.log"


def test_each_line_goes_to_the_terminal_and_the_log(probe: ModuleType, tmp_path: Path) -> None:
    console = io.StringIO()
    log_path = tmp_path / "probe.log"
    with log_path.open("a", encoding="utf-8") as log_file:
        output = probe.Output(log_file, console=console)
        output.say("t=  1.02 s  call 3  read: returned 0 bytes (2 ms)")
        output.say()
        # Flushed already: the probe ends with os._exit, which never flushes.
        assert log_path.read_text(encoding="utf-8") == "t=  1.02 s  call 3  read: returned 0 bytes (2 ms)\n\n"
    assert console.getvalue() == "t=  1.02 s  call 3  read: returned 0 bytes (2 ms)\n\n"


def test_nothing_is_printed_past_the_log(probe: ModuleType) -> None:
    tree = ast.parse(SCRIPT.read_text(encoding="utf-8"))
    printed = [
        node.lineno
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "print"
    ]
    assert printed == []


def test_the_commit_is_unknown_when_git_cant_say(probe: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(*_: object, **__: object) -> None:
        raise subprocess.CalledProcessError(128, "git")

    monkeypatch.setattr(probe.subprocess, "run", fail)
    assert probe.git_commit() == "unknown"
