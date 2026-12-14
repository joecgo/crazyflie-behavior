"""Writes the project tour's code excerpts, read at the commit each page's links are pinned to.

A page marks an excerpt `<figure class="code" data-excerpt="PATH:FIRST-LAST">`, with more line ranges after
commas, around a `<pre><code>` and a caption whose first link has `data-excerpt-source`. The script writes the
code, and that link's address and text: the file, the lines, and the class or function holding them. Run it
after moving a page's pin or changing an excerpt. tests/docs/test_tour_excerpts.py fails while a page differs
from what it writes.

    .venv\\Scripts\\python tools/tour_excerpts.py
"""

import ast
import html
import io
import keyword
import re
import sys
import tokenize
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

# Run as a script, Python puts this file's folder on the path, not the repository's root.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools.tour_numbers import (
    REPO_ROOT,
    REPOSITORY_URL,
    TourNumbersError,
    find_tour_pages,
    get_pinned_commit,
    run_git,
)

CUT_MARK = "..."
"""The line that stands for the code left out between two ranges."""
_SHOWN_AS_VALUES = frozenset({"True", "False", "None"})
"""Keywords left unmarked, as chapter 1's excerpts show them."""
_STATEMENT_SOFT_KEYWORDS = frozenset({"match", "case"})


class TourExcerptsError(Exception):
    """A page's excerpt markup is malformed, or an excerpt it names can't be read at its pinned commit."""


@dataclass(frozen=True, slots=True)
class LineRange:
    """Lines `first` to `last` of a file, as GitHub numbers them."""

    first: int
    last: int


@dataclass(frozen=True, slots=True)
class ExcerptSpec:
    """A `data-excerpt`: a file's path from the repository's root, and its line ranges in order."""

    path: str
    ranges: tuple[LineRange, ...]

    @property
    def first(self) -> int:
        return self.ranges[0].first

    @property
    def last(self) -> int:
        return self.ranges[-1].last


_RANGE = re.compile(r"(?P<first>[0-9]+)(?:-(?P<last>[0-9]+))?")


def parse_spec(spec: str) -> ExcerptSpec:
    """`PATH:FIRST-LAST`, with more ranges after commas, each starting after a gap below the one before."""
    path, _, ranges_text = spec.rpartition(":")
    ranges: list[LineRange] = []
    for text in ranges_text.split(","):
        found = _RANGE.fullmatch(text.strip())
        if not path or found is None:
            raise TourExcerptsError(f'not an excerpt: "{spec}". Write PATH:FIRST-LAST, with more ranges after commas.')
        first = int(found.group("first"))
        last = int(found.group("last") or first)
        if not 1 <= first <= last:
            raise TourExcerptsError(f'"{spec}": lines {first}-{last} aren\'t a range')
        if ranges and first <= ranges[-1].last + 1:
            raise TourExcerptsError(f'"{spec}": each range starts below the one before it, with a gap')
        ranges.append(LineRange(first, last))
    return ExcerptSpec(path, tuple(ranges))


# --- Marking the code -----------------------------------------------------------------------------------------


class _Kind(Enum):
    """How a stretch of code is shown: the page's CSS class for it."""

    KEYWORD = "k"
    QUIET = "c"
    """A comment, a string or the cut mark, shown dimmer than the code."""


@dataclass(frozen=True, slots=True)
class _Mark:
    """A marked stretch of one line, by its columns."""

    start: int
    end: int
    kind: _Kind


def split_source_lines(source: str) -> list[str]:
    """The lines GitHub numbers, without their carriage returns: a newline at the end starts no line of its own."""
    lines = source.split("\n")
    if lines[-1] == "":
        lines.pop()
    return [line.removesuffix("\r") for line in lines]


def _find_last_token_of_line(tokens: list[tokenize.TokenInfo], index: int) -> tokenize.TokenInfo:
    """The logical line's last token, leaving out comments, from the token at `index` on."""
    last = tokens[index]
    for token in tokens[index + 1 :]:
        if token.type in (tokenize.NEWLINE, tokenize.ENDMARKER):
            break
        if token.type not in (tokenize.COMMENT, tokenize.NL):
            last = token
    return last


def _is_keyword(tokens: list[tokenize.TokenInfo], index: int, *, starts_line: bool) -> bool:
    """Whether the name at `index` is marked as a keyword: `True`, `False` and `None` aren't, since they're shown as
    values, and `match`, `case` and `type` are only where they start a statement."""
    name = tokens[index].string
    if name in _SHOWN_AS_VALUES:
        return False
    if keyword.iskeyword(name):
        return True
    if not starts_line:
        return False
    if name in _STATEMENT_SOFT_KEYWORDS:
        # `match x:` and `case 0:`, not a name such as `match = ...`: the logical line ends with a colon.
        return _find_last_token_of_line(tokens, index).string == ":"
    if name == "type":
        # `type Name = ...` and `type Name[T] = ...`, not a call such as `type(x)`.
        following = tokens[index + 1 : index + 3]
        return len(following) == 2 and following[0].type == tokenize.NAME and following[1].string in ("=", "[")
    return False


