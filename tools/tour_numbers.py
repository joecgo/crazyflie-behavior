"""Writes the code's numbers, its modules' lengths and the glossary's definitions into the project tour's pages.

Each is read at the commit the page's links are pinned to. Run it after moving a page's pin, or after giving
a glossary term its dotted underline. tests/docs/test_tour_numbers.py fails while a page differs from what it writes.

    .venv\\Scripts\\python tools/tour_numbers.py
"""

import ast
import json
import re
import subprocess
import sys
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, replace
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
TOUR_ROOT = REPO_ROOT / "docs" / "tour"
REPOSITORY_URL = "https://github.com/joecgo/crazyflie-behavior"
PINNED_LINK = re.compile(re.escape(REPOSITORY_URL) + r"/(?:blob|tree)/(?P<commit>[0-9a-f]{40})/")
"""A link pinned to a full commit hash, as tests/docs/test_tour_links.py reads it."""

ADAPTER_FOLDER = "src/crazyflie_behavior/drone/crazyflie/"
GLOSSARY = "docs/glossary.md"


class TourNumbersError(Exception):
    """An error in one of the tour tools: a page or the code can't give what the page names, or a git command failed."""


@dataclass(frozen=True, slots=True)
class ConstantSpec:
    """A number the tour shows: its name, the module it's in and its unit's symbol."""

    name: str
    """A constant at the module's top level by its own name, such as `TICK_RATE`, or a tuning group's field as
    `GROUP.FIELD`, by the group's name as `--set` takes it (ADR-0115, ADR-0116), such as
    `reading_limits.stale_after`."""
    paths: tuple[str, ...]
    """The module, newest place first when the number has moved: a page reads it from the one its commit has."""
    unit: str

    @property
    def group(self) -> str:
        """The tuning group's name, or empty for a constant at the module's top level."""
        return self.name.partition(".")[0] if "." in self.name else ""


# The modules each tuning group has been in, newest first: an older commit has it in an older one.
ADAPTER_TUNING = (ADAPTER_FOLDER + "adapter_tuning.py",)
TAKE_OFF_AND_LANDING_TUNING = ("src/crazyflie_behavior/take_off_and_landing_tuning.py", *ADAPTER_TUNING)
READING_LIMITS = ("src/crazyflie_behavior/reading_limits.py", "src/crazyflie_behavior/drone/interface.py")
SAFETY_TUNING = (
    "src/crazyflie_behavior/safety/limits.py",
    "src/crazyflie_behavior/safety/rules.py",
    "src/crazyflie_behavior/safety/safety_layer.py",
)
TICK_TUNING = ("src/crazyflie_behavior/loop/tick_plan.py", "src/crazyflie_behavior/loop/tick_step.py")

GROUP_CLASSES: Mapping[str, str] = {
    "reading_limits": "ReadingLimits",
    "take_off_and_landing": "TakeOffAndLandingTuning",
    "link": "LinkTuning",
    "log_periods": "LogPeriods",
    "safety": "SafetyTuning",
    "tick": "TickTuning",
}
"""Each tuning group the tour shows, by the name `--set` takes, to its class, which is the same in every commit that
has the groups."""

