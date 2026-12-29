"""Fitness functions: structural rules from the ADRs, enforced as tests.

Each test reads the source files without running them (their imports, and for
some rules their calls or comments), or the project's pyright settings, and
fails if a rule is broken.
"""

import ast
import re
import sys
import tokenize
import tomllib
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SOURCE_ROOT = REPO_ROOT / "src"
PACKAGE_ROOT = SOURCE_ROOT / "crazyflie_behavior"
TOOLS_ROOT = REPO_ROOT / "tools"
ANALYSIS_ROOT = REPO_ROOT / "analysis"
TESTS_ROOT = REPO_ROOT / "tests"
CRAZYFLIE_ADAPTER_ROOT = PACKAGE_ROOT / "drone" / "crazyflie"
CFLIB_IMPORTERS = [CRAZYFLIE_ADAPTER_ROOT / name for name in ["adapter.py", "commands.py", "link.py", "log_blocks.py"]]
"""The Crazyflie adapter's modules that import cflib, the only ones that pass cflib objects to each other (ADR-0093)."""
TAKE_OFF_AND_LANDING = CRAZYFLIE_ADAPTER_ROOT / "take_off_and_landing.py"
DECIDE_FROM_SNAPSHOTS_ONLY = [
    TAKE_OFF_AND_LANDING,
    PACKAGE_ROOT / "flight_state.py",
    CRAZYFLIE_ADAPTER_ROOT / "flow.py",
]
"""The modules that decide only from the snapshots and the flight states they're given (ADR-0104)."""
TYPE_CHECK_COMMENT = re.compile(r"#\s*(pyright\s*:|type\s*:\s*ignore)")
"""A comment that changes what pyright checks: a `# pyright:` setting or ignore, or a `# type: ignore`."""
PYPROJECT = REPO_ROOT / "pyproject.toml"
ARCHITECTURE = REPO_ROOT / "ARCHITECTURE.md"
PYRIGHT_SETTINGS = {
    "include": ["src", "tests", "tools", "analysis"],
    "typeCheckingMode": "strict",
    "pythonVersion": "3.12",
    "venvPath": ".",
    "venv": ".venv",
}
"""`pyproject.toml`'s whole `[tool.pyright]` table: strict everywhere, nothing ignored or excluded, no rule
turned down. A setting there could relax take-off and landing with no comment in the file, so any change shows in
review."""
BEHAVIORS_ROOT = PACKAGE_ROOT / "behaviors"
SAFETY_ROOT = PACKAGE_ROOT / "safety"
DRONE_ROOT = PACKAGE_ROOT / "drone"
TICK_LOOP = PACKAGE_ROOT / "loop" / "tick_loop.py"
TICK_STEP = PACKAGE_ROOT / "loop" / "tick_step.py"
DECISION_LOOP = PACKAGE_ROOT / "loop" / "decision_loop.py"
TICK_LOGGER = PACKAGE_ROOT / "loop" / "tick_logger.py"
RECORDING_ROOT = PACKAGE_ROOT / "recording"
RECORDING_PACKAGE = "crazyflie_behavior.recording"
PROGRAMS_ROOT = PACKAGE_ROOT / "programs"
ABOVE_THE_SAFETY_PACKAGE = [f"crazyflie_behavior.{package}" for package in ["behaviors", "loop", "programs"]]
"""The layers above the safety layer: the behaviors, the tick loop and steps, and the programs (ADR-0008)."""
ABOVE_THE_DRONE_PACKAGE = ["crazyflie_behavior.safety", *ABOVE_THE_SAFETY_PACKAGE]
"""The layers above the drone package: the safety layer and everything above it (ADR-0008)."""
FAILSAFE_PROGRAM = PROGRAMS_ROOT / "failsafe.py"
FAULTS_ROOT = PROGRAMS_ROOT / "faults"
FAULTS_PACKAGE = "crazyflie_behavior.programs.faults"
FAULT_IMPORTERS = [FAILSAFE_PROGRAM]
"""The programs that may import from `programs/faults/` (ADR-0112). A test program that needs a fault adds itself."""
RESCUE_LANDING_PROGRAM = PROGRAMS_ROOT / "rescue_landing.py"
START_UP = PROGRAMS_ROOT / "start_up.py"
TAKE_OVER_SETTING = "take_over_flight"

PYTHON_TIME_MODULES = ["time", "datetime"]
CLOCK_MODULES = [*PYTHON_TIME_MODULES, "crazyflie_behavior.timing"]

