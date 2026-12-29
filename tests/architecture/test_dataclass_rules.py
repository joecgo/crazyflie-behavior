"""Fitness function for ADR-0018: data records are frozen dataclasses with slots.

Reads the source files' decorators (without running them) and fails if a
dataclass is missing either option.
"""

import ast
from pathlib import Path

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


def get_base_names(class_definition: ast.ClassDef) -> set[str]:
    """The names of a class's bases, without their type arguments: `Behavior` for `Behavior[_State]`."""
    bases = [base.value if isinstance(base, ast.Subscript) else base for base in class_definition.bases]
    return {base.attr if isinstance(base, ast.Attribute) else getattr(base, "id", "") for base in bases}


def find_behavior_classes() -> set[str]:
    """Every class derived from `Behavior`, also through another behavior, as "path::ClassName"."""
    base_names = {
        f"{path.relative_to(REPO_ROOT).as_posix()}::{node.name}": get_base_names(node)
        for path in PACKAGE_ROOT.rglob("*.py")
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if isinstance(node, ast.ClassDef)
    }
    found: set[str] = set()
    names = {"Behavior"}
    while new := {name for name, bases in base_names.items() if bases & names} - found:
        found |= new
        names |= {name.split("::")[1] for name in new}
    return found


def test_every_behavior_is_a_dataclass() -> None:
    """ADR-0128: with the rule above, no behavior can change its own fields. A list in one could still grow, which
    `BehaviorRunner` notices only once it changes a decision."""
    behaviors = find_behavior_classes()

    assert "src/crazyflie_behavior/behaviors/hover_test.py::HoverTest" in behaviors  # the scan finds real ones
    assert behaviors - set(all_dataclasses()) == set()


def test_the_dataclass_scanner_sees_real_dataclasses() -> None:
    """If the scanner found nothing, the rule that every dataclass is frozen would pass for the wrong reason."""
    found = all_dataclasses()

    assert found["src/crazyflie_behavior/geometry.py::Vector3"] == REQUIRED_OPTIONS
    assert "src/crazyflie_behavior/snapshot.py::Snapshot" in found