CONSTANTS = (
    ConstantSpec("reading_limits.stale_after", READING_LIMITS, "s"),
    ConstantSpec("reading_limits.touchdown_down_range", READING_LIMITS, "m"),
    ConstantSpec("reading_limits.flow_velocity_uncertainty", READING_LIMITS, "m/s"),
    ConstantSpec("reading_limits.velocity_uncertainty_limit_per_meter", READING_LIMITS, "m/s"),
    ConstantSpec("reading_limits.max_velocity_uncertainty_limit", READING_LIMITS, "m/s"),
    ConstantSpec("reading_limits.floor_max_speed", READING_LIMITS, "m/s"),
    ConstantSpec("take_off_and_landing.initial_climb_speed", TAKE_OFF_AND_LANDING_TUNING, "m/s"),
    ConstantSpec("take_off_and_landing.final_descent_speed", TAKE_OFF_AND_LANDING_TUNING, "m/s"),
    ConstantSpec("take_off_and_landing.final_descent_height", TAKE_OFF_AND_LANDING_TUNING, "m"),
    ConstantSpec("take_off_and_landing.initial_climb_time_limit", TAKE_OFF_AND_LANDING_TUNING, "s"),
    ConstantSpec("take_off_and_landing.landing_approach_aim_below", TAKE_OFF_AND_LANDING_TUNING, "m"),
    ConstantSpec("take_off_and_landing.landing_approach_backup_time", TAKE_OFF_AND_LANDING_TUNING, "s"),
    ConstantSpec("take_off_and_landing.landing_approach_speed", TAKE_OFF_AND_LANDING_TUNING, "m/s"),
    ConstantSpec("take_off_and_landing.landing_brake_time", TAKE_OFF_AND_LANDING_TUNING, "s"),
    ConstantSpec("take_off_and_landing.steady_climb_speed", TAKE_OFF_AND_LANDING_TUNING, "m/s"),
    ConstantSpec("take_off_and_landing.take_off_height_speed", TAKE_OFF_AND_LANDING_TUNING, "m/s"),  # its older name
    ConstantSpec("take_off_and_landing.climb_braking_distance", TAKE_OFF_AND_LANDING_TUNING, "m"),
    ConstantSpec("take_off_and_landing.steady_climb_backup_time", TAKE_OFF_AND_LANDING_TUNING, "s"),
    ConstantSpec("take_off_and_landing.hover_settle_duration", TAKE_OFF_AND_LANDING_TUNING, "s"),
    ConstantSpec("take_off_and_landing.min_move_duration", TAKE_OFF_AND_LANDING_TUNING, "s"),
    ConstantSpec("take_off_and_landing.take_off_status_grace", TAKE_OFF_AND_LANDING_TUNING, "s"),
    ConstantSpec("take_off_and_landing.touchdown_hold", TAKE_OFF_AND_LANDING_TUNING, "s"),
    ConstantSpec("take_off_and_landing.recent_down_range_window", TAKE_OFF_AND_LANDING_TUNING, "s"),
    ConstantSpec("take_off_and_landing.final_descent_time_margin", TAKE_OFF_AND_LANDING_TUNING, "s"),
    ConstantSpec("take_off_and_landing.height_if_unknown", TAKE_OFF_AND_LANDING_TUNING, "m"),
    ConstantSpec("take_off_and_landing.last_resort_landing_speed", TAKE_OFF_AND_LANDING_TUNING, "m/s"),
    ConstantSpec("link.open_link_time_limit", ADAPTER_TUNING, "s"),
    ConstantSpec("link.parameters_time_limit", ADAPTER_TUNING, "s"),
    ConstantSpec("link.telemetry_wait_time_limit", ADAPTER_TUNING, "s"),
    ConstantSpec("link.not_flying_time_limit", ADAPTER_TUNING, "s"),
    ConstantSpec("link.wait_after_silence", ADAPTER_TUNING, "s"),
    ConstantSpec("log_periods.state_period_ms", ADAPTER_TUNING, "ms"),
    ConstantSpec("log_periods.down_range_period_ms", ADAPTER_TUNING, "ms"),
    ConstantSpec("log_periods.multiranger_period_ms", ADAPTER_TUNING, "ms"),
    ConstantSpec("log_periods.battery_period_ms", ADAPTER_TUNING, "ms"),
    ConstantSpec("safety.battery_stale_after", SAFETY_TUNING, "s"),
    ConstantSpec("safety.low_battery_voltage", SAFETY_TUNING, "V"),
    ConstantSpec("safety.battery_sag_voltage", SAFETY_TUNING, "V"),
    ConstantSpec("safety.take_off_max_distance_from_reset_point", SAFETY_TUNING, "m"),
    ConstantSpec("safety.velocity_uncertainty_limit_per_meter", SAFETY_TUNING, "m/s"),
    ConstantSpec("safety.max_velocity_uncertainty_limit", SAFETY_TUNING, "m/s"),
    ConstantSpec("tick.flight_end_time_limit", TICK_TUNING, "s"),
    ConstantSpec("tick.hang_timeout", TICK_TUNING, "s"),
    ConstantSpec("LOG_TIMESTAMP_RANGE_MS", (ADAPTER_FOLDER + "conversions.py",), "ms"),
    ConstantSpec("WAIT_SLICE", (ADAPTER_FOLDER + "time_limit.py",), "s"),
    ConstantSpec("TICK_RATE", ("src/crazyflie_behavior/timing/tick_rate.py",), "Hz"),
)
"""Most are named by their tuning group: every page is pinned to a commit that has the groups (ADR-0115)."""


