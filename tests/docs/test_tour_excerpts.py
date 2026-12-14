"""The project tour's code excerpts are the code at the commit each page's links are pinned to.

tools/tour_excerpts.py writes them into each page; these tests fail while a page differs from what it writes.
ADR-0098.
"""

import difflib
import re

import pytest
from tools.tour_excerpts import (
    TourExcerptsError,
    excerpt_code,
    find_holder_name,
    get_written_page,
    parse_spec,
    read_source_at,
    render_page,
)
from tools.tour_numbers import TOUR_ROOT, find_tour_pages, get_pinned_commit

FAKE_COMMIT = "0" * 40
FAKE_SOURCE_URL = f"https://github.com/joecgo/crazyflie-behavior/blob/{FAKE_COMMIT}/src/gauge.py"
SOURCE = '''"""A gauge.

Read in millimeters."""

import math


class Gauge:
    def read(self, raw_mm: int) -> float:
        # Millimeters in, meters out: <1 & >0.
        if raw_mm < 0 or not math.isfinite(raw_mm):
            return math.nan
        label = f"{raw_mm} mm & <more>"
        match raw_mm:
            case 0:
                return 0.0
        match = None
        type Reading = float
        return raw_mm / 1000.0

    @staticmethod
    def zero_mm() -> int:
        return 0

    @property
    def offset_m(self) -> float:
        return 0.0

    @offset_m.setter
    def offset_m(self, offset_m: float) -> None:
        pass
'''
K = '<span class="k">'
C = '<span class="c">'
END = "</span>"


def code(spec: str) -> str:
    return excerpt_code(SOURCE, parse_spec(spec))


def read_source(path: str) -> str:
    if path != "src/gauge.py":
        raise TourExcerptsError(f"no {path}")
    return SOURCE


def figure(spec: str, link: str = '<a class="src" data-excerpt-source href="">?</a>') -> str:
    return (
        f'<figure class="code" data-excerpt="{spec}"><pre><code>old</code></pre>\n'
        f'<figcaption>{link} · <a href="https://example.com/test">test</a></figcaption></figure>'
    )


# --- The committed pages ---------------------------------------------------------------------------------------


def test_every_tour_page_matches_what_tools_tour_excerpts_writes() -> None:
    pages = find_tour_pages()
    assert pages, f"no pages in {TOUR_ROOT}"
    for path in pages:
        page, written = get_written_page(path)
        stale = list(difflib.unified_diff(page.splitlines(), written.splitlines(), lineterm="", n=0))
        assert stale == [], (
            f"{path.name} is out of date: run .venv\\Scripts\\python tools/tour_excerpts.py\n" + "\n".join(stale[:12])
        )


@pytest.mark.parametrize(
    ("page_name", "excerpts"),
    [("index.html", 42), ("adapter.html", 21), ("safety.html", 7)],
    ids=["overview", "chapter 1", "chapter 2"],
)
def test_each_page_shows_excerpts_from_the_pinned_commit(page_name: str, excerpts: int) -> None:
    """Guards the page test: a page with no excerpt marked would match whatever the script reads."""
    page = (TOUR_ROOT / page_name).read_text(encoding="utf-8")

    assert len(re.findall(r'\bdata-excerpt="', page)) >= excerpts


# --- The code --------------------------------------------------------------------------------------------------


def test_a_range_is_dedented_by_its_common_indent() -> None:
    assert code("src/gauge.py:11-12") == (
        f"{K}if{END} raw_mm &lt; 0 {K}or{END} {K}not{END} math.isfinite(raw_mm):\n    {K}return{END} math.nan"
    )


def test_two_ranges_are_joined_by_a_cut_mark_at_the_indent_of_the_code_after_it() -> None:
    assert code("src/gauge.py:9,11-12") == (
        f"{K}def{END} read(self, raw_mm: int) -&gt; float:\n"
        f"    {C}...{END}\n"
        f"    {K}if{END} raw_mm &lt; 0 {K}or{END} {K}not{END} math.isfinite(raw_mm):\n"
        f"        {K}return{END} math.nan"
    )


def test_one_line_is_a_range() -> None:
    assert code("src/gauge.py:19") == f"{K}return{END} raw_mm / 1000.0"


def test_html_in_a_comment_or_a_string_is_escaped_inside_its_mark() -> None:
    assert code("src/gauge.py:10") == f"{C}# Millimeters in, meters out: &lt;1 &amp; &gt;0.{END}"
    assert code("src/gauge.py:13") == f'label = {C}f"{{raw_mm}} mm &amp; &lt;more&gt;"{END}'


def test_a_string_over_several_lines_is_marked_on_each_of_them() -> None:
    assert code("src/gauge.py:1-3") == f'{C}"""A gauge.{END}\n\n{C}Read in millimeters."""{END}'


def test_a_soft_keyword_is_marked_only_where_it_starts_its_statement() -> None:
    assert code("src/gauge.py:14-18") == (
        f"{K}match{END} raw_mm:\n"
        f"    {K}case{END} 0:\n"
        f"        {K}return{END} 0.0\n"
        "match = None\n"
        f"{K}type{END} Reading = float"
    )


