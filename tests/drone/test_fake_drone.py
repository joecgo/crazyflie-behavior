"""The mock adapter's fake drone (ADR-0118). `test_mock_adapter.py` flies it."""

import pytest

from crazyflie_behavior.drone.fake_drone import SETPOINT_CUT_MOTORS_AFTER, FakeDrone
from crazyflie_behavior.geometry import Vector3


@pytest.mark.parametrize("duration", [0.0, -1.0])
def test_a_move_of_no_duration_is_at_its_target_at_once(duration: float) -> None:
    """As on the drone, and never a division by 0 in the middle of a tick."""
    target = Vector3(0.0, 0.0, 0.5)
    drone = FakeDrone()
    drone.move_on(0.0, 0.0)  # its first time, which every command takes
    drone.arm()

    drone.go_to(target, duration)
    drone.move_on(0.0, 0.0)

    assert drone.position == target
    assert drone.velocity == Vector3.ZERO


def test_a_motor_stop_ends_the_setpoint_stream_so_its_timeout_never_disarms_the_drone() -> None:
    drone = FakeDrone()
    drone.move_on(0.0, 0.0)
    drone.arm()
    drone.send_level_setpoint(0.3)

    drone.stop_motors()
    drone.move_on(SETPOINT_CUT_MOTORS_AFTER + 1.0, 0.05)

    assert drone.is_armed