DRONE_COMMANDS = {
    "arm",
    "disarm",
    "take_off",
    "land",
    "hover",
    "set_velocity",
    "move_to",
    "reset_estimate",
    "chirp",
    "play_tone",
    "silence",
}
"""The drone interface's commands that only the safety layer sends (ADR-0008, ADR-0053, ADR-0054). Not
`emergency_stop`: the kill switch bypasses the safety layer (ADR-0013)."""
OTHER_DRONE_METHODS = {
    "connect",
    "disconnect",
    "emergency_stop",
    "take_snapshot",
    "get_flight_state",
    "update_take_off_and_landing",
    "drain_events",
}
"""The drone interface's other methods, which code outside the safety layer may call."""


def python_files(root: Path) -> list[Path]:
    return sorted(root.rglob("*.py")) if root.exists() else []


def containing_package(path: Path) -> list[str]:
    """The dotted package a source file belongs to, as parts."""
    parts = list(path.relative_to(SOURCE_ROOT).with_suffix("").parts)
    parts.pop()  # a module's own name, or "__init__" for a package
    return parts


def resolve_relative_import(path: Path, level: int, module: str | None) -> str:
    package = containing_package(path)
    base = package[: len(package) - (level - 1)]
    return ".".join([*base, module] if module else base)


def imported_modules(path: Path) -> set[str]:
    modules: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level == 0 and node.module is not None:
                modules.add(node.module)
            elif node.level > 0:
                modules.add(resolve_relative_import(path, node.level, node.module))
    return modules


def imports_any_of(imported: str, module_names: list[str]) -> bool:
    """Whether one imported module is any of `module_names` or inside one of them."""
    return any(imported == name or imported.startswith(name + ".") for name in module_names)


def imports_any(path: Path, module_names: list[str]) -> bool:
    return any(imports_any_of(imported, module_names) for imported in imported_modules(path))


def is_the_drone(receiver: ast.expr) -> bool:
    """Whether an expression names the drone: the code always holds the drone
    interface as `drone` or `self._drone`."""
    return (isinstance(receiver, ast.Name) and receiver.id == "drone") or (
        isinstance(receiver, ast.Attribute) and receiver.attr == "_drone"
    )


def drone_commands_called(path: Path) -> set[str]:
    """The drone commands a source file sends, as in `drone.land()` or `self._drone.land()`."""
    return {
        node.func.attr
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr in DRONE_COMMANDS
        and is_the_drone(node.func.value)
    }


def imports_module_in_any_form(path: Path, module_name: str) -> bool:
    """Whether a source file imports exactly this module: `import a.b`, `from a import b` or `from a.b import x`.

    `imported_modules` records only the module a `from` import names, so
    `from crazyflie_behavior import recording` would slip past it.
    """
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import) and any(alias.name == module_name for alias in node.names):
            return True
        if isinstance(node, ast.ImportFrom):
            source = resolve_relative_import(path, node.level, node.module) if node.level > 0 else (node.module or "")
            if source == module_name or any(f"{source}.{alias.name}" == module_name for alias in node.names):
                return True
    return False


def imports_faults(path: Path) -> bool:
    """Whether a source file imports the faults package or anything in it, in any form."""
    return imports_any(path, [FAULTS_PACKAGE]) or imports_module_in_any_form(path, FAULTS_PACKAGE)


def passes_keyword(path: Path, keyword: str) -> bool:
    """Whether a source file passes `keyword=...` in any call."""
    return any(
        isinstance(node, ast.Call) and any(argument.arg == keyword for argument in node.keywords)
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
    )


def project_file(module: str) -> Path | None:
    """A module's file in `src/`: `x.py`, or `x/__init__.py` for a package. None for a module from outside `src/`."""
    base = SOURCE_ROOT.joinpath(*module.split("."))
    return next((file for file in [base.with_suffix(".py"), base / "__init__.py"] if file.is_file()), None)


def files_run_by_import(module: str) -> list[Path]:
    """The files in `src/` that importing a module runs: each package on its dotted path, then the module itself."""
    parts = module.split(".")
    files = [project_file(".".join(parts[:end])) for end in range(1, len(parts) + 1)]
    return [file for file in files if file is not None]


def modules_named_by_imports(path: Path) -> set[str]:
    """Every module a source file's imports may load. `from a import b` loads `a`, and `a.b` too when `b` is a
    module."""
    names: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            source = resolve_relative_import(path, node.level, node.module) if node.level > 0 else (node.module or "")
            names.add(source)
            names.update(f"{source}.{alias.name}" for alias in node.names if alias.name != "*")
    return names


def files_loaded_with(path: Path) -> set[Path]:
    """Every file in `src/` that importing a source file may run: itself, its packages, and what each of those
    imports, in turn."""
    loaded: set[Path] = set()
    unvisited = [*files_run_by_import(".".join(containing_package(path))), path]
    while unvisited:
        file = unvisited.pop()
        if file not in loaded:
            loaded.add(file)
            unvisited.extend(found for name in modules_named_by_imports(file) for found in files_run_by_import(name))
    return loaded