@dataclass(frozen=True, slots=True)
class FormulaSpec:
    """A number the tour works out from constants, written as a formula in their names."""

    key: str
    formula: str
    unit: str
    description: str
    digits: int | None = None
    """Decimal places its text rounds to, for a value that doesn't end, such as 2 / 0.3; None for the shortest form."""


FORMULAS = (
    FormulaSpec(
        "deadline-at-final-descent-height",
        "take_off_and_landing.final_descent_height / take_off_and_landing.final_descent_speed"
        " + take_off_and_landing.final_descent_time_margin",
        "s",
        "How long after the final descent starts its deadline comes, when the highest recent down range is the "
        "final descent height.",
    ),
    FormulaSpec(
        "deadline-without-down-range",
        "take_off_and_landing.height_if_unknown / take_off_and_landing.final_descent_speed"
        " + take_off_and_landing.final_descent_time_margin",
        "s",
        "How long after the final descent starts its deadline comes, with no recent down range: a descent at the "
        "final descent's speed from the most the drone could be above the floor (ADR-0099).",
        digits=1,
    ),
    FormulaSpec(
        "landing-approach-aim",
        "take_off_and_landing.final_descent_height - take_off_and_landing.landing_approach_aim_below",
        "m",
        "The height the landing approach aims at.",
    ),
    FormulaSpec(
        "last-resort-landing-duration",
        "take_off_and_landing.height_if_unknown / take_off_and_landing.last_resort_landing_speed",
        "s",
        "The last-resort landing's fixed time: down from the most the drone could be above the floor, at the "
        "last-resort landing's speed (ADR-0084).",
        digits=1,
    ),
    FormulaSpec(
        "take-off-battery-voltage",
        "safety.low_battery_voltage + safety.battery_sag_voltage",
        "V",
        "The take-off limit: a take-off is refused below this, so the sag doesn't fail the safety pre-check at "
        "once (ADR-0051).",
    ),
    FormulaSpec(
        "velocity-uncertainty-limit-grows-from",
        "reading_limits.flow_velocity_uncertainty / safety.velocity_uncertainty_limit_per_meter",
        "m",
        "The height where the in-flight velocity uncertainty limit starts to grow: below it the limit is the flow "
        "threshold (ADR-0064).",
    ),
    FormulaSpec(
        "velocity-uncertainty-limit-capped-from",
        "safety.max_velocity_uncertainty_limit / safety.velocity_uncertainty_limit_per_meter",
        "m",
        "The height where the in-flight velocity uncertainty limit reaches its cap (ADR-0064).",
    ),
)


@dataclass(frozen=True, slots=True)
class CodeConstant:
    """A constant as it is at one commit."""

    name: str
    path: str
    unit: str
    value: float
    code: str
    """The name and its value as the tour names them, such as `TICK_RATE = 20.0`, or a tuning group's field as
    `--set` names it, `reading_limits.stale_after = 0.25`."""
    first_line: int
    last_line: int
    """The end of its docstring, or of the assignment when it has none."""
    description: str
    """Its docstring on one line, without placeholder marks, or empty."""


@dataclass(frozen=True, slots=True)
class FormulaValue:
    key: str
    formula: str
    unit: str
    value: float
    worked: str
    """The formula with each constant's value in place of its name."""
    uses: tuple[str, ...]
    description: str
    digits: int | None = None


@dataclass(frozen=True, slots=True)
class TourNumbers:
    commit: str
    constants: Mapping[str, CodeConstant]
    formulas: Mapping[str, FormulaValue]
    adr_files: Mapping[str, str]
    """Each ADR number, such as `0081`, to its file in docs/decisions/."""
    module_lines: Mapping[str, int]
    """Each module the page shows the length of, by its path, to its number of lines."""
    terms: Mapping[str, str]
    """Each glossary term to its definition, as plain text."""