def _build_marks_by_line(source: str, lines: list[str]) -> dict[int, list[_Mark]]:
    """Each line's keywords, comments and strings, from Python's own tokenizer run over the whole file, so an
    excerpt that starts inside a block or a string is still read right."""
    marks: dict[int, list[_Mark]] = {}

    def mark(start: tuple[int, int], end: tuple[int, int], kind: _Kind) -> None:
        for row in range(start[0], end[0] + 1):
            begin = start[1] if row == start[0] else 0
            stop = end[1] if row == end[0] else len(lines[row - 1])
            if begin < stop:
                marks.setdefault(row, []).append(_Mark(begin, stop, kind))

    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(source).readline))
    except (tokenize.TokenError, SyntaxError) as error:
        raise TourExcerptsError(f"can't read the code as Python: {error}") from error
    starts_line = True
    fstring_depth = 0
    fstring_start = (0, 0)
    for index, token in enumerate(tokens):
        if token.type == tokenize.FSTRING_START:
            if fstring_depth == 0:
                fstring_start = token.start
            fstring_depth += 1
        elif token.type == tokenize.FSTRING_END:
            fstring_depth -= 1
            if fstring_depth == 0:
                mark(fstring_start, token.end, _Kind.QUIET)
        elif fstring_depth > 0:
            pass  # inside an f-string, which is marked whole at its end
        elif token.type in (tokenize.COMMENT, tokenize.STRING):
            mark(token.start, token.end, _Kind.QUIET)
        elif token.type == tokenize.NAME and _is_keyword(tokens, index, starts_line=starts_line):
            mark(token.start, token.end, _Kind.KEYWORD)
        if token.type in (tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT):
            starts_line = True
        elif token.type not in (tokenize.NL, tokenize.COMMENT):
            starts_line = False
    return marks


def _escape_html(text: str) -> str:
    return html.escape(text, quote=False)


def _format_line_html(line: str, marks: list[_Mark], indent: int) -> str:
    """The line as HTML without its first `indent` characters, which are spaces."""
    if not line.strip():
        return ""
    parts: list[str] = []
    position = indent
    for found in sorted(marks, key=lambda mark: mark.start):
        start = max(found.start, position)
        if found.end <= start:
            continue
        parts.append(_escape_html(line[position:start]))
        parts.append(f'<span class="{found.kind.value}">{_escape_html(line[start : found.end])}</span>')
        position = found.end
    parts.append(_escape_html(line[position:]))
    return "".join(parts)


def _count_indent(line: str) -> int:
    return len(line) - len(line.lstrip())


def excerpt_code(source: str, spec: ExcerptSpec) -> str:
    """The excerpt as HTML: its lines dedented by their common indent, a cut mark between two ranges, and a Python
    file's keywords, comments and strings marked."""
    lines = split_source_lines(source)
    if spec.last > len(lines):
        raise TourExcerptsError(f"{spec.path} has {len(lines)} lines, so no line {spec.last}")
    marks = _build_marks_by_line(source, lines) if spec.path.endswith(".py") else {}
    rows_of = [range(line_range.first, line_range.last + 1) for line_range in spec.ranges]
    written = [lines[row - 1] for rows in rows_of for row in rows if lines[row - 1].strip()]
    if not written:
        raise TourExcerptsError(f"{spec.path}: every line of the excerpt is blank")
    indent = min(_count_indent(line) for line in written)
    html_lines: list[str] = []
    for index, rows in enumerate(rows_of):
        if index > 0:
            # The cut mark sits at the indent of the code it leads into.
            leading = next((lines[row - 1] for row in rows if lines[row - 1].strip()), "")
            cut_indent = max(_count_indent(leading) - indent, 0)
            html_lines.append(" " * cut_indent + f'<span class="{_Kind.QUIET.value}">{CUT_MARK}</span>')
        html_lines.extend(_format_line_html(lines[row - 1], marks.get(row, []), indent) for row in rows)
    return "\n".join(html_lines)


# --- The class or function holding it -------------------------------------------------------------------------

type _Definition = ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef


def _find_holding_definition(node: ast.AST, spec: ExcerptSpec) -> _Definition | None:
    """The class or function in `node`, not inside another one, whose lines hold all of the excerpt's. A
    decorator's lines are its function's or class's."""
    for child in ast.iter_child_nodes(node):
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            first = min([child.lineno, *(decorator.lineno for decorator in child.decorator_list)])
            last = child.end_lineno or child.lineno
            if first <= spec.first and spec.last <= last:
                return child
        else:
            found = _find_holding_definition(child, spec)
            if found is not None:
                return found
    return None