def type_check_comments(path: Path) -> list[str]:
    """Each comment in a source file that changes what pyright checks, with its line."""
    with path.open(encoding="utf-8") as source:
        return [
            f"line {token.start[0]}: {token.string}"
            for token in tokenize.generate_tokens(source.readline)
            if token.type == tokenize.COMMENT and TYPE_CHECK_COMMENT.search(token.string)
        ]


def imports_a_test_file(path: Path) -> bool:
    """Whether a file imports a `test_*` module in any form, `from tests.x import test_y` too: every part of every
    module and name a statement imports is checked."""
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        names: list[str] = []
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            names = [node.module or "", *(alias.name for alias in node.names)]
        if any(part.startswith("test_") for name in names for part in name.split(".")):
            return True
    return False


def relative_paths(paths: list[Path]) -> list[str]:
    return [path.relative_to(REPO_ROOT).as_posix() for path in paths]


def test_only_the_crazyflie_adapter_imports_cflib() -> None:
    """ADR-0002: cflib stays inside the Crazyflie adapter (tools/ is exempt)."""
    offenders = [
        path
        for path in python_files(PACKAGE_ROOT)
        if imports_any(path, ["cflib"]) and not path.is_relative_to(CRAZYFLIE_ADAPTER_ROOT)
    ]

    assert relative_paths(offenders) == []


def test_inside_the_crazyflie_adapter_only_the_named_modules_import_cflib() -> None:
    """ADR-0093: only these modules import cflib, so only they pass cflib objects to each other. One that starts or
    stops importing cflib changes the list, so the change shows in review."""
    importers = [path for path in python_files(CRAZYFLIE_ADAPTER_ROOT) if imports_any(path, ["cflib"])]

    assert sorted(relative_paths(importers)) == sorted(relative_paths(CFLIB_IMPORTERS))


def test_take_off_and_landing_reaches_no_cflib() -> None:
    """ADR-0093: not even through another module in `src/`, so take-off and landing can run and be tested without
    cflib."""
    offenders = [path for path in sorted(files_loaded_with(TAKE_OFF_AND_LANDING)) if imports_any(path, ["cflib"])]

    assert relative_paths(offenders) == []


@pytest.mark.parametrize("module", DECIDE_FROM_SNAPSHOTS_ONLY, ids=lambda path: path.name)
def test_the_modules_that_decide_from_snapshots_reach_no_clock_and_no_telemetry_buffer(module: Path) -> None:
    """ADR-0104: they decide from the snapshots they're given, so they never read the time or the telemetry another
    way, not even through another module in `src/`."""
    offenders = [
        path
        for path in sorted(files_loaded_with(module))
        if path == DRONE_ROOT / "telemetry_buffer.py"
        or path.is_relative_to(PACKAGE_ROOT / "timing")
        or imports_any(path, CLOCK_MODULES)
    ]

    assert relative_paths(offenders) == []


def test_take_off_and_landing_keeps_pyright_strict() -> None:
    """ADR-0093: with no cflib values to type, nothing turns pyright's strict mode down for take-off and landing: no
    `# pyright:` setting, rule turned off or line ignored in the file, and `pyproject.toml`'s settings as pinned."""
    pyright_settings = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))["tool"]["pyright"]

    assert type_check_comments(TAKE_OFF_AND_LANDING) == []
    assert pyright_settings == PYRIGHT_SETTINGS


def test_project_code_never_imports_tools() -> None:
    """ADR-0002: diagnostic tools may use cflib, so project code never imports them."""
    offenders = [path for path in python_files(PACKAGE_ROOT) if imports_any(path, ["tools"])]

    assert relative_paths(offenders) == []


def test_project_code_never_imports_tests() -> None:
    """ADR-0106: test code is importable by its path, for the tests only."""
    offenders = [path for path in python_files(PACKAGE_ROOT) if imports_any(path, ["tests"])]

    assert relative_paths(offenders) == []


def test_no_file_imports_a_test_file() -> None:
    """ADR-0106: test code two test files share goes in a plain module, so test files never depend on each other."""
    roots = [SOURCE_ROOT, TESTS_ROOT, TOOLS_ROOT, ANALYSIS_ROOT]
    offenders = [path for root in roots for path in python_files(root) if imports_a_test_file(path)]

    assert relative_paths(offenders) == []


def test_project_code_never_imports_analysis_scripts() -> None:
    """ADR-0092: analysis scripts read recordings after a run; the flying code never depends on them."""
    offenders = [path for path in python_files(PACKAGE_ROOT) if imports_any(path, ["analysis"])]

    assert relative_paths(offenders) == []


