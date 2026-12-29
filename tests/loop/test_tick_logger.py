"""The tick logger (ADR-0129): when a refusal is logged."""

import logging

import pytest

from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.loop.tick_logger import TickLogger
from crazyflie_behavior.safety.requests import (
    Arm,
    Attempt,
    BrokenRule,
    CommandRequest,
    JudgedRequest,
    MoveTo,
    Refused,
    SafetyRule,
    TakeOff,
)


def refuse(request: CommandRequest, *broken_rules: BrokenRule) -> Attempt:
    """An attempt whose only request was refused."""
    return Attempt((JudgedRequest(request, Refused(broken_rules)),))


FLYING = BrokenRule(SafetyRule.ALREADY_FLYING, "the drone is flying")
AT_3_50_V = BrokenRule(SafetyRule.BATTERY_BELOW_TAKE_OFF_LIMIT, "battery at 3.50 V")
AT_3_49_V = BrokenRule(SafetyRule.BATTERY_BELOW_TAKE_OFF_LIMIT, "battery at 3.49 V")
OUTSIDE = BrokenRule(SafetyRule.OUTSIDE_FLIGHT_BOX, "outside the flight box")
LANDING = BrokenRule(SafetyRule.LANDING, "the drone is landing")

ARM = refuse(Arm(), FLYING)
TAKE_OFF = refuse(TakeOff(0.5), FLYING)
MOVE_OUTSIDE = refuse(MoveTo(Vector3(9.0, 0.0, 0.5)), OUTSIDE)
MOVE_WHILE_LANDING = refuse(MoveTo(Vector3(0.0, 0.0, 0.5)), LANDING)

ARM_LINE = "Refused Arm(): the drone is flying"
TAKE_OFF_LINE = "Refused TakeOff(height=0.5): the drone is flying"


@pytest.mark.parametrize(
    ("ticks", "lines"),
    [
        pytest.param([(ARM,), (ARM,), (ARM,)], [ARM_LINE], id="one refusal on every tick"),
        # The same rule, so the request's type is what tells them apart.
        pytest.param([(ARM, TAKE_OFF)] * 3, [ARM_LINE, TAKE_OFF_LINE], id="two refusals on every tick"),
        pytest.param([(ARM, ARM, ARM)], [ARM_LINE], id="three attempts of one tick"),
        pytest.param([(ARM,), (), (ARM,)], [ARM_LINE, ARM_LINE], id="stops for a tick and comes back"),
        pytest.param(
            [(refuse(TakeOff(0.5), AT_3_50_V),), (refuse(TakeOff(0.5), AT_3_49_V),)],
            ["Refused TakeOff(height=0.5): battery at 3.50 V"],
            id="a new number in the message",
        ),
        pytest.param(
            [(TAKE_OFF,), (refuse(TakeOff(0.5), FLYING, AT_3_50_V),)],
            [TAKE_OFF_LINE, "Refused TakeOff(height=0.5): the drone is flying; battery at 3.50 V"],
            id="a second rule joins on the next tick",
        ),
        # The same type of request, so the rule is what tells them apart.
        pytest.param(
            [(MOVE_WHILE_LANDING, MOVE_OUTSIDE)],
            [
                "Refused MoveTo(position=Vector3(x=0.0, y=0.0, z=0.5), duration=None): the drone is landing",
                "Refused MoveTo(position=Vector3(x=9.0, y=0.0, z=0.5), duration=None): outside the flight box",
            ],
            id="two new refusals on one tick",
        ),
    ],
)
def test_a_refusal_is_logged_once_per_streak(
    ticks: list[tuple[Attempt, ...]], lines: list[str], caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)
    tick_logger = TickLogger()

    for attempts in ticks:
        tick_logger.write(attempts, ())

    assert caplog.messages == lines
