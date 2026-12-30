"""The mock adapter's fake drone (ADR-0118). `test_mock_adapter.py` flies it."""

import pytest

from crazyflie_behavior.drone.fake_drone import FakeDrone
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