def test_analysis_scripts_never_import_cflib() -> None:
    """ADR-0092: an analysis script reads committed recordings and never touches the drone."""
    offenders = [path for path in python_files(ANALYSIS_ROOT) if imports_any(path, ["cflib"])]

    assert relative_paths(offenders) == []


BEHAVIOR_IMPORTS = {
    "abc",
    "bisect",
    "dataclasses",
    "enum",
    "itertools",
    "typing",
    "crazyflie_behavior.behaviors.behavior",
    "crazyflie_behavior.behaviors.hover_test",
    "crazyflie_behavior.safety.requests",
    "crazyflie_behavior.safety.tick_context",
    "crazyflie_behavior.snapshot",
    "crazyflie_behavior.tuning",
}
"""All that the behaviors import, together. Not the drone package or the rest of the safety layer (ADR-0008, ADR-0132),
a clock (ADR-0009), or the take-off and landing events (ADR-0121)."""


def test_behaviors_import_only_what_deciding_needs() -> None:
    """A behavior only decides, so it can't reach the drone, the time or the log. A new import changes the list, so it
    shows in review."""
    imported = {name for path in python_files(BEHAVIORS_ROOT) for name in imported_modules(path)}

    assert imported == BEHAVIOR_IMPORTS


def imports_any_in_any_form(path: Path, module_names: list[str]) -> bool:
    """Whether a source file imports any of `module_names` or anything inside one of them, in any form: `from
    crazyflie_behavior import safety` too, which `imported_modules` records only as `crazyflie_behavior`."""
    return any(imports_any_of(name, module_names) for name in modules_named_by_imports(path))


@pytest.mark.parametrize(
    "import_line",
    ["from crazyflie_behavior import take_off_and_landing_events", "from .. import take_off_and_landing_events"],
)
def test_the_any_form_scanner_sees_a_module_imported_from_its_package(
    import_line: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The forms `imports_any` records only as the package, on a made-up behavior file."""
    monkeypatch.setattr(sys.modules[__name__], "SOURCE_ROOT", tmp_path)
    behavior = tmp_path / "crazyflie_behavior" / "behaviors" / "made_up_behavior.py"
    behavior.parent.mkdir(parents=True)
    behavior.write_text(import_line + "\n", encoding="utf-8")

    assert imports_any_in_any_form(behavior, ["crazyflie_behavior.take_off_and_landing_events"])


def test_the_drone_package_never_imports_a_higher_layer() -> None:
    """ADR-0008: imports point one way. `drone/` imports nothing from `safety/`, `behaviors/`, `loop/` or
    `programs/`."""
    offenders = [path for path in python_files(DRONE_ROOT) if imports_any_in_any_form(path, ABOVE_THE_DRONE_PACKAGE)]

    assert relative_paths(offenders) == []


def test_the_safety_package_never_imports_a_higher_layer() -> None:
    """ADR-0008: imports point one way. `safety/` imports nothing from `behaviors/`, `loop/` or `programs/`."""
    offenders = [path for path in python_files(SAFETY_ROOT) if imports_any_in_any_form(path, ABOVE_THE_SAFETY_PACKAGE)]

    assert relative_paths(offenders) == []


SAFETY_RULES_IMPORTS = {
    "collections.abc",
    "math",
    "crazyflie_behavior.flight_state",
    "crazyflie_behavior.geometry",
    "crazyflie_behavior.reading_limits",
    "crazyflie_behavior.safety.limits",
    "crazyflie_behavior.safety.requests",
    "crazyflie_behavior.safety.tick_context",
    "crazyflie_behavior.snapshot",
}
"""All that `safety/rules.py` imports: nothing that logs, reads a clock or waits (ADR-0130). The test of who sends
commands checks that it sends none."""


DECISION_LOOP_IMPORTS = {
    "dataclasses",
    "crazyflie_behavior.behaviors.behavior",
    "crazyflie_behavior.safety.requests",
    "crazyflie_behavior.safety.rules",
    "crazyflie_behavior.safety.tick_context",
}
"""All that `loop/decision_loop.py` imports: not the drone, `logging` or the recorder (ADR-0128)."""


@pytest.mark.parametrize(
    ("module", "allowed"),
    [
        pytest.param(SAFETY_ROOT / "rules.py", SAFETY_RULES_IMPORTS, id="safety rules"),
        pytest.param(DECISION_LOOP, DECISION_LOOP_IMPORTS, id="decision loop"),
    ],
)
def test_the_modules_that_only_decide_import_only_what_deciding_needs(module: Path, allowed: set[str]) -> None:
    """ADR-0128, ADR-0130: a new import changes the list, so it shows in review."""
    assert imported_modules(module) == allowed


def files_that_name(name: str) -> set[Path]:
    """The source files that use or import `name`. Defining it doesn't count."""
    return {
        path
        for path in python_files(PACKAGE_ROOT)
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if (isinstance(node, ast.Name) and node.id == name)
        or (isinstance(node, ast.Attribute) and node.attr == name)
        or (isinstance(node, ast.ImportFrom) and any(alias.name == name for alias in node.names))
    }


def test_only_the_decision_loop_judges_and_only_the_tick_step_sends() -> None:
    """ADR-0128: the safety layer trusts what it's given to send. So only the decision loop, which has every request
    judged, decides what that is. The drone package's own `send` is another one."""
    senders = {path for path in files_that_name("send") if not path.is_relative_to(DRONE_ROOT)}

    assert files_that_name("judge") == {DECISION_LOOP}
    assert senders == {TICK_STEP}


def test_only_the_safety_layer_sends_commands_to_the_drone() -> None:
    """ADR-0008, ADR-0030: nothing else does, not even the safety rules (ADR-0130). The drone package
    implements the commands.

    One exemption: fault drones, in `programs/faults/`, are drones that pass
    every command on unchanged (ADR-0041, ADR-0112), so they call them without
    ever deciding one. Their own fitness function keeps everyone but the listed
    programs from importing them.
    """
    offenders = [
        path
        for path in python_files(PACKAGE_ROOT)
        if drone_commands_called(path)
        and not (
            path == SAFETY_ROOT / "safety_layer.py"
            or path.is_relative_to(DRONE_ROOT)
            or path.is_relative_to(FAULTS_ROOT)
        )
    ]

    assert relative_paths(offenders) == []


def test_every_drone_interface_method_is_listed_as_a_command_or_not_one() -> None:
    """A new command missing from `DRONE_COMMANDS` could be sent from anywhere, and the test above would pass."""
    tree = ast.parse((DRONE_ROOT / "interface.py").read_text(encoding="utf-8"))
    interface = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "DroneInterface")
    methods = {node.name for node in interface.body if isinstance(node, ast.FunctionDef)}

    assert {name for name in methods if not name.startswith("_")} == DRONE_COMMANDS | OTHER_DRONE_METHODS


