"""Fitness functions for ADR-0115: a tuning value is a field of a tuning group, never a module constant, and every
tuning group is built by a run, so its values are logged and recorded.

The constants are read from the source files. A module-level constant with a number written in its value must be
in NOT_TUNING_VALUES with the reason it isn't a tuning value. One computed only from other constants isn't checked:
they are.
"""

import ast
import importlib
import pkgutil
import re
from dataclasses import fields, is_dataclass
from pathlib import Path
from types import ModuleType

import pytest

import crazyflie_behavior
from crazyflie_behavior.programs.tuning_values import SharedFlightTuning
from crazyflie_behavior.tuning import TuningGroup, get_override_range_for

REPO_ROOT = Path(__file__).resolve().parents[2]
PACKAGE_ROOT = REPO_ROOT / "src" / "crazyflie_behavior"

CONSTANT_NAME = re.compile(r"_?[A-Z][A-Z0-9_]*")

NOT_TUNING_VALUES: dict[str, str] = {
    "drone/crazyflie/commands.py::MOVE_YAW_RAD": "the world frame's convention",
    "drone/crazyflie/commands.py::_SOUND_EFFECT_OFF": "the firmware's sound effect number",
    "drone/crazyflie/commands.py::_SOUND_EFFECT_CHIRP": "the firmware's sound effect number",
    "drone/crazyflie/commands.py::_SOUND_EFFECT_TONE": "the firmware's sound effect number",
    "drone/crazyflie/conversions.py::OUT_OF_RANGE_THRESHOLD_MM": "the firmware's out-of-range value",
    "drone/crazyflie/conversions.py::LOG_TIMESTAMP_RANGE_MS": "the log timestamp's width",
    "drone/crazyflie/conversions.py::SOUND_FREQUENCY_LIMIT": "the width of the firmware's sound.freq parameter",
    "drone/crazyflie/conversions.py::ALT_HOLD_SETPOINT_TYPE": "the firmware's setpoint type",
    "drone/crazyflie/time_limit.py::WAIT_SLICE": "plumbing: how often a wait checks for the interrupt signal",
    "drone/mock_adapter.py::CHARGED_BATTERY_VOLTAGE": "the mock's simulated world",
    "drone/mock_adapter.py::TAKEN_OVER_HEIGHT": "the mock's simulated world",
    "drone/mock_adapter.py::FLOOR_DOWN_RANGE": "the mock's simulated world",
    "drone/fake_drone.py::FLOOR_HEIGHT": "the mock's simulated world",
    "drone/mock_adapter.py::VELOCITY_UNCERTAINTY_WITH_FLOW": "the mock's simulated world",
    "drone/mock_adapter.py::VELOCITY_UNCERTAINTY_WITHOUT_FLOW": "the mock's simulated world",
    "drone/fake_drone.py::SETPOINT_LEVEL_OUT_AFTER": "the mock's simulated world",
    "drone/fake_drone.py::SETPOINT_CUT_MOTORS_AFTER": "the mock's simulated world",
    "behaviors/hover_test.py::CHARGE_OCTAVE": "the Charge melody's notes",
    "behaviors/hover_test.py::CHARGE": "the Charge melody's notes",
    "behaviors/hover_test.py::CONCERT_PITCH": "the Charge melody's tuning pitch (A4)",
    "behaviors/hover_test.py::_SEMITONES_ABOVE_C": "the Charge melody's notes",
    "behaviors/hover_test.py::_CHARGE_NOTE_STARTS": "derived from the Charge melody's notes",
    "drone_commands.py::MIN_TONE_PITCH": "the audible range",
    "drone_commands.py::MAX_TONE_PITCH": "the audible range",
    "timing/tick_rate.py::TICK_RATE": "every timing in the project rests on it",
    "programs/bench.py::SUMMARY_PERIOD": "plumbing: the bench program's console summary",
    "programs/console_output.py::EXIT_TIME_LIMIT": "plumbing: the console's exit wait",
    "programs/start_up.py::EXIT_OK": "an exit code",
    "programs/start_up.py::EXIT_ERROR": "an exit code",
    "programs/start_up.py::EXIT_INTERRUPT_SIGNAL": "an exit code",
    "programs/start_up.py::_ENABLE_QUICK_EDIT_MODE": "a Windows flag",
    "programs/start_up.py::_ENABLE_EXTENDED_FLAGS": "a Windows flag",
    "programs/start_up.py::_STANDARD_INPUT_HANDLE": "a Windows handle number",
    "recording/encoding.py::FORMAT_VERSION": "the recording format's version",
    "recording/recorder.py::GIT_TIME_LIMIT": "plumbing: the wait for git at start-up",
    "programs/log_file_check.py::HOVER_THRUST_LIMIT": "the log file check's limit: it reads a log, never flies",
    "programs/log_file_check.py::M1_M3_LIMIT_PERCENT": "the log file check's limit: it reads a log, never flies",
    "programs/log_file_check.py::M1_M3_WARNING_PERCENT": "the log file check's warning: it reads a log, never flies",
    "programs/log_file_check.py::_VOLTAGE_TO_THRUST_N": "the firmware's battery compensation curve",
    "programs/log_file_check.py::_THRUST_MAX_N": "the firmware's battery compensation curve",
    "programs/log_file_check.py::_FULL_SCALE": "the width of the thrust command and the motor outputs",
}
"""Number constants that aren't tuning values, as "path::NAME": why."""