# --- Reading the code -----------------------------------------------------------------------------------------

_PLACEHOLDER_SENTENCE = re.compile(r"\s*VERIFY\b[^.]*\.")
"""A sentence that marks a value to verify. The tour shows no placeholder marks."""


def evaluate(node: ast.expr, names: Mapping[str, float]) -> float:
    """A number from a literal, a name in `names`, or arithmetic on those. Anything else raises."""
    if isinstance(node, ast.Constant) and isinstance(node.value, int | float) and not isinstance(node.value, bool):
        return node.value
    if isinstance(node, ast.Name) and node.id in names:
        return names[node.id]
    if (dotted := _get_dotted_name(node)) is not None and dotted in names:
        return names[dotted]
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        return -evaluate(node.operand, names)
    if isinstance(node, ast.BinOp):
        left = evaluate(node.left, names)
        right = evaluate(node.right, names)
        match node.op:
            case ast.Add():
                return left + right
            case ast.Sub():
                return left - right
            case ast.Mult():
                return left * right
            case ast.Div():
                return left / right
            case ast.LShift() if isinstance(left, int) and isinstance(right, int):
                return left << right
            case _:
                pass
    raise TourNumbersError(f"not a number the tour can work out: {ast.unparse(node)}")


def _get_dotted_name(node: ast.expr) -> str | None:
    """`GROUP.FIELD` from a formula's `group.field`, or None for anything else."""
    if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
        return f"{node.value.id}.{node.attr}"
    return None


def _get_assignment(statement: ast.stmt) -> tuple[str, ast.expr] | None:
    """The name and value of a top-level `NAME = value` or `NAME: type = value`."""
    if isinstance(statement, ast.Assign) and len(statement.targets) == 1 and isinstance(statement.targets[0], ast.Name):
        return statement.targets[0].id, statement.value
    if isinstance(statement, ast.AnnAssign) and isinstance(statement.target, ast.Name) and statement.value is not None:
        return statement.target.id, statement.value
    return None


def _get_docstring(statement: ast.stmt | None) -> str | None:
    """The text of a bare string statement: an attribute docstring when it follows an assignment."""
    if (
        isinstance(statement, ast.Expr)
        and isinstance(statement.value, ast.Constant)
        and isinstance(statement.value.value, str)
    ):
        return statement.value.value
    return None


def _get_spec_body(source: str, spec: ConstantSpec) -> list[ast.stmt]:
    """The statements `spec` is assigned among: the module's top level, or the body of its tuning group's class.
    Empty if the module has no such class, or more than one."""
    body = ast.parse(source).body
    if not spec.group:
        return body
    class_name = GROUP_CLASSES.get(spec.group)
    classes = [statement for statement in body if isinstance(statement, ast.ClassDef) and statement.name == class_name]
    return classes[0].body if len(classes) == 1 else []


def get_assigned_name(spec: ConstantSpec) -> str:
    """The name the code assigns: a tuning group's field, or the constant's own name."""
    return spec.name.partition(".")[2] if spec.group else spec.name


def is_assigned(source: str, spec: ConstantSpec) -> bool:
    """Whether the module's source assigns `spec`, at its top level or in its tuning group."""
    name = get_assigned_name(spec)
    return any(
        (assignment := _get_assignment(statement)) is not None and assignment[0] == name
        for statement in _get_spec_body(source, spec)
    )


def read_constant(source: str, spec: ConstantSpec) -> CodeConstant:
    """`spec`'s value, lines and docstring, from `source`, its module's text, without running it."""
    body = _get_spec_body(source, spec)
    name = get_assigned_name(spec)
    found = [
        (index, assignment[1])
        for index, statement in enumerate(body)
        if (assignment := _get_assignment(statement)) is not None and assignment[0] == name
    ]
    if len(found) != 1:
        where = f"in {spec.group}" if spec.group else "at the top level"
        raise TourNumbersError(f"{spec.paths[0]}: {name} is assigned {len(found)} times {where}, not once")
    index, value_node = found[0]
    statement = body[index]
    following = body[index + 1] if index + 1 < len(body) else None
    docstring = _get_docstring(following)
    end = following.end_lineno if following is not None and docstring is not None else statement.end_lineno
    description = " ".join((docstring or "").split())
    return CodeConstant(
        name=spec.name,
        path=spec.paths[0],
        unit=spec.unit,
        value=evaluate(value_node, {}),
        code=f"{spec.name} = {ast.get_source_segment(source, value_node)}",
        first_line=statement.lineno,
        last_line=end or statement.lineno,
        description=_PLACEHOLDER_SENTENCE.sub("", description).strip(),
    )


