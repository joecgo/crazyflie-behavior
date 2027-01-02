"""Fitness functions for the shape of the project's classes and behaviors: a data record is a frozen dataclass with
slots (ADR-0018), no class of the project is a base class, and nothing in a behavior can remember anything (ADR-0128).

Reads the source files without running them.
"""

import ast
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
PACKAGE_ROOT = REPO_ROOT / "src" / "crazyflie_behavior"

REQUIRED_OPTIONS = {"frozen", "slots"}

EXCEPTIONS: dict[str, str] = {}
"""Dataclasses allowed to skip the rule, as "path::ClassName": reason."""


def dataclass_options(decorator: ast.expr) -> set[str] | None:
    """The options set to True on a @dataclass decorator, or None if it isn't one."""
    call = decorator if isinstance(decorator, ast.Call) else None
    target = call.func if call else decorator
    name = target.attr if isinstance(target, ast.Attribute) else getattr(target, "id", None)
    if name != "dataclass":
        return None
    if call is None:
        return set()
    return {
        keyword.arg
        for keyword in call.keywords
        if keyword.arg is not None and isinstance(keyword.value, ast.Constant) and keyword.value.value is True
    }


def dataclasses_in(path: Path) -> dict[str, set[str]]:
    """Each dataclass in a file, as "path::ClassName", with its options."""
    found: dict[str, set[str]] = {}
    relative = path.relative_to(REPO_ROOT).as_posix()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ClassDef):
            for decorator in node.decorator_list:
                options = dataclass_options(decorator)
                if options is not None:
                    found[f"{relative}::{node.name}"] = options
    return found


def all_dataclasses() -> dict[str, set[str]]:
    found: dict[str, set[str]] = {}
    for path in sorted(PACKAGE_ROOT.rglob("*.py")):
        found.update(dataclasses_in(path))
    return found


def test_dataclasses_are_frozen_with_slots() -> None:
    """ADR-0018: every dataclass in src/ uses frozen=True, slots=True."""
    offenders = [
        name
        for name, options in all_dataclasses().items()
        if not options >= REQUIRED_OPTIONS and name not in EXCEPTIONS
    ]

    assert offenders == []


def find_class_definitions(root: Path) -> list[tuple[str, ast.ClassDef]]:
    """Each class under `root`, with its name as "path::ClassName"."""
    return [
        (f"{path.relative_to(root).as_posix()}::{node.name}", node)
        for path in sorted(root.rglob("*.py"))
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if isinstance(node, ast.ClassDef)
    ]


def get_base_names(class_definition: ast.ClassDef) -> set[str]:
    """The names of a class's bases, without their module or type arguments: `Behavior` for `Behavior[_State]`."""
    bases = [base.value if isinstance(base, ast.Subscript) else base for base in class_definition.bases]
    return {base.attr if isinstance(base, ast.Attribute) else getattr(base, "id", "") for base in bases}


def find_classes_with_a_project_base(root: Path) -> list[str]:
    """Each class under `root` that inherits another class defined there."""
    definitions = find_class_definitions(root)
    project_names = {definition.name for _, definition in definitions}
    return [name for name, definition in definitions if get_base_names(definition) & project_names]


def test_no_class_of_the_project_is_a_base_class() -> None:
    """A base class ties every class built on it to one type. A library's is fine: `Enum`, `NamedTuple`, `Protocol`, a
    logging handler. See "Patterns to avoid" in docs/coding-style.md."""
    assert "snapshot.py::Snapshot" in {name for name, _ in find_class_definitions(PACKAGE_ROOT)}  # it reads real ones
    assert find_classes_with_a_project_base(PACKAGE_ROOT) == []


@pytest.mark.parametrize(
    ("bases", "has_a_project_base"),
    [
        ("Shape", True),
        ("Shape[int]", True),
        ("shapes.Shape", True),
        ("Protocol, Shape", True),
        ("Enum", False),
        ("logging.StreamHandler[TextIO]", False),
    ],
)
def test_the_base_class_scanner_sees_every_form_of_a_project_base(
    bases: str, has_a_project_base: bool, tmp_path: Path
) -> None:
    (tmp_path / "shapes.py").write_text("class Shape: ...", encoding="utf-8")
    (tmp_path / "module.py").write_text(f"class Square({bases}): ...", encoding="utf-8")

    assert find_classes_with_a_project_base(tmp_path) == (["module.py::Square"] if has_a_project_base else [])