def test_the_drone_package_reads_the_time_only_from_the_clock() -> None:
    """ADR-0009, ADR-0104: the clock is its only source of time, so the clock rule in `test_snapshot_rules.py`, which
    looks for the clock's `now`, sees every read."""
    offenders = [path for path in python_files(DRONE_ROOT) if imports_any(path, PYTHON_TIME_MODULES)]

    assert relative_paths(offenders) == []


def test_the_tick_loop_imports_only_the_clock_from_the_project() -> None:
    """ADR-0026: the tick loop is only a timer; the tick step holds what a tick does."""
    offenders = sorted(
        name
        for name in imported_modules(TICK_LOOP)
        if imports_any_of(name, ["crazyflie_behavior"]) and not imports_any_of(name, ["crazyflie_behavior.timing"])
    )

    assert offenders == []


def read_modules_that_import_nothing() -> list[str]:
    """The modules in ARCHITECTURE.md section 4's "nothing" row, so a module added there is tested too."""
    lines = ARCHITECTURE.read_text(encoding="utf-8").splitlines()
    rows = [line for line in lines if line.startswith("|") and line.rstrip("| ").endswith("| nothing **[fitness]**")]
    if len(rows) != 1:
        raise AssertionError(f"ARCHITECTURE.md needs one row ending in 'nothing **[fitness]**', found {len(rows)}")
    modules = re.findall(r"`([\w/]+\.py)`", rows[0])
    if not modules:
        raise AssertionError(f"ARCHITECTURE.md's 'nothing' row names no `.py` module: {rows[0]}")
    return modules


@pytest.mark.parametrize("module", read_modules_that_import_nothing())
def test_each_shared_module_imports_nothing_from_the_project(module: str) -> None:
    """ARCHITECTURE.md section 4: shared values. Each layer that needs them may use them, so they use no layer."""
    path = PACKAGE_ROOT / module
    assert path.is_file(), f"ARCHITECTURE.md names {module}, which isn't in the package"
    imported = imported_modules(path)

    assert sorted(name for name in imported if imports_any_of(name, ["crazyflie_behavior"])) == []


def test_the_shared_modules_import_only_each_other() -> None:
    """ARCHITECTURE.md section 4: every layer uses the modules beside the packages, so none of them may use a layer."""
    shared = [path for path in PACKAGE_ROOT.glob("*.py") if path.name != "__init__.py"]
    names = [f"crazyflie_behavior.{path.stem}" for path in shared]
    offenders = sorted(
        f"{path.name}: {name}"
        for path in shared
        for name in imported_modules(path)
        if imports_any_of(name, ["crazyflie_behavior"]) and name not in names
    )

    assert PACKAGE_ROOT / "flight_state.py" in shared
    assert offenders == []