_FORMULA_NAME = re.compile(r"\b[a-z_][a-z0-9_]*\.[a-z_][a-z0-9_]*\b|\b[A-Z][A-Z0-9_]*\b")
"""A name in a formula: a tuning group's field, `group.field`, or a module constant, `NAME`."""


def compute_formula_value(spec: FormulaSpec, constants: Mapping[str, CodeConstant]) -> FormulaValue:
    """`spec`'s value from `constants`, and its formula written out with their values."""
    tree = ast.parse(spec.formula, mode="eval")
    uses = get_formula_names(spec)
    missing = [name for name in uses if name not in constants]
    if missing:
        raise TourNumbersError(f"the formula {spec.key} uses constants the tour doesn't read: {', '.join(missing)}")
    value = evaluate(tree.body, {name: constants[name].value for name in uses})
    worked = re.sub(_FORMULA_NAME, lambda match: format_constant(constants[match.group(0)]), spec.formula)
    description = " ".join(spec.description.split())
    return FormulaValue(spec.key, spec.formula, spec.unit, value, worked, uses, description, spec.digits)


def count_lines(source: str) -> int:
    """Lines as GitHub numbers them: a last line without a newline still counts."""
    return source.count("\n") + (0 if source.endswith("\n") or not source else 1)


def strip_markdown(markdown: str) -> str:
    """Markdown as a pop-up shows it: a link's text without its target, and no code or emphasis marks."""
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", markdown)
    text = text.replace("`", "")
    text = re.sub(r"\*\*([^*]+)\*\*", r"\1", text)
    text = re.sub(r"(?<![\w*])\*([^*]+)\*(?![\w*])", r"\1", text)
    return " ".join(text.split())


_GLOSSARY_SECTION = re.compile(r"^## +(?P<title>.+?) *$")
_GLOSSARY_TERM = re.compile(r"^\*\*(?P<term>[^*]+)\*\*")
_TABLE_CELL_BORDER = re.compile(r"(?<!\\)\|")
DEPRECATED_SECTION = "Deprecated terms"
"""The glossary's section of replaced terms, which the tour never defines."""


def read_glossary(source: str) -> dict[str, str]:
    """Each term in the glossary's tables to its definition as plain text, leaving out the deprecated terms."""
    terms: dict[str, str] = {}
    section = ""
    for line in source.splitlines():
        if heading := _GLOSSARY_SECTION.match(line):
            section = heading.group("title")
            continue
        cells = [cell.strip().replace("\\|", "|") for cell in _TABLE_CELL_BORDER.split(line)]
        if section == DEPRECATED_SECTION or len(cells) < 4 or not (term := _GLOSSARY_TERM.match(cells[1])):
            continue
        name = term.group("term")
        if name in terms:
            raise TourNumbersError(f"{GLOSSARY} defines {name} twice")
        terms[name] = strip_markdown(cells[2])
    return terms


# --- Writing numbers ------------------------------------------------------------------------------------------


def format_number(value: float) -> str:
    """The shortest plain form: 1 not 1.0, 0.1 not 0.09999999999999999, and a whole number's thousands with commas."""
    rounded = round(value, 6)
    if rounded == int(rounded):
        return f"{int(rounded):,}"
    return f"{rounded:g}"


def format_constant(constant: CodeConstant) -> str:
    return f"{format_number(constant.value)} {constant.unit}"


def format_formula_value(formula: FormulaValue) -> str:
    value = formula.value if formula.digits is None else round(formula.value, formula.digits)
    return f"{format_number(value)} {formula.unit}"


