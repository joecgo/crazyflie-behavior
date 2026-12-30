"""The failsafe landing all the way to the shared fake cflib (ADR-0039, ADR-0107): a low battery just after a take-off.

The drone status shows a take-off late, so right after one it still says on the floor, and the landing must go out
anyway. A drone that never lifted gets a motor stop instead.
"""

import pytest
from tests.default_tuning import (
    DECISION_TUNING,
    SAFETY_TUNING,
    TAKE_OFF_AND_LANDING_TUNING,
    TICK_TUNING,
    crazyflie_adapter_with_defaults,
)
from tests.drone.crazyflie.adapter_test_helpers import FLYING, ON_THE_FLOOR, send_down_range, send_state
from tests.fake_cflib import FakeCflib, StreamingSimClock
from tests.safety.safety_test_helpers import get_rules

from crazyflie_behavior.behaviors.behavior import Behavior, BehaviorStatus, Decision
from crazyflie_behavior.behaviors.take_off_and_landing import take_off
from crazyflie_behavior.flight_state import PhaseEndReason
from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.loop.tick_step import BehaviorTickStep
from crazyflie_behavior.safety.requests import Refusal, SafetyRule
from crazyflie_behavior.safety.tick_context import TickContext
from crazyflie_behavior.snapshot import DroneStatus

TICK = 0.05
CLIMBING_HEIGHT = TAKE_OFF_AND_LANDING_TUNING.final_descent_height - 0.05
"""Meters: below the final descent height, so the initial climb is still going on."""
PAST_THE_GRACE = TAKE_OFF_AND_LANDING_TUNING.take_off_status_grace + 0.2
"""Seconds from the take-off: from here on, the drone status is believed."""
LEVEL_SETPOINT = "cf.send_packet"
MOTOR_STOP = [
    "cf.commander.send_stop_setpoint",
    "cf.high_level_commander.stop",
    "cf.commander.send_notify_setpoint_stop",
]


class TakesOff(Behavior[None]):
    start_state = None

    def decide(self, state: None, tick: TickContext, refusals: tuple[Refusal, ...]) -> Decision[None]:
        step = take_off(tick, 0.5)
        assert not isinstance(step, PhaseEndReason)
        return Decision(BehaviorStatus.RUNNING, state, movement=step)


@pytest.mark.parametrize(
    ("status", "seconds_after_the_take_off", "sent"),
    [
        (ON_THE_FLOOR, TICK, [LEVEL_SETPOINT]),
        (FLYING, PAST_THE_GRACE, [LEVEL_SETPOINT]),
        (ON_THE_FLOOR, PAST_THE_GRACE, MOTOR_STOP),
    ],
    ids=["in the take-off grace", "flying", "never lifted"],
)
def test_a_low_battery_after_a_take_off_lands_or_stops_the_motors_of_a_drone_that_never_lifted(
    status: DroneStatus, seconds_after_the_take_off: float, sent: list[str], fake_cflib: FakeCflib
) -> None:
    clock = StreamingSimClock(fake_cflib, start=10.0)
    adapter = crazyflie_adapter_with_defaults(clock)
    tick_step = BehaviorTickStep(adapter.make_interface(), TakesOff(), DECISION_TUNING, TICK_TUNING)
    tick_step.connect()
    send_state(fake_cflib, status=ON_THE_FLOOR)
    tick_step.run(clock.now(), 0.0)  # the take-off

    clock.advance(seconds_after_the_take_off)
    send_state(fake_cflib, status=status, position=Vector3(0.0, 0.0, CLIMBING_HEIGHT))
    send_down_range(fake_cflib, CLIMBING_HEIGHT)
    fake_cflib.send("battery", {"pm.vbat": SAFETY_TUNING.low_battery_voltage - 0.1})
    tick_step.run(clock.now(), seconds_after_the_take_off)  # the first low reading: not enough yet (ADR-0069)
    fake_cflib.mark_calls()
    clock.advance(TICK)
    fake_cflib.send("battery")
    tick_step.run(clock.now(), TICK)

    assert get_rules(tick_step.result.pre_check_failures) == [SafetyRule.LOW_BATTERY]
    assert fake_cflib.call_names_since_mark() == sent
