"""The failsafe landing with the Crazyflie adapter, against the shared fake cflib (ADR-0039, ADR-0107).

The safety layer decides to land from a failed pre-check alone; the adapter
decides what a landing means. Right after a take-off the drone status doesn't
show flying yet, and the landing must still go out. During the initial climb,
it goes out as the final descent, level from where the drone is (ADR-0049).
"""

# pyright: reportPrivateUsage=false

import struct
from typing import Any

import pytest
from tests.default_tuning import (
    SAFETY_TUNING,
    TAKE_OFF_AND_LANDING_TUNING,
    crazyflie_adapter_with_defaults,
    tick_context_with_defaults,
)
from tests.drone.crazyflie.adapter_test_helpers import send_down_range, send_state, update_from_a_new_snapshot
from tests.fake_cflib import FakeCflib, StreamingSimClock
from tests.safety.safety_test_helpers import get_rules

from crazyflie_behavior.drone.crazyflie.adapter import CrazyflieAdapter
from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.safety.requests import SafetyRule
from crazyflie_behavior.safety.safety_layer import SafetyLayer
from crazyflie_behavior.snapshot import DroneStatus
from crazyflie_behavior.timing.clock import SimClock

ON_THE_FLOOR = DroneStatus(
    is_armed=True, is_flying=False, is_crashed=False, is_tumbled=False, can_arm=False, is_locked=False
)
FLYING = DroneStatus(is_armed=True, is_flying=True, is_crashed=False, is_tumbled=False, can_arm=False, is_locked=False)
TICK = 0.05
CLIMBING_HEIGHT = TAKE_OFF_AND_LANDING_TUNING.final_descent_height - 0.05
"""Meters: below the final descent height, so the tick's update keeps the initial climb going."""
PAST_THE_GRACE = TAKE_OFF_AND_LANDING_TUNING.take_off_status_grace + 0.2
"""Seconds from the take-off: past its grace, with the failing tick still inside the initial climb's time limit, so the
update doesn't land before the failsafe does (`fail_the_pre_check_and_send` checks)."""


@pytest.fixture
def clock(fake_cflib: FakeCflib) -> StreamingSimClock:
    return StreamingSimClock(fake_cflib, start=10.0)


def adapter_after_a_take_off(clock: SimClock, fake_cflib: FakeCflib) -> CrazyflieAdapter:
    """Connected, updated once, then taken off. The calls a test checks start at the take-off."""
    adapter = crazyflie_adapter_with_defaults(clock)
    adapter.connect()
    update_from_a_new_snapshot(adapter)
    fake_cflib.mark_calls()
    adapter.take_off(0.5)
    return adapter


def report_everything(fake_cflib: FakeCflib, status: DroneStatus, battery_voltage: float) -> None:
    """Every value the pre-check needs, from a drone at CLIMBING_HEIGHT."""
    send_state(fake_cflib, status=status, position=Vector3(0.0, 0.0, CLIMBING_HEIGHT), velocity=Vector3.ZERO)
    send_down_range(fake_cflib, CLIMBING_HEIGHT)  # with the fake's velocity uncertainty, 0.01
    for _ in range(2):  # the low-battery limit needs two readings in a row (ADR-0069)
        fake_cflib.send("battery", {"pm.vbat": battery_voltage})


def sent_since_mark(fake_cflib: FakeCflib, name: str) -> list[Any]:
    """The calls to `name` since the mark, with their `args` and `kwargs`."""
    return fake_cflib.calls_since_mark(name)


def level_setpoints(fake_cflib: FakeCflib) -> list[float]:
    """The vertical speed of each level setpoint sent since the mark, in order (meters per second, up)."""
    return [struct.unpack("<Bffff", sent.args[0].data)[4] for sent in sent_since_mark(fake_cflib, "cf.send_packet")]


def fail_the_pre_check_and_send(adapter: CrazyflieAdapter, clock: SimClock) -> SafetyLayer:
    """One tick, in the tick's order, with no behaviors: the snapshot, the pre-check, the update, the send. Checks that
    the update kept the initial climb going: had it landed on its own, a test would pass without the failsafe."""
    safety_layer = SafetyLayer(adapter)
    clock.advance(TICK)
    tick = tick_context_with_defaults(adapter, TICK)
    safety_layer.pre_check(tick)
    adapter.update_take_off_and_landing(tick.snapshot)
    is_in_initial_climb = adapter._take_off_and_landing.is_in_initial_climb
    assert is_in_initial_climb, "the update ended the initial climb before the failsafe could"
    safety_layer.send(())
    return safety_layer


def test_the_failsafe_lands_during_the_take_off_grace_period_though_the_status_says_on_the_floor(
    clock: StreamingSimClock, fake_cflib: FakeCflib
) -> None:
    adapter = adapter_after_a_take_off(clock, fake_cflib)
    report_everything(fake_cflib, ON_THE_FLOOR, battery_voltage=SAFETY_TUNING.low_battery_voltage - 0.1)

    safety_layer = fail_the_pre_check_and_send(adapter, clock)

    assert get_rules(safety_layer.pre_check_failures) == [SafetyRule.LOW_BATTERY]
    # The climb's setpoints, from the take-off and the update, then the final descent's.
    assert level_setpoints(fake_cflib) == [
        pytest.approx(TAKE_OFF_AND_LANDING_TUNING.initial_climb_speed),
        pytest.approx(TAKE_OFF_AND_LANDING_TUNING.initial_climb_speed),
        pytest.approx(-TAKE_OFF_AND_LANDING_TUNING.final_descent_speed),
    ]
    assert not sent_since_mark(fake_cflib, "cf.high_level_commander.stop")  # the motors keep running until touchdown


def test_the_failsafe_on_a_drone_that_never_flew_just_stops_the_motors(
    clock: StreamingSimClock, fake_cflib: FakeCflib
) -> None:
    adapter = adapter_after_a_take_off(clock, fake_cflib)
    clock.advance(PAST_THE_GRACE)  # the take-off never took effect
    report_everything(fake_cflib, ON_THE_FLOOR, battery_voltage=SAFETY_TUNING.low_battery_voltage - 0.1)

    fail_the_pre_check_and_send(adapter, clock)

    assert not sent_since_mark(fake_cflib, "cf.high_level_commander.go_to")
    assert len(sent_since_mark(fake_cflib, "cf.high_level_commander.stop")) == 1


def test_the_failsafe_lands_a_flying_drone(clock: StreamingSimClock, fake_cflib: FakeCflib) -> None:
    adapter = adapter_after_a_take_off(clock, fake_cflib)
    clock.advance(PAST_THE_GRACE)
    report_everything(fake_cflib, FLYING, battery_voltage=SAFETY_TUNING.low_battery_voltage - 0.1)

    fail_the_pre_check_and_send(adapter, clock)

    assert level_setpoints(fake_cflib)[-1] == pytest.approx(
        -TAKE_OFF_AND_LANDING_TUNING.final_descent_speed
    )  # the final descent
    assert not sent_since_mark(fake_cflib, "cf.high_level_commander.stop")
