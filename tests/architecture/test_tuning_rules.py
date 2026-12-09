"""Fitness functions for ADR-0115: a constant with a number in it is a tuning value a run logs, or is listed.

The constants are read from the source files. The tuning values' names come from calling the programs' own
functions. A module-level constant with a number written in its value must have its name, in lower case, in a
tuning group, or be in NOT_TUNING_VALUES with the reason. One computed only from other constants isn't checked:
they are.
"""

import ast
import re
from pathlib import Path

import pytest

from crazyflie_behavior.behaviors.hover_test import TAKE_OFF_HEIGHT
from crazyflie_behavior.programs.failsafe import FAILSAFE_TAKE_OFF_HEIGHT, failsafe_tuning_groups
from crazyflie_behavior.programs.hover import hover_test_tuning_group
from crazyflie_behavior.programs.rescue_landing import rescue_landing_tuning_group
from crazyflie_behavior.programs.tuning_values import shared_tuning_groups

REPO_ROOT = Path(__file__).resolve().parents[2]
PACKAGE_ROOT = REPO_ROOT / "src" / "crazyflie_behavior"

CONSTANT_NAME = re.compile(r"_?[A-Z][A-Z0-9_]*")

NOT_TUNING_VALUES: dict[str, str] = {
    "drone/crazyflie/adapter.py::TOUCHDOWN_POLL_PERIOD": "derived from TICK_RATE",
    "drone/crazyflie/commands.py::DEFAULT_YAW_RAD": "the world frame's convention",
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
    "drone/mock_adapter.py::VELOCITY_UNCERTAINTY_WITH_FLOW": "the mock's simulated world",
    "drone/mock_adapter.py::VELOCITY_UNCERTAINTY_WITHOUT_FLOW": "the mock's simulated world",
    "drone/mock_adapter.py::SETPOINT_STOP_FOLLOWING_AFTER": "the mock's simulated world",
    "drone/mock_adapter.py::SETPOINT_CUT_MOTORS_AFTER": "the mock's simulated world",
    "behaviors/hover_test.py::CHARGE_OCTAVE": "the Charge melody's notes",
    "behaviors/hover_test.py::CHARGE": "the Charge melody's notes",
    "behaviors/hover_test.py::CONCERT_PITCH": "the Charge melody's tuning pitch (A4)",
    "behaviors/hover_test.py::_SEMITONES_ABOVE_C": "the Charge melody's notes",
    "behaviors/hover_test.py::_CHARGE_NOTE_STARTS": "derived from the Charge melody's notes",
    "safety/requests.py::MIN_TONE_PITCH": "the audible range",
    "safety/requests.py::MAX_TONE_PITCH": "the audible range",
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
}
"""Number constants that aren't tuning values, as "path::NAME": why."""

SHARED_NAMES = {"HEIGHT_TOLERANCE": ["behaviors/failsafe_test.py", "behaviors/hover_test.py"]}
"""Tuning values' names that more than one file uses. Each file's constant is in its own program's tuning group."""


def tuning_value_names() -> set[str]:
    groups = (
        *shared_tuning_groups(),
        hover_test_tuning_group(TAKE_OFF_HEIGHT),
        *failsafe_tuning_groups(FAILSAFE_TAKE_OFF_HEIGHT),
        rescue_landing_tuning_group(),
    )
    return {name for group in groups for name, _ in group.values}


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
                targets, value = node.targets, node.value
            elif isinstance(node, ast.AnnAssign) and node.value is not None:
                targets, value = [node.target], node.value
            else:
                continue
            for target in targets:
                if isinstance(target, ast.Name) and CONSTANT_NAME.fullmatch(target.id) and has_a_number(value):
                    found.append(f"{relative}::{target.id}")
    return found


def test_every_number_constant_is_a_tuning_value_or_listed() -> None:
    names = tuning_value_names()
    unlogged = [
        constant
        for constant in number_constants()
        if constant not in NOT_TUNING_VALUES and constant.split("::")[1].lstrip("_").lower() not in names
    ]

    assert unlogged == [], "add each to a shared or a program's own tuning group, or to NOT_TUNING_VALUES with why"


def test_no_two_files_share_a_tuning_values_name() -> None:
    """The rule above goes by name, so a second file's constant would pass it without being logged."""
    paths_by_name: dict[str, list[str]] = {}
    for constant in number_constants():
        if constant not in NOT_TUNING_VALUES:
            path, name = constant.split("::")
            paths_by_name.setdefault(name.lstrip("_"), []).append(path)

    assert {name: paths for name, paths in paths_by_name.items() if len(paths) > 1} == SHARED_NAMES


def test_the_constant_scanner_sees_a_real_constant() -> None:
    assert "safety/safety_layer.py::LOW_BATTERY_VOLTAGE" in number_constants()


@pytest.mark.parametrize(
    "source",
    ["LIMIT = 0.5", "LIMIT: float = 0.5", "_LIMIT = 0.5", "LIMIT = OTHER - 0.5"],
    ids=["plain", "annotated", "private", "computed with a number"],
)
def test_the_constant_scanner_sees_every_form_of_a_constant(source: str, tmp_path: Path) -> None:
    (tmp_path / "module.py").write_text(source, encoding="utf-8")

    [constant] = number_constants(tmp_path)

    assert constant.removeprefix("module.py::").lstrip("_") == "LIMIT"
