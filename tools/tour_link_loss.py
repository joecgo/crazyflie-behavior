"""Writes the cases of the lost-link strip, run at the pinned commit, into the project tour's chapter 1 page.

The strip is the page's chart of what ends a run when the link is lost before each cflib call of connect(). This
runs the cases of test_adapter_connect.py's
test_a_link_lost_before_any_cflib_call_of_connect_once_the_link_is_open_ends_the_run_with_the_lost_links_error,
against that test's fake cflib, in a copy of the pinned commit's src/ and tests/. Each case's ending goes into the
page between its link-loss markers. tests/docs/test_tour_link_loss.py fails while the page differs from what it
writes. ADR-0098.

    .venv\\Scripts\\python tools/tour_link_loss.py
"""

import importlib
import inspect
import io
import json
import logging
import re
import subprocess
import sys
import tempfile
import zipfile
from dataclasses import asdict, dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any

# Run as a script, Python puts this file's folder on the path, not the repository's root.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools.tour_numbers import REPO_ROOT, TOUR_ROOT, TourNumbersError, get_pinned_commit

PAGE = TOUR_ROOT / "adapter.html"
BEGIN = '<script type="application/json" id="link-loss">'
END = "</script>"
ADAPTER_PATH = "src/crazyflie_behavior/drone/crazyflie/adapter.py"
TEST_MODULE = "tests.drone.crazyflie.test_adapter_connect"
_COMMENT = re.compile(r"\s+#.*$")


class TourLinkLossError(Exception):
    """The cases can't be run at the pinned commit, or one doesn't end its run with the lost link's error."""


class CaseEnding(StrEnum):
    """What ends a run whose link is lost while connecting."""

    RADIO_LINK_ONLY = "radio_link_only"
    """The drone was airborne or its state unknown: connect() closes only the radio link, then raises."""
    CFLIB_CLOSE = "cflib_close"
    """The drone was neither airborne nor in an unknown state: connect() closes the link with cflib's own close,
    then raises."""
    FIRST_SNAPSHOT = "first_snapshot"
    """connect() returns, and the first snapshot raises."""


@dataclass(frozen=True, slots=True)
class LinkLossCase:
    """The link lost just before cflib call `index` of connect(), counted as the test counts them."""

    index: int
    call: str
    connect_line: int
    connect_step: str
    """connect()'s line running when the link was lost, as code."""
    ending: CaseEnding
    error: str


# --- Running the cases, in a child process whose imports come from the pinned copy -----------------------------


def _record_here(checkout: Path) -> list[dict[str, Any]]:
    """Each case's raw result. Runs in its own process: it imports the project from `checkout`."""
    sys.path[:0] = [str(checkout / "src"), str(checkout)]
    import pytest

    package = importlib.import_module("crazyflie_behavior")
    if not Path(package.__file__ or "").resolve().is_relative_to(checkout):
        raise TourLinkLossError(f"crazyflie_behavior came from {package.__file__}, not the pinned copy")
    test_module = importlib.import_module(TEST_MODULE)
    adapter_py = str((checkout / ADAPTER_PATH).resolve())
    logging.disable(logging.CRITICAL)

    def find_connect_line(error: BaseException | None) -> int | None:
        traceback = None if error is None else error.__traceback__
        line = None
        while traceback is not None:
            code = traceback.tb_frame.f_code
            if str(Path(code.co_filename).resolve()) == adapter_py and code.co_name == "connect":
                line = traceback.tb_lineno
            traceback = traceback.tb_next
        return line

    def record_line_of_each_call() -> list[int | None]:
        lines: list[int | None] = []
        original = test_module.FakeCflib._before_each_call

        def record_then_call(self: Any) -> None:
            line = None
            for frame in inspect.stack()[1:]:
                if str(Path(frame.filename).resolve()) == adapter_py and frame.function == "connect":
                    line = frame.lineno
                    break
            lines.append(line)
            original(self)

        with pytest.MonkeyPatch.context() as monkeypatch:
            monkeypatch.setattr(test_module.FakeCflib, "_before_each_call", record_then_call)
            fake = test_module.install_fake_cflib(monkeypatch)
            try:
                test_module.adapter_with_every_block(fake, test_module.StreamingSimClock(fake, start=10.0)).connect()
            finally:
                fake.stop()
        return lines

    def record_case(lost_before: int) -> dict[str, Any]:
        with pytest.MonkeyPatch.context() as monkeypatch:
            fake = test_module.install_fake_cflib(monkeypatch)
            try:
                clock = test_module.StreamingSimClock(fake, start=10.0)
                adapter = test_module.adapter_with_every_block(fake, clock)
                fake.lose_the_link_before_call(lost_before, clock)
                radio_link_only: list[bool] = []
                close_link = adapter._close_link

                def record_then_close() -> None:
                    radio_link_only.append(adapter._take_off_and_landing.is_airborne or adapter._is_drone_state_unknown)
                    close_link()

                monkeypatch.setattr(adapter, "_close_link", record_then_close)
                raised_by = "connect()"
                error: BaseException | None = None
                try:
                    adapter.connect()
                    raised_by = "the first snapshot"
                    adapter.take_snapshot(test_module.TICK)
                except Exception as caught:  # noqa: BLE001 -- the case keeps whatever ended its run
                    error = caught
                context = None if error is None else error.__context__
                return {
                    "raised_by": raised_by if error is not None else None,
                    "radio_link_only": radio_link_only[0] if radio_link_only else None,
                    "error": None if error is None else f"{type(error).__name__}: {error}",
                    "stopped_at_line": find_connect_line(context if context is not None else error),
                }
            finally:
                fake.stop()

    lines = record_line_of_each_call()
    return [
        {"index": index, "call": call, "call_line": lines[index], **record_case(index)}
        for index, call in test_module.CALLS_ONCE_THE_LINK_IS_OPEN
    ]