def test_a_file_that_isnt_python_is_only_escaped() -> None:
    assert excerpt_code("if a < b\nthen\n", parse_spec("docs/notes.md:1-2")) == "if a &lt; b\nthen"


@pytest.mark.parametrize(
    "spec",
    [
        "src/gauge.py",
        "src/gauge.py:",
        "src/gauge.py:x",
        ":3",
        "src/gauge.py:0-2",
        "src/gauge.py:12-11",
        "src/gauge.py:9-11,11-12",
        "src/gauge.py:9-10,11-12",
        "src/gauge.py:11,9",
    ],
    ids=[
        "no lines",
        "empty lines",
        "not a number",
        "no path",
        "line 0",
        "backwards",
        "overlapping",
        "touching",
        "out of order",
    ],
)
def test_an_excerpt_that_isnt_line_ranges_raises(spec: str) -> None:
    with pytest.raises(TourExcerptsError):
        parse_spec(spec)


def test_a_line_past_the_end_of_its_file_raises() -> None:
    with pytest.raises(TourExcerptsError, match="31 lines"):
        code("src/gauge.py:30-32")


def test_a_file_missing_at_the_pinned_commit_raises() -> None:
    commit = get_pinned_commit((TOUR_ROOT / "adapter.html").read_text(encoding="utf-8"))

    with pytest.raises(TourExcerptsError, match=re.escape("no/such/module.py")):
        read_source_at(commit, "no/such/module.py")


# --- The class or function holding it --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("spec", "holder"),
    [
        ("src/gauge.py:11-12", "Gauge.read()"),
        ("src/gauge.py:8-23", "Gauge"),
        ("src/gauge.py:19-22", "Gauge"),
        ("src/gauge.py:21-22", "Gauge.zero_mm()"),
        ("src/gauge.py:5", None),
        ("src/gauge.py:3-8", None),
        ("src/gauge.py:25-27", "Gauge.offset_m"),
        ("src/gauge.py:31", "Gauge.offset_m"),
    ],
    ids=[
        "a method",
        "a whole class",
        "lines of two methods",
        "a decorator",
        "the top level",
        "top level and class",
        "a property",
        "a property's setter",
    ],
)
def test_the_holder_is_the_innermost_class_or_function_holding_every_line(spec: str, holder: str | None) -> None:
    assert find_holder_name(SOURCE, parse_spec(spec)) == holder


def test_an_async_function_is_a_function() -> None:
    assert find_holder_name("async def wait() -> None:\n    pass\n", parse_spec("src/wait.py:2")) == "wait()"


def test_a_file_that_isnt_python_has_no_holder() -> None:
    assert find_holder_name("def notes(:\n", parse_spec("docs/notes.md:1")) is None


def test_python_the_parser_cant_read_raises() -> None:
    with pytest.raises(TourExcerptsError, match="can't read"):
        find_holder_name("x = = 1\n", parse_spec("src/broken.py:1"))


# --- Pages -----------------------------------------------------------------------------------------------------


def test_the_page_gets_the_code_and_its_source_link_and_keeps_the_rest_of_the_caption() -> None:
    written = render_page(figure("src/gauge.py:11-12"), FAKE_COMMIT, read_source)

    assert f"<pre><code>{code('src/gauge.py:11-12')}</code></pre>" in written
    assert (
        f'<a class="src" data-excerpt-source href="{FAKE_SOURCE_URL}#L11-L12">gauge.py 11-12 · Gauge.read()</a>'
        in written
    )
    assert ' · <a href="https://example.com/test">test</a></figcaption></figure>' in written
    assert render_page(written, FAKE_COMMIT, read_source) == written


def test_a_source_link_spans_its_ranges_or_names_its_one_line() -> None:
    written = render_page(figure("src/gauge.py:9,11-12") + figure("src/gauge.py:5"), FAKE_COMMIT, read_source)

    assert f'href="{FAKE_SOURCE_URL}#L9-L12">gauge.py 9-12 · Gauge.read()</a>' in written
    assert f'href="{FAKE_SOURCE_URL}#L5">gauge.py 5</a>' in written


def test_a_typed_excerpt_is_left_as_it_is() -> None:
    page = '<figure class="code"><pre><code>typed</code></pre><figcaption>x</figcaption></figure>'

    assert render_page(page, FAKE_COMMIT, read_source) == page


@pytest.mark.parametrize(
    "page",
    [
        figure("src/gauge.py:11", link='<a class="src" href="">?</a>'),
        figure("src/gauge.py:11", link='<a class="src" data-excerpt-source>?</a>'),
        '<figure class="code" data-excerpt="src/gauge.py:11"><figcaption>'
        '<a data-excerpt-source href="">?</a></figcaption></figure>',
        figure("src/missing.py:1"),
    ],
    ids=["no source link", "a source link with no href", "no code", "a missing file"],
)
def test_an_excerpt_the_script_cant_write_raises(page: str) -> None:
    with pytest.raises(TourExcerptsError):
        render_page(page, FAKE_COMMIT, read_source)
