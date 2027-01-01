"""Command requests and verdicts (ADR-0030, ADR-0053)."""

import math

import pytest
from tests.command_examples import make_take_off

from crazyflie_behavior.drone_commands import MAX_TONE_PITCH, MIN_TONE_PITCH, Tone
from crazyflie_behavior.safety.requests import Refused, SafetyRule


@pytest.mark.parametrize("height", [0.0, -0.5, math.nan, math.inf])
def test_a_take_off_height_that_isnt_positive_is_a_bug(height: float) -> None:
    with pytest.raises(ValueError, match="height"):
        make_take_off(height)


def test_a_tone_from_the_lowest_to_the_highest_pitch_people_hear_is_allowed() -> None:
    assert Tone(MIN_TONE_PITCH).pitch == MIN_TONE_PITCH
    assert Tone(MAX_TONE_PITCH).pitch == MAX_TONE_PITCH


@pytest.mark.parametrize("pitch", [MIN_TONE_PITCH - 0.5, MAX_TONE_PITCH + 0.5, 0.0, math.nan, math.inf])
def test_a_tone_pitch_people_cant_hear_is_a_bug(pitch: float) -> None:
    with pytest.raises(ValueError, match="Tone pitch must be 20-20000 Hz"):
        Tone(pitch)


def test_a_refusal_with_no_broken_rule_is_a_bug() -> None:
    with pytest.raises(ValueError, match="needs a broken rule"):
        Refused(())


RECORDED_RULE_NAMES = {
    "unusable_position_estimate",
    "unusable_drone_status",
    "unusable_down_range",
    "unusable_battery_voltage",
    "unusable_velocity_uncertainty",
    "low_battery",
    "crashed",
    "tumbled",
    "no_flow",
    "not_armed",
    "already_flying",
    "battery_below_take_off_limit",
    "no_floor_reading",
    "unusable_velocity_estimate",
    "estimate_moving",
    "estimate_off_reset_point",
    "not_in_initial_climb",
    "not_taking_off",
    "climb_over",
    "climb_not_done",
    "in_initial_climb",
    "approach_over",
    "already_descending",
    "descent_over",
    "touchdown_not_confirmed",
    "wrong_climb_speed",
    "wrong_descent_speed",
    "blind_descent_too_short",
    "wrong_velocity",
    "moves_sideways",
    "landing_goes_up",
    "move_too_fast",
    "landing_step_too_long",
    "not_a_hover",
    "not_flying",
    "taking_off",
    "landing",
    "outside_flight_box",
    "target_not_finite",
    "flight_over",
    "steering_mode_unavailable",
}
"""Every name a recording may hold. Only add to it: committed recordings hold these (ADR-0131)."""
RULE_NAMES_OUT_OF_USE = {"landing_goes_up", "landing_step_too_long"}
"""Only add to it: a recording may still hold one, so no rule gets it again."""


def test_every_safety_rule_keeps_its_recorded_name() -> None:
    assert {rule.value for rule in SafetyRule} == RECORDED_RULE_NAMES - RULE_NAMES_OUT_OF_USE
    assert [rule.value for rule in SafetyRule] == [rule.name.lower() for rule in SafetyRule]
