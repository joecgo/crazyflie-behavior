"""The mock adapter's fake drone (ADR-0118)."""

import pytest

from crazyflie_behavior.drone.fake_drone import FakeDrone
from crazyflie_behavior.geometry import Vector3


@pytest.mark.parametrize("duration", [0.0, -1.0])
def test_a_move_of_no_duration_is_a_bug_as_in_both_adapters(duration: float) -> None:
    # Take-off and landing sends its own moves straight to the fake drone, so a tuning of 0 s for one would otherwise
    # reach the straight line's division by the duration.
    drone = FakeDrone()
    drone.move_on(0.0, 0.0)  # its first time, which every command takes
    drone.arm()

    with pytest.raises(ValueError, match="duration"):
        drone.go_to(Vector3(0.0, 0.0, 0.5), duration)