def test_only_the_listed_programs_import_the_faults_package() -> None:
    """ADR-0041, ADR-0112: a fault must be unreachable from a game program, a behavior or the safety layer.

    Only the programs in `FAULT_IMPORTERS`, and the fault drones themselves. (Tests don't count: they are outside the
    package.)
    """
    importers = [
        path for path in python_files(PACKAGE_ROOT) if not path.is_relative_to(FAULTS_ROOT) and imports_faults(path)
    ]

    assert relative_paths(importers) == relative_paths(FAULT_IMPORTERS)


def test_only_the_rescue_landing_program_asks_to_take_over_a_flight() -> None:
    """ADR-0038: behaviors and game programs have no way to ask for take-over.

    `start_up.make_drone` only passes the setting on to the adapter it builds. The
    Crazyflie adapter acts on it and passes it to two of its parts (ADR-0093).
    """
    askers = [path for path in python_files(PACKAGE_ROOT) if passes_keyword(path, TAKE_OVER_SETTING)]

    assert relative_paths(askers) == relative_paths(
        [CRAZYFLIE_ADAPTER_ROOT / "adapter.py", RESCUE_LANDING_PROGRAM, START_UP]
    )


@pytest.mark.parametrize(
    ("module", "own_files"),
    [
        pytest.param(RECORDING_PACKAGE, RECORDING_ROOT, id="recorder"),
        pytest.param("crazyflie_behavior.loop.tick_logger", TICK_LOGGER, id="tick logger"),
    ],
)
def test_only_the_tick_steps_and_the_programs_import_what_writes_a_tick_down(module: str, own_files: Path) -> None:
    """ADR-0088, ADR-0129: the tick steps hand each tick to the recorder and the tick logger, and the programs make the
    recorder. The safety layer, the behaviors, the drone package, the decision loop and the tick loop never hold
    either."""
    importers = [
        path
        for path in python_files(PACKAGE_ROOT)
        if not path.is_relative_to(own_files)
        and (imports_any(path, [module]) or imports_module_in_any_form(path, module))
    ]

    offenders = [path for path in importers if path != TICK_STEP and not path.is_relative_to(PROGRAMS_ROOT)]

    assert relative_paths(offenders) == []


def test_the_recording_package_imports_only_what_a_recording_holds() -> None:
    """ADR-0088: a recording holds the snapshots, the flight states, the command requests and the events, so the
    recorder needs nothing else from the project: not the drone package, the tick loop or a behavior. The take-off and
    landing events' module, not the drone interface (ADR-0121)."""
    allowed = [
        RECORDING_PACKAGE,
        "crazyflie_behavior.flight_state",
        "crazyflie_behavior.snapshot",
        "crazyflie_behavior.geometry",
        "crazyflie_behavior.safety",
        "crazyflie_behavior.take_off_and_landing_events",
    ]
    offenders = sorted(
        f"{path.name}: {name}"
        for path in python_files(RECORDING_ROOT)
        for name in imported_modules(path)
        if imports_any_of(name, ["crazyflie_behavior"]) and not imports_any_of(name, allowed)
    )

    assert offenders == []


def test_the_mock_imports_only_take_off_and_landing_from_the_crazyflie_package() -> None:
    """ADR-0118: the mock runs the Crazyflie adapter's take-off and landing, which is free of cflib (ADR-0093). Nothing
    else of the Crazyflie adapter."""
    allowed = ["crazyflie_behavior.drone.crazyflie.take_off_and_landing"]
    offenders = sorted(
        name
        for name in imported_modules(PACKAGE_ROOT / "drone" / "mock_adapter.py")
        if imports_any_of(name, ["crazyflie_behavior.drone.crazyflie"]) and name not in allowed
    )

    assert offenders == []


def test_the_fake_drone_imports_only_geometry_from_the_project() -> None:
    """ARCHITECTURE.md section 4: the mock adapter's fake drone needs only `Vector3` from the project (ADR-0118)."""
    offenders = sorted(
        name
        for name in imported_modules(DRONE_ROOT / "fake_drone.py")
        if imports_any_of(name, ["crazyflie_behavior"]) and name != "crazyflie_behavior.geometry"
    )

    assert offenders == []