def find_functions_that_could_remember(root: Path) -> list[str]:
    """Each function inside a function under `root`, and each lambda given to `Behavior`, as "path:line"."""
    found: set[str] = set()
    for path in sorted(root.rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            inner: list[ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda] = []
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                inner = [
                    child
                    for child in ast.walk(node)
                    if child is not node and isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef)
                ]
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "Behavior":
                inner = [child for child in ast.walk(node) if isinstance(child, ast.Lambda)]
            found.update(f"{path.relative_to(root).as_posix()}:{child.lineno}" for child in inner)
    return sorted(found)


def test_no_behavior_has_a_function_that_could_remember_something() -> None:
    """ADR-0128: a behavior runs several times in a tick and must decide the same each time. A function inside a
    function can keep a value from one attempt to the next, and pyright doesn't report it. A list bound into a
    behavior's function could still grow, which `BehaviorRunner` notices only once it changes a decision."""
    behaviors = PACKAGE_ROOT / "behaviors"

    assert (behaviors / "hover_test.py").is_file()  # the scan reads real ones
    assert find_functions_that_could_remember(behaviors) == []


@pytest.mark.parametrize(
    ("source", "found"),
    [
        ("def make():\n    def decide(): ...\n    return Behavior(0, decide)", ["module.py:2"]),
        ("def make():\n    return Behavior(0, lambda state, tick, refusals: state)", ["module.py:2"]),
        ("def make():\n    return Behavior(0, partial(lambda count, *_: count, 1))", ["module.py:2"]),
        ("def make():\n    return Behavior(0, _decide)\ndef _decide(): ...", []),
        ("def pick(steps):\n    return min(steps, key=lambda step: step.height)", []),
    ],
    ids=["nested function", "lambda", "lambda in a partial", "module function", "lambda used on the spot"],
)
def test_the_scanner_sees_every_function_that_could_remember(source: str, found: list[str], tmp_path: Path) -> None:
    (tmp_path / "module.py").write_text(source, encoding="utf-8")

    assert find_functions_that_could_remember(tmp_path) == found


def find_classes_that_could_change(root: Path) -> list[str]:
    """Each class under `root` that isn't a frozen dataclass, an `Enum` or a `NamedTuple`."""
    return [
        name
        for name, definition in find_class_definitions(root)
        if not any("frozen" in (dataclass_options(decorator) or ()) for decorator in definition.decorator_list)
        and not get_base_names(definition) & {"Enum", "NamedTuple"}
    ]


def test_no_class_in_behaviors_could_change() -> None:
    """ADR-0128: a behavior's function could be a method of an object that counts its calls, and so decide differently
    on the next attempt."""
    behaviors = PACKAGE_ROOT / "behaviors"

    assert "behavior.py::Behavior" in {name for name, _ in find_class_definitions(behaviors)}  # it reads real ones
    assert find_classes_that_could_change(behaviors) == []


@pytest.mark.parametrize(
    ("source", "could_change"),
    [
        ("class Shape: ...", True),
        ("@dataclass\nclass Shape: ...", True),
        ("@dataclass(slots=True)\nclass Shape: ...", True),
        ("class Shape(Protocol): ...", True),
        ("def make():\n    class Shape: ...", True),
        ("@dataclass(frozen=True, slots=True)\nclass Shape: ...", False),
        ("class Shape(Enum): ...", False),
        ("class Shape(NamedTuple): ...", False),
    ],
)
def test_the_scanner_sees_every_class_that_could_change(source: str, could_change: bool, tmp_path: Path) -> None:
    (tmp_path / "module.py").write_text(source, encoding="utf-8")

    assert find_classes_that_could_change(tmp_path) == (["module.py::Shape"] if could_change else [])


def test_the_dataclass_scanner_sees_real_dataclasses() -> None:
    """If the scanner found nothing, the rule that every dataclass is frozen would pass for the wrong reason."""
    found = all_dataclasses()

    assert found["src/crazyflie_behavior/geometry.py::Vector3"] == REQUIRED_OPTIONS
    assert "src/crazyflie_behavior/snapshot.py::Snapshot" in found