FORMS: Mapping[str, tuple[str | None, Callable[[float], str]]] = {
    "number": (None, format_number),
    "hz": ("ms", lambda ms: f"{format_number(1000 / ms)} Hz"),
    "s": ("ms", lambda ms: f"{format_number(ms / 1000)} s"),
    "cm": ("m", lambda m: f"{format_number(m * 100)} cm"),
    "hours": ("ms", lambda ms: f"{ms / 3_600_000:.1f} hours"),
}
"""Other ways a page may show a constant (`data-form`): each needs the constant's unit, or any unit for None."""


def format_constant_in_form(constant: CodeConstant, form: str | None) -> str:
    if form is None:
        return format_constant(constant)
    if form not in FORMS:
        raise TourNumbersError(f'{constant.name}: no form "{form}"; the forms are {", ".join(FORMS)}')
    unit, write = FORMS[form]
    if unit is not None and constant.unit != unit:
        raise TourNumbersError(f'{constant.name}: the form "{form}" needs {unit}, not {constant.unit}')
    return write(constant.value)


def make_code_url(commit: str, constants: list[CodeConstant]) -> str:
    """A link to the constants' lines, from the first assignment to the end of the last docstring."""
    first = min(constant.first_line for constant in constants)
    last = max(constant.last_line for constant in constants)
    lines = f"L{first}" if first == last else f"L{first}-L{last}"
    return f"{REPOSITORY_URL}/blob/{commit}/{constants[0].path}#{lines}"


def format_code_label(constants: list[CodeConstant]) -> str:
    """The file's name and the lines the constants are assigned on, such as `log_blocks.py 39-45`."""
    first = min(constant.first_line for constant in constants)
    last = max(constant.first_line for constant in constants)
    name = constants[0].path.rsplit("/", 1)[-1]
    return f"{name} {first}" if first == last else f"{name} {first}-{last}"


def make_adr_url(numbers: TourNumbers, adr: str) -> str:
    if adr not in numbers.adr_files:
        raise TourNumbersError(f"ADR-{adr} has no file in docs/decisions/ at {numbers.commit[:7]}")
    return f"{REPOSITORY_URL}/blob/{numbers.commit}/docs/decisions/{numbers.adr_files[adr]}"


def build_numbers_json(numbers: TourNumbers, terms: Iterable[str]) -> str:
    """What tour.js reads: every constant and formula, with its text, code, link and description, a link to each
    ADR their descriptions cite, and the definition of each of `terms`."""
    descriptions = [c.description for c in numbers.constants.values()] + [
        f.description for f in numbers.formulas.values()
    ]
    cited = {adr for description in descriptions for adr in re.findall(r"ADR-(\d{4})", description)}
    data = {
        "commit": numbers.commit,
        "constants": {
            constant.name: {
                "value": constant.value,
                "text": format_constant(constant),
                "code": constant.code,
                "description": constant.description,
                "url": make_code_url(numbers.commit, [constant]),
                "label": format_code_label([constant]),
            }
            for constant in numbers.constants.values()
        },
        "formulas": {
            formula.key: {
                "value": formula.value,
                "text": format_formula_value(formula),
                "formula": formula.formula,
                "worked": formula.worked,
                "uses": list(formula.uses),
                "description": formula.description,
            }
            for formula in numbers.formulas.values()
        },
        "adrs": {f"ADR-{adr}": make_adr_url(numbers, adr) for adr in sorted(cited)},
        "terms": {term: numbers.terms[term] for term in sorted(terms)},
    }
    return json.dumps(data, indent=1, ensure_ascii=False).replace("</", "<\\/")


# --- Pages ----------------------------------------------------------------------------------------------------

_ATTRIBUTE = re.compile(r'([\w-]+)="([^"]*)"')
_NUMBER_ELEMENT = re.compile(
    r'<(?P<tag>span|tspan)(?P<attrs>\s[^>]*?\bdata-(?:const|formula)="[^"]*"[^>]*)>(?P<text>[^<]*)</(?P=tag)>'
)
"""An element showing one number: a constant (`data-const`, with an optional `data-form`) or a formula's."""
_CONSTANT_LINK = re.compile(r'<a(?P<attrs>\s[^>]*?\bdata-const-link="[^"]*"[^>]*)>(?P<text>[^<]*)</a>')
"""A link to one or more constants' lines, in one file."""
_NUMBERS_SCRIPT = re.compile(r'(<script type="application/json" id="tour-numbers">)(.*?)(</script>)', re.DOTALL)
_MODULE_LINES = re.compile(r'<span(?P<attrs>\s[^>]*?\bdata-module-lines="(?P<path>[^"]*)"[^>]*)>[^<]*</span>')
"""A module's length in lines, as a number."""
_MODULE_BAR = re.compile(r'<i(?P<attrs>\s[^>]*?\bdata-module-bar="(?P<path>[^"]*)"[^>]*)>\s*</i>')
"""A bar as long as a module, relative to the longest module with a bar on the page."""
_MODULE_PATH = re.compile(r'\bdata-module-(?:lines|bar)="([^"]*)"')
_DOTTED_TERM = re.compile(r'\bdata-term="([^"]*)"')
"""A glossary term the page dots, whose pop-up shows its definition."""