def write_pinned_copy(commit: str, into: Path) -> None:
    """Writes the pinned commit's src/ and tests/ into `into`."""
    result = subprocess.run(
        ["git", "archive", "--format=zip", commit, "src", "tests"], cwd=REPO_ROOT, capture_output=True, timeout=60
    )
    if result.returncode != 0:
        raise TourNumbersError(f"git archive {commit[:7]}: {result.stderr.decode('utf-8', 'replace').strip()}")
    with zipfile.ZipFile(io.BytesIO(result.stdout)) as archive:
        archive.extractall(into)


def record(checkout: Path) -> list[dict[str, Any]]:
    """Each case's raw result, run in a child process that imports the project from `checkout`."""
    result = subprocess.run(
        [sys.executable, str(Path(__file__).resolve()), "--record", str(checkout)],
        cwd=checkout,
        capture_output=True,
        timeout=300,
    )
    if result.returncode != 0:
        raise TourLinkLossError("running the cases failed:\n" + result.stderr.decode("utf-8", "replace")[-3000:])
    raw: list[dict[str, Any]] = json.loads(result.stdout.decode("utf-8"))
    return raw


# --- Shaping and writing --------------------------------------------------------------------------------------


def get_ending(raw: dict[str, Any]) -> CaseEnding:
    """What ended the run; a case that didn't end with the lost link's error stops the script."""
    error = raw["error"]
    if not isinstance(error, str) or not error.startswith("ConnectionError"):
        raise TourLinkLossError(f"case {raw['index']} ({raw['call']}) didn't end with the lost link's error: {error}")
    if raw["raised_by"] == "the first snapshot":
        return CaseEnding.FIRST_SNAPSHOT
    if raw["radio_link_only"] is None:
        raise TourLinkLossError(f"case {raw['index']} ({raw['call']}): connect() raised without closing the link")
    return CaseEnding.RADIO_LINK_ONLY if raw["radio_link_only"] else CaseEnding.CFLIB_CLOSE


def build_cases(raw_cases: list[dict[str, Any]], adapter_source: str) -> list[LinkLossCase]:
    """The cases as the page shows them; a case with no line of connect() raises. A cflib call made on another
    thread has no connect() on its stack, so its case takes the line of connect() its error stopped at."""
    lines = adapter_source.splitlines()
    cases: list[LinkLossCase] = []
    for raw in raw_cases:
        line = raw["call_line"] or raw["stopped_at_line"]
        if not isinstance(line, int):
            raise TourLinkLossError(f"case {raw['index']} ({raw['call']}): no line of connect() for it")
        step = _COMMENT.sub("", lines[line - 1].strip())
        cases.append(LinkLossCase(raw["index"], raw["call"], line, step, get_ending(raw), raw["error"]))
    return cases


def build_cases_json(cases: list[LinkLossCase]) -> str:
    """One case per line, safe inside a script element."""
    rows = [json.dumps(asdict(case), ensure_ascii=False) for case in cases]
    return ('{"cases": [\n' + ",\n".join(rows) + "\n]}").replace("</", "<\\/")


def render_page(page: str, cases: list[LinkLossCase]) -> str:
    """The page with `cases` between its link-loss markers."""
    start = page.find(BEGIN)
    if start < 0:
        raise TourLinkLossError(f"no {BEGIN} in the page")
    start += len(BEGIN)
    stop = page.find(END, start)
    return page[:start] + "\n" + build_cases_json(cases) + "\n" + page[stop:]


def get_written_page(path: Path = PAGE) -> tuple[str, str]:
    """The page as it is, and as this script writes it."""
    page = path.read_text(encoding="utf-8")
    commit = get_pinned_commit(page)
    with tempfile.TemporaryDirectory() as folder:
        checkout = Path(folder)
        write_pinned_copy(commit, checkout)
        raw = record(checkout)
        adapter_source = (checkout / ADAPTER_PATH).read_text(encoding="utf-8")
    return page, render_page(page, build_cases(raw, adapter_source))


def main() -> int:
    if sys.argv[1:2] == ["--record"]:
        print(json.dumps(_record_here(Path(sys.argv[2]).resolve())))
        return 0
    page, written = get_written_page()
    name = PAGE.relative_to(REPO_ROOT).as_posix()
    if written == page:
        print(f"{name} is up to date")
    else:
        PAGE.write_text(written, encoding="utf-8", newline="\n")
        print(f"wrote {name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