def test_the_import_scanner_sees_real_imports() -> None:
    """Guards the fitness functions themselves: if the scanner silently found
    nothing, every rule above would pass for the wrong reason."""
    assert imports_any(TOOLS_ROOT / "first_flight.py", ["cflib"])
    assert ANALYSIS_ROOT.is_dir()  # python_files finds nothing in a folder that isn't there
    assert imports_any(CRAZYFLIE_ADAPTER_ROOT / "adapter.py", ["cflib"])
    assert imports_any(PACKAGE_ROOT / "timing" / "clock.py", ["time"])
    assert imports_any(PACKAGE_ROOT / "drone" / "mock_adapter.py", ["crazyflie_behavior.drone"])
    assert imports_any(DRONE_ROOT / "fake_drone.py", ["crazyflie_behavior.geometry"])
    assert imports_any(TICK_LOOP, ["crazyflie_behavior.timing"])
    assert imports_any(TICK_STEP, [RECORDING_PACKAGE])
    assert imports_any(RECORDING_ROOT / "recorder.py", ["crazyflie_behavior.snapshot"])
    assert imports_any(BEHAVIORS_ROOT / "hover_test.py", ["crazyflie_behavior.safety"])
    assert drone_commands_called(SAFETY_ROOT / "safety_layer.py") >= {"arm", "take_off", "land", "chirp", "silence"}
    assert drone_commands_called(FAULTS_ROOT / "fault_drone.py") >= {"arm", "take_off", "land"}  # why it's exempt
    assert imports_faults(FAILSAFE_PROGRAM)
    assert not imports_faults(PROGRAMS_ROOT / "hover.py")
    assert passes_keyword(RESCUE_LANDING_PROGRAM, TAKE_OVER_SETTING)
    assert not passes_keyword(PROGRAMS_ROOT / "hover.py", TAKE_OVER_SETTING)
    assert files_loaded_with(TAKE_OFF_AND_LANDING) >= {
        PACKAGE_ROOT / "__init__.py",
        CRAZYFLIE_ADAPTER_ROOT / "flow.py",
        DRONE_ROOT / "first_snapshot.py",
        PACKAGE_ROOT / "flight_state.py",
        PACKAGE_ROOT / "geometry.py",
    }
    assert CRAZYFLIE_ADAPTER_ROOT / "link.py" in files_loaded_with(CRAZYFLIE_ADAPTER_ROOT / "adapter.py")
    assert "line 1: # pyright: basic" in type_check_comments(CRAZYFLIE_ADAPTER_ROOT / "adapter.py")
    assert imports_any(TESTS_ROOT / "conftest.py", ["tests"])