def _is_property(definition: _Definition) -> bool:
    """A property or its setter, which the code reads or assigns like a field."""
    for decorator in definition.decorator_list:
        if isinstance(decorator, ast.Name) and decorator.id == "property":
            return True
        if isinstance(decorator, ast.Attribute) and decorator.attr == "setter":
            return True
    return False


def find_holder_name(source: str, spec: ExcerptSpec) -> str | None:
    """The innermost class or function holding every line of the excerpt, named from the outermost, such as
    `SafetyLayer.pre_check()`. A property has no brackets, as the code reads it. None at a module's top level,
    and outside Python."""
    if not spec.path.endswith(".py"):
        return None
    try:
        tree = ast.parse(source)
    except SyntaxError as error:
        raise TourExcerptsError(f"{spec.path}: can't read the code as Python: {error}") from error
    names: list[str] = []
    is_called = False
    holder = _find_holding_definition(tree, spec)
    while holder is not None:
        names.append(holder.name)
        is_called = not isinstance(holder, ast.ClassDef) and not _is_property(holder)
        holder = _find_holding_definition(holder, spec)
    if not names:
        return None
    return ".".join(names) + ("()" if is_called else "")


# --- Pages ----------------------------------------------------------------------------------------------------

_EXCERPT = re.compile(r'\bdata-excerpt="')
_FIGURE = re.compile(
    r'(?P<open><figure\b[^>]*?\bdata-excerpt="(?P<spec>[^"]*)"[^>]*>)(?P<before_code>\s*)<pre><code>.*?</code></pre>'
    r"(?P<before_caption>\s*)<figcaption>(?P<before_link>\s*)<a\b(?P<link>[^>]*)>[^<]*</a>",
    re.DOTALL,
)
"""An excerpt's figure, up to the end of its caption's first link."""


def make_source_url(commit: str, spec: ExcerptSpec) -> str:
    """A link to the lines the excerpt spans, from its first line to its last."""
    lines = f"L{spec.first}" if spec.first == spec.last else f"L{spec.first}-L{spec.last}"
    return f"{REPOSITORY_URL}/blob/{commit}/{spec.path}#{lines}"


def format_source_label(spec: ExcerptSpec, holder: str | None) -> str:
    """The file's name, the lines the excerpt spans, and the class or function holding them, such as
    `safety_layer.py 211-218 · judge()`."""
    name = spec.path.rsplit("/", 1)[-1]
    lines = f"{name} {spec.first}" if spec.first == spec.last else f"{name} {spec.first}-{spec.last}"
    return lines if holder is None else f"{lines} · {holder}"


def _render_figure(found: re.Match[str], commit: str, read_source: Callable[[str], str]) -> str:
    spec = parse_spec(found.group("spec"))
    link = found.group("link")
    if "data-excerpt-source" not in link or 'href="' not in link:
        raise TourExcerptsError(
            f"{spec.path}: an excerpt's caption starts with its source link, which has data-excerpt-source and an href"
        )
    source = read_source(spec.path)
    code = excerpt_code(source, spec)
    label = format_source_label(spec, find_holder_name(source, spec))
    link = re.sub(r'href="[^"]*"', f'href="{make_source_url(commit, spec)}"', link)
    return (
        f"{found.group('open')}{found.group('before_code')}<pre><code>{code}</code></pre>"
        f"{found.group('before_caption')}<figcaption>{found.group('before_link')}<a{link}>{label}</a>"
    )


def render_page(page: str, commit: str, read_source: Callable[[str], str]) -> str:
    """The page with each excerpt's code and source link written from `read_source`, which gives a file's
    source by its path."""
    figures = _FIGURE.findall(page)
    if len(figures) != len(_EXCERPT.findall(page)):
        raise TourExcerptsError(
            "each data-excerpt figure holds a <pre><code>, then a caption whose first link has data-excerpt-source"
        )
    return _FIGURE.sub(lambda found: _render_figure(found, commit, read_source), page)


def read_source_at(commit: str, path: str) -> str:
    """The file at `path`, from the repository's root, as it is at `commit`."""
    try:
        return run_git("show", f"{commit}:{path}")
    except TourNumbersError as error:
        raise TourExcerptsError(f"no {path} at {commit[:7]}") from error


def get_written_page(path: Path) -> tuple[str, str]:
    """The page as it is, and as this script writes it."""
    page = path.read_text(encoding="utf-8")
    if not _EXCERPT.search(page):
        return page, page
    commit = get_pinned_commit(page)
    sources: dict[str, str] = {}

    def read_source(source_path: str) -> str:
        if source_path not in sources:
            sources[source_path] = read_source_at(commit, source_path)
        return sources[source_path]

    return page, render_page(page, commit, read_source)


def main() -> int:
    for path in find_tour_pages():
        page, written = get_written_page(path)
        name = path.relative_to(REPO_ROOT).as_posix()
        if written == page:
            print(f"{name} is up to date")
        else:
            path.write_text(written, encoding="utf-8", newline="\n")
            print(f"wrote {name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
