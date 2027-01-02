"""A run's tuning after its `--set` tuning overrides (ADR-0116)."""

import re
from dataclasses import dataclass, replace

import pytest
from tests.default_tuning import HOVER_TEST_TUNING

from crazyflie_behavior.programs.tuning_values import SharedFlightTuning, TuningOverride, build_flight_tuning
from crazyflie_behavior.safety.limits import SafetyTuning
from crazyflie_behavior.tuning import make_overridable_field


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        (["hover_test.take_off_height"], "expected GROUP.NAME=VALUE"),
        (["take_off_height=0.8"], "expected GROUP.NAME=VALUE"),
        (["hover.take_off_height=0.8"], "no tuning group is named hover"),
        (["hover_test.height=0.8"], "hover_test has no tuning value named height"),
        (["hover_test.height_tolerance=0.1"], "hover_test.height_tolerance has no override range"),
        (["hover_test.take_off_height=high"], "hover_test.take_off_height must be a number: high"),
        (["tick.attempt_limit=2.5"], "tick.attempt_limit must be a whole number: 2.5"),
        (
            ["hover_test.take_off_height=0.8", "hover_test.take_off_height=0.6"],
            "hover_test.take_off_height is set twice",
        ),
    ],
    ids=[
        "no value",
        "no group",
        "unknown group",
        "unknown value",
        "no override range",
        "not a number",
        "not a whole number",
        "set twice",
    ],
)
def test_a_set_argument_is_refused_with_its_message(arguments: list[str], message: str) -> None:
    with pytest.raises(ValueError, match=re.escape(message)):
        build_flight_tuning(SharedFlightTuning(), {"hover_test": HOVER_TEST_TUNING}, arguments)


@dataclass(frozen=True, slots=True)
class SafetyTuningWithARange(SafetyTuning):
    """The safety group with a range on one value: no shared value has one yet."""

    low_battery_voltage: float = make_overridable_field(
        SafetyTuning().low_battery_voltage, lowest=3.0, highest=3.4, unit="V"
    )


def test_a_set_shared_value_reaches_its_group_and_keeps_its_default() -> None:
    shared_tuning = replace(SharedFlightTuning(), safety=SafetyTuningWithARange())

    tuning = build_flight_tuning(shared_tuning, {}, ["safety.low_battery_voltage=3.3"])

    assert tuning.shared.safety.low_battery_voltage == 3.3
    assert tuning.overrides == (
        TuningOverride("safety", "low_battery_voltage", 3.3, SafetyTuning().low_battery_voltage),
    )