@pytest.mark.parametrize(
    "import_line",
    [
        "import crazyflie_behavior.programs.faults",
        "import crazyflie_behavior.programs.faults.forged_low_battery as fault",
        "from crazyflie_behavior.programs import faults",
        "from crazyflie_behavior.programs.faults import forged_low_battery",
        "from crazyflie_behavior.programs.faults.fault_drone import FaultDrone",
        "from . import faults",
        "from .faults.fault_drone import FaultDrone",
        "from ..programs import faults",
    ],
)
def test_the_import_scanner_sees_every_form_of_an_import(
    import_line: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Each form of importing the faults package or a module in it, on a made-up program file.

    Relative imports resolve from the file's package, so the file sits in a
    made-up source tree at the same place as the real programs.
    """
    monkeypatch.setattr(sys.modules[__name__], "SOURCE_ROOT", tmp_path)
    program = tmp_path / "crazyflie_behavior" / "programs" / "made_up_program.py"
    program.parent.mkdir(parents=True)
    program.write_text(import_line + "\n", encoding="utf-8")

    assert imports_faults(program)


@pytest.mark.parametrize(
    "import_line",
    [
        "import crazyflie_behavior.programs",
        "from crazyflie_behavior.programs import failsafe",
        "from crazyflie_behavior.programs.faults_extra import x",
        "from . import failsafe",
    ],
)
def test_the_import_scanner_does_not_see_a_near_miss(
    import_line: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sys.modules[__name__], "SOURCE_ROOT", tmp_path)
    program = tmp_path / "crazyflie_behavior" / "programs" / "made_up_program.py"
    program.parent.mkdir(parents=True)
    program.write_text(import_line + "\n", encoding="utf-8")

    assert not imports_faults(program)


@pytest.mark.parametrize(
    "import_line",
    [
        "import tests.drone.test_mock_adapter",
        "import tests.drone.test_mock_adapter as mock_adapter_tests",
        "from tests.drone import test_mock_adapter",
        "from tests.drone.test_mock_adapter import connected",
        "from . import test_mock_adapter",
        "import test_mock_adapter",
    ],
)
def test_the_test_file_scanner_sees_every_form_of_an_import(import_line: str, tmp_path: Path) -> None:
    made_up_file = tmp_path / "made_up.py"
    made_up_file.write_text(import_line + "\n", encoding="utf-8")

    assert imports_a_test_file(made_up_file)


@pytest.mark.parametrize(
    "import_line",
    ["import tests.fake_cflib", "from tests import fake_cflib", "from tests.testing import x", "import pytest"],
)
def test_the_test_file_scanner_does_not_see_a_near_miss(import_line: str, tmp_path: Path) -> None:
    made_up_file = tmp_path / "made_up.py"
    made_up_file.write_text(import_line + "\n", encoding="utf-8")

    assert not imports_a_test_file(made_up_file)


def made_up_take_off_and_landing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, files: dict[str, str]) -> Path:
    """A made-up source tree holding `files`, by path inside a made-up Crazyflie adapter, beside a `radio.py` that
    imports cflib. The adapter package and its two parents get an empty `__init__.py` unless `files` gives one. Points
    `SOURCE_ROOT` at the tree for the rest of the test, and returns its take-off and landing file."""
    monkeypatch.setattr(sys.modules[__name__], "SOURCE_ROOT", tmp_path)
    adapter_root = tmp_path / "crazyflie_behavior" / "drone" / "crazyflie"
    adapter_root.mkdir(parents=True)
    for package in [adapter_root.parent.parent, adapter_root.parent, adapter_root]:
        (package / "__init__.py").write_text("", encoding="utf-8")
    for name, source in {"radio.py": "import cflib.crtp", **files}.items():
        (adapter_root / name).parent.mkdir(parents=True, exist_ok=True)
        (adapter_root / name).write_text(source + "\n", encoding="utf-8")
    return adapter_root / "take_off_and_landing.py"


@pytest.mark.parametrize(
    "files",
    [
        {"take_off_and_landing.py": "import cflib"},
        {"take_off_and_landing.py": "import crazyflie_behavior.drone.crazyflie.radio"},
        {"take_off_and_landing.py": "from crazyflie_behavior.drone.crazyflie import radio"},
        {"take_off_and_landing.py": "from crazyflie_behavior.drone.crazyflie.radio import send"},
        {"take_off_and_landing.py": "from . import radio"},
        {"take_off_and_landing.py": "from .radio import send"},
        {"take_off_and_landing.py": "def land():\n    from .radio import send"},
        {"take_off_and_landing.py": "if TYPE_CHECKING:\n    from .radio import Radio"},
        {"take_off_and_landing.py": "from .middle import x", "middle.py": "from .radio import send"},
        {"take_off_and_landing.py": "", "__init__.py": "from .radio import send"},
        {
            "take_off_and_landing.py": "from .parts.maths import y",
            "parts/__init__.py": "import cflib",
            "parts/maths.py": "",
        },
    ],
)
def test_the_import_follower_sees_every_import_statement_that_reaches_cflib(
    files: dict[str, str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Directly, through a module or a package in `src/`, inside a function, or for type checking only: a type-only
    import would still hand take-off and landing a cflib type."""
    take_off_and_landing = made_up_take_off_and_landing(tmp_path, monkeypatch, files)

    assert any(imports_any(path, ["cflib"]) for path in files_loaded_with(take_off_and_landing))


@pytest.mark.parametrize(
    "files",
    [
        {"take_off_and_landing.py": "import logging"},
        {"take_off_and_landing.py": "from . import touchdown", "touchdown.py": ""},
        {"take_off_and_landing.py": "from .touchdown import radio", "touchdown.py": "radio = 1"},
        {"take_off_and_landing.py": "from .radios import send"},
        {"take_off_and_landing.py": "# from .radio import send"},
        {"take_off_and_landing.py": 'TEXT = "from .radio import send"'},
    ],
)
def test_the_import_follower_does_not_see_a_near_miss(
    files: dict[str, str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    take_off_and_landing = made_up_take_off_and_landing(tmp_path, monkeypatch, files)

    assert not any(imports_any(path, ["cflib"]) for path in files_loaded_with(take_off_and_landing))


@pytest.mark.parametrize(
    "source",
    [
        "# pyright: basic",
        "#pyright: standard",
        "# pyright: strict",
        "# pyright: reportUnknownMemberType=false",
        "x = f()  # pyright: ignore[reportUnknownMemberType]",
        "x = f()  # cflib is untyped # pyright: ignore",
        "# type: ignore",
        "x = f()  # type: ignore[attr-defined]",
        "import math\nx = f()  # pyright: ignore[reportUnknownMemberType]",
    ],
)
def test_the_comment_scanner_sees_every_type_check_comment(source: str, tmp_path: Path) -> None:
    path = tmp_path / "made_up.py"
    path.write_text(source + "\n", encoding="utf-8")

    assert type_check_comments(path) != []


@pytest.mark.parametrize(
    "source",
    [
        'TEXT = "# pyright: basic"',
        '"""Unlike adapter.py, no # pyright: basic here."""',
        "# Strict typing: there are no cflib values to convert.",
        "x: list[int] = []  # type: list[int]",
    ],
)
def test_the_comment_scanner_does_not_see_a_near_miss(source: str, tmp_path: Path) -> None:
    path = tmp_path / "made_up.py"
    path.write_text(source + "\n", encoding="utf-8")

    assert type_check_comments(path) == []