def get_pinned_commit(page: str) -> str:
    """The one commit every pinned link on the page names."""
    commits = sorted(set(PINNED_LINK.findall(page)))
    if len(commits) != 1:
        raise TourNumbersError(f"the page's links name {len(commits)} commits, not one: {', '.join(commits)}")
    return commits[0]


def _format_number_element(match: re.Match[str], numbers: TourNumbers) -> str:
    attributes = dict(_ATTRIBUTE.findall(match.group("attrs")))
    if "data-formula" in attributes:
        key = attributes["data-formula"]
        if key not in numbers.formulas or "data-form" in attributes:
            raise TourNumbersError(f'no formula "{key}" in tools/tour_numbers.py, or it has a data-form it can\'t take')
        formula = numbers.formulas[key]
        text = format_formula_value(formula)
    else:
        name = attributes["data-const"]
        if name not in numbers.constants:
            raise TourNumbersError(f"the page shows {name}, which tools/tour_numbers.py doesn't read")
        text = format_constant_in_form(numbers.constants[name], attributes.get("data-form"))
    # A number never wraps away from its unit.
    return f"<{match.group('tag')}{match.group('attrs')}>{text.replace(' ', '&nbsp;')}</{match.group('tag')}>"


def _format_constant_link(match: re.Match[str], numbers: TourNumbers) -> str:
    attrs = match.group("attrs")
    names = dict(_ATTRIBUTE.findall(attrs))["data-const-link"].split()
    unknown = [name for name in names if name not in numbers.constants]
    if unknown:
        raise TourNumbersError(f"the page links {', '.join(unknown)}, which tools/tour_numbers.py doesn't read")
    constants = [numbers.constants[name] for name in names]
    if len({constant.path for constant in constants}) != 1:
        raise TourNumbersError(f"one link can't span two files: {' '.join(names)}")
    if 'href="' not in attrs:
        raise TourNumbersError(f"the link to {' '.join(names)} has no href")
    attrs = re.sub(r'href="[^"]*"', f'href="{make_code_url(numbers.commit, constants)}"', attrs)
    return f"<a{attrs}>{format_code_label(constants)}</a>"


def find_page_modules(page: str) -> list[str]:
    """The paths of the modules whose lengths the page shows."""
    return sorted(set(_MODULE_PATH.findall(page)))


def _get_module_line_count(path: str, numbers: TourNumbers) -> int:
    if path not in numbers.module_lines:
        raise TourNumbersError(f"the page shows the length of {path}, which tools/tour_numbers.py didn't count")
    return numbers.module_lines[path]


def _format_module_bar(match: re.Match[str], numbers: TourNumbers, longest: int) -> str:
    width = format_number(round(100 * _get_module_line_count(match.group("path"), numbers) / longest, 1))
    attrs = re.sub(r'\s+style="[^"]*"', "", match.group("attrs"))
    return f'<i{attrs} style="width:{width}%"></i>'


def _write_module_lengths(page: str, numbers: TourNumbers) -> str:
    page = _MODULE_LINES.sub(
        lambda match: (
            f"<span{match.group('attrs')}>{format_number(_get_module_line_count(match.group('path'), numbers))}</span>"
        ),
        page,
    )
    bars = [_get_module_line_count(match.group("path"), numbers) for match in _MODULE_BAR.finditer(page)]
    if not bars:
        return page
    return _MODULE_BAR.sub(lambda match: _format_module_bar(match, numbers, max(bars)), page)


