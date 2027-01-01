"""Each safety rule alone, with the value it needs missing: it gives the answer of the rule that requires the value. The
public functions can't show this, since they report each broken rule once."""

# The rules are private, and only calling one alone shows what it answers.
# pyright: reportPrivateUsage=false

from collections.abc import Callable
from dataclasses import replace

import pytest
from tests.safety.safety_test_helpers import FLYING, IN_FLIGHT, snapshot, tick_context

from crazyflie_behavior.drone_commands import HighLevelMove, RelativeHighLevelMove
from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.safety.requests import BrokenRule
from crazyflie_behavior.safety.rules import (
    _require_battery_voltage,
    _require_drone_status,
    _require_flow_in_flight,
    _require_known_move_offset,
    _require_landing_approach_speed,
    _require_no_crash,
    _require_no_low_battery,
    _require_no_move_up,
    _require_no_sideways_move,
    _require_no_tumble,
    _require_short_landing_approach,
    _require_take_off_height_speed,
    _require_velocity_uncertainty,
)
from crazyflie_behavior.safety.tick_context import TickContext

type Rule = Callable[[TickContext], BrokenRule | None]
type MoveRule = Callable[[HighLevelMove | RelativeHighLevelMove, TickContext], BrokenRule | None]


@pytest.mark.parametrize(
    ("rule", "requiring_rule"),
    [
        (_require_no_crash, _require_drone_status),
        (_require_no_tumble, _require_drone_status),
        (_require_no_low_battery, _require_battery_voltage),
        (_require_flow_in_flight, _require_velocity_uncertainty),
    ],
)
def test_a_rule_whose_value_is_missing_gives_the_requiring_rules_answer(rule: Rule, requiring_rule: Rule) -> None:
    nothing_arrived = replace(snapshot(FLYING), drone_status=None, battery_voltage=None, velocity_uncertainty=None)
    tick = tick_context(nothing_arrived, IN_FLIGHT)

    answer = rule(tick)

    assert answer is not None
    assert answer == requiring_rule(tick)


@pytest.mark.parametrize(
    "rule",
    [
        _require_no_sideways_move,
        _require_no_move_up,
        _require_take_off_height_speed,
        _require_landing_approach_speed,
        _require_short_landing_approach,
    ],
)
def test_a_move_rule_without_a_position_estimate_gives_the_requiring_rules_answer(rule: MoveRule) -> None:
    move = HighLevelMove(Vector3(0.0, 0.0, 0.25), duration=1.0)
    tick = tick_context(replace(snapshot(FLYING), position_estimate=None), IN_FLIGHT)

    answer = rule(move, tick)

    assert answer is not None
    assert answer == _require_known_move_offset(move, tick)
