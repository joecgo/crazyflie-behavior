"""The tour's lost-link strip shows the cases of the connect test at the commit the page's links are pinned to.

tools/tour_link_loss.py runs them and writes them into the page; these tests fail while the page differs from
what it writes. ADR-0098.
"""

import difflib
import json
from typing import Any

import pytest
from tools.tour_link_loss import (
    BEGIN,
    CaseEnding,
    LinkLossCase,
    TourLinkLossError,
    build_cases,
    get_ending,
    get_written_page,
    render_page,
)

LOST = "ConnectionError: The radio link to the drone was lost: Too many packets lost"


def raw_case(**changes: Any) -> dict[str, Any]:
    case: dict[str, Any] = {
        "index": 3,
        "call": "cf.param.get_value('deck.bcFlow2')",
        "call_line": 2,
        "raised_by": "connect()",
        "radio_link_only": True,
        "error": LOST,
        "stopped_at_line": 2,
    }
    case.update(changes)
    return case


def test_the_chapter_1_page_matches_what_tools_tour_link_loss_writes() -> None:
    page, written = get_written_page()
    stale = list(difflib.unified_diff(page.splitlines(), written.splitlines(), lineterm="", n=0))
    assert stale == [], (
        "adapter.html's lost-link cases are out of date: run .venv\\Scripts\\python tools/tour_link_loss.py\n"
        + "\n".join(stale[:12])
    )


def test_a_loss_before_the_drone_status_closes_the_radio_link_only() -> None:
    assert get_ending(raw_case(radio_link_only=True)) is CaseEnding.RADIO_LINK_ONLY


def test_a_loss_after_the_drone_status_said_on_the_floor_closes_with_cflibs_close() -> None:
    assert get_ending(raw_case(radio_link_only=False)) is CaseEnding.CFLIB_CLOSE


def test_a_loss_after_connect_returns_is_raised_by_the_first_snapshot() -> None:
    assert get_ending(raw_case(raised_by="the first snapshot", radio_link_only=None)) is CaseEnding.FIRST_SNAPSHOT


@pytest.mark.parametrize(
    "changes",
    [{"error": None, "raised_by": None}, {"error": "RuntimeError: Flow deck not detected"}, {"radio_link_only": None}],
    ids=["no error", "another error", "no link close"],
)
def test_a_case_that_doesnt_end_with_the_lost_links_error_after_a_close_stops_the_script(
    changes: dict[str, Any],
) -> None:
    with pytest.raises(TourLinkLossError):
        get_ending(raw_case(**changes))


def test_a_case_shows_connects_line_as_code_without_its_comment() -> None:
    source = "def connect(self):\n    if not flow():  # Flow deck v2 or v1\n"

    assert build_cases([raw_case()], source)[0].connect_step == "if not flow():"


def test_a_call_made_off_connects_thread_takes_the_line_its_error_stopped_at() -> None:
    source = "def connect(self):\n    self._link.open()\n"

    case = build_cases([raw_case(call_line=None, stopped_at_line=2)], source)[0]

    assert (case.connect_line, case.connect_step) == (2, "self._link.open()")


def test_the_cases_go_between_the_markers_one_per_line() -> None:
    case = LinkLossCase(2, "wait_for_params()", 175, "self._link.open()", CaseEnding.RADIO_LINK_ONLY, LOST)
    page = f"<p>before</p>{BEGIN}\nold\n</script><p>after</p>"

    written = render_page(page, [case, case])

    body = written[written.index(BEGIN) + len(BEGIN) : written.index("</script>")]
    assert written.startswith(f"<p>before</p>{BEGIN}\n")
    assert written.endswith("</script><p>after</p>")
    assert len(body.strip().splitlines()) == 4
    assert json.loads(body)["cases"][0]["ending"] == "radio_link_only"


def test_a_page_without_the_markers_stops_the_script() -> None:
    with pytest.raises(TourLinkLossError):
        render_page("<p>no strip</p>", [])