def find_dotted_terms(page: str, numbers: TourNumbers) -> set[str]:
    """The glossary terms the page dots. One the glossary doesn't define at the pinned commit raises."""
    dotted = set(_DOTTED_TERM.findall(page))
    undefined = sorted(dotted - set(numbers.terms))
    if undefined:
        raise TourNumbersError(
            f"the page dots {', '.join(undefined)}, which {GLOSSARY} doesn't define at {numbers.commit[:7]}: "
            "add it to the glossary and move the pin, or remove the dot"
        )
    return dotted


def render_page(page: str, numbers: TourNumbers) -> str:
    """The page with every number, constant link and module length, and the tour-numbers script, written from
    `numbers`."""
    if len(_NUMBERS_SCRIPT.findall(page)) != 1:
        raise TourNumbersError('a page needs one <script type="application/json" id="tour-numbers">')
    page = _NUMBER_ELEMENT.sub(lambda match: _format_number_element(match, numbers), page)
    page = _CONSTANT_LINK.sub(lambda match: _format_constant_link(match, numbers), page)
    page = _write_module_lengths(page, numbers)
    written = build_numbers_json(numbers, find_dotted_terms(page, numbers))
    return _NUMBERS_SCRIPT.sub(lambda match: f"{match.group(1)}\n{written}\n{match.group(3)}", page)


# --- Git ------------------------------------------------------------------------------------------------------


def run_git(*args: str) -> str:
    """What git prints for `args`, run in the repository. A failure raises."""
    result = subprocess.run(["git", *args], cwd=REPO_ROOT, capture_output=True, check=False, timeout=60)
    if result.returncode != 0:
        raise TourNumbersError(f"git {' '.join(args)}: {result.stderr.decode('utf-8', 'replace').strip()}")
    return result.stdout.decode("utf-8")


def get_formula_names(spec: FormulaSpec) -> tuple[str, ...]:
    """The constants `spec`'s formula uses, in order."""
    return tuple(dict.fromkeys(_FORMULA_NAME.findall(spec.formula)))


def load_numbers(commit: str, modules: Iterable[str] = ()) -> TourNumbers:
    """Every constant, formula and glossary term the tour shows, the ADRs' file names, and the lengths of
    `modules`, read at `commit`.

    A constant the code doesn't have at `commit`, because it came later or was renamed, is left out, and so is a
    formula using one; a page pinned there that shows it still raises, in render_page.
    """
    files = set(run_git("ls-tree", "-r", "--name-only", commit).splitlines())
    sources = {
        path: run_git("show", f"{commit}:{path}")
        for path in sorted({path for spec in CONSTANTS for path in spec.paths} & files)
    }
    constants: dict[str, CodeConstant] = {}
    for spec in CONSTANTS:
        places = [path for path in spec.paths if path in sources and is_assigned(sources[path], spec)]
        if len(places) > 1:
            raise TourNumbersError(f"{spec.name} is assigned in two places at {commit[:7]}: {', '.join(places)}")
        for path in places:
            constants[spec.name] = read_constant(sources[path], replace(spec, paths=(path,)))
    formulas = {
        spec.key: compute_formula_value(spec, constants)
        for spec in FORMULAS
        if set(get_formula_names(spec)) <= set(constants)
    }
    adr_files: dict[str, str] = {}
    for line in run_git("ls-tree", "--name-only", commit, "docs/decisions/").splitlines():
        name = line.rsplit("/", 1)[-1]
        if re.fullmatch(r"\d{4}-.*\.md", name):
            adr_files[name[:4]] = name
    module_lines = {path: count_lines(run_git("show", f"{commit}:{path}")) for path in modules}
    terms = read_glossary(run_git("show", f"{commit}:{GLOSSARY}"))
    return TourNumbers(commit, constants, formulas, adr_files, module_lines, terms)


def find_tour_pages() -> list[Path]:
    return sorted(TOUR_ROOT.glob("*.html"))


def get_written_page(path: Path) -> tuple[str, str]:
    """The page as it is, and as this script writes it."""
    page = path.read_text(encoding="utf-8")
    return page, render_page(page, load_numbers(get_pinned_commit(page), find_page_modules(page)))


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