def has_a_number(value: ast.expr) -> bool:
    return any(
        isinstance(node, ast.Constant) and isinstance(node.value, int | float) and not isinstance(node.value, bool)
        for node in ast.walk(value)
    )


def number_constants(root: Path = PACKAGE_ROOT) -> list[str]:
    """Each module-level constant under `root` with a number written in its value, as "path::NAME"."""
    found: list[str] = []
    for path in sorted(root.rglob("*.py")):
        relative = path.relative_to(root).as_posix()
        for node in ast.parse(path.read_bytes()).body:
            if isinstance(node, ast.Assign):
                targets = node.targets
                value = node.value
            elif isinstance(node, ast.AnnAssign) and node.value is not None:
                targets = [node.target]
                value = node.value
            else:
                continue
            for target in targets:
                if isinstance(target, ast.Name) and CONSTANT_NAME.fullmatch(target.id) and has_a_number(value):
                    found.append(f"{relative}::{target.id}")
    return found


def test_every_number_constant_is_listed_as_not_a_tuning_value() -> None:
    unlisted = [constant for constant in number_constants() if constant not in NOT_TUNING_VALUES]

    assert unlisted == [], "make each a field of a tuning group, or add it to NOT_TUNING_VALUES with why"


def test_the_constant_scanner_sees_a_real_constant() -> None:
    assert "timing/tick_rate.py::TICK_RATE" in number_constants()


@pytest.mark.parametrize(
    "source",
    ["LIMIT = 0.5", "LIMIT: float = 0.5", "_LIMIT = 0.5", "LIMIT = OTHER - 0.5"],
    ids=["plain", "annotated", "private", "computed with a number"],
)
def test_the_constant_scanner_sees_every_form_of_a_constant(source: str, tmp_path: Path) -> None:
    (tmp_path / "module.py").write_text(source, encoding="utf-8")

    [constant] = number_constants(tmp_path)

    assert constant.removeprefix("module.py::").lstrip("_") == "LIMIT"


def every_module() -> list[ModuleType]:
    """Every module under src/crazyflie_behavior, imported."""
    return [
        importlib.import_module(module.name)
        for module in pkgutil.walk_packages(crazyflie_behavior.__path__, prefix="crazyflie_behavior.")
    ]


def is_number(value: object) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)


def is_tuning_group(value: object) -> bool:
    """Whether `value` is a class with a tuning group's shape: a dataclass with fields, all numbers with a default.
    Nothing else marks one, so this also finds a group its author forgot to list in a run."""
    if not isinstance(value, type) or not is_dataclass(value):
        return False
    return len(fields(value)) > 0 and all(is_number(value_field.default) for value_field in fields(value))


def test_every_tuning_group_is_in_a_run() -> None:
    """In the shared groups or a program's own: a group no run builds is never logged, recorded or set."""
    modules = every_module()
    every_group = {
        value
        for module in modules
        for value in vars(module).values()
        if is_tuning_group(value) and value.__module__ == module.__name__
    }
    own_groups: list[TuningGroup] = [
        group for module in modules for group in getattr(module, "OWN_TUNING_DEFAULTS", {}).values()
    ]
    in_a_run = {type(group) for group in (*SharedFlightTuning().get_groups().values(), *own_groups)}

    assert in_a_run <= every_group, "the scan missed a group that a run has"
    assert every_group - in_a_run == set()


def test_the_lowest_flight_box_floor_is_above_the_final_descent_height() -> None:
    """A take-off's target is in the flight box, so it's always above the height where the initial climb ends. The two
    are in different tuning groups. The default is always inside the range."""
    tuning = SharedFlightTuning()
    floor_range = get_override_range_for(tuning.safety, "flight_box_min_height")

    assert floor_range is not None
    assert floor_range.lowest > tuning.take_off_and_landing.final_descent_height


MOVE_PEAK_SPEED_FACTOR = 2.5
"""A move's top speed may be up to this many times its average speed. From rest, the firmware's curve peaks at 2.19
times the average, so this leaves some room (ADR-0126)."""


def test_a_move_from_rest_stays_under_the_velocity_cap() -> None:
    """At the highest average speed a run may set. The two are in different tuning groups, since the safety layer can't
    import the Crazyflie adapter's (ADR-0126). The default is always inside the range."""
    tuning = SharedFlightTuning()
    pace_range = get_override_range_for(tuning.safety, "move_max_average_speed")

    assert pace_range is not None
    assert MOVE_PEAK_SPEED_FACTOR * pace_range.highest <= tuning.drone_profile.velocity_cap
