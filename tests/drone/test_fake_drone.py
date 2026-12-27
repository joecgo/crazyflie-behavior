"""The mock adapter's fake drone (ADR-0118)."""

import pytest

from crazyflie_behavior.drone.fake_drone import FLOOR_HEIGHT, FakeDrone
from crazyflie_behavior.geometry import Vector3


@pytest.mark.parametrize("is_armed", [True, False])
def test_a_move_on_the_floor_starts_the_motors_only_of_an_armed_drone_as_on_the_drone(is_armed: bool) -> None:
    # The firmware's go_to spins up an armed drone's motors on the floor (ADR-0039); a disarmed one stays put. Both
    # adapters ignore such a move, so only one sent straight to the fake drone gets here.
    drone = FakeDrone()
    drone.move_on(0.0, 0.0)  # its first time, which every command takes
    if is_armed:
        drone.arm()

    drone.go_to(Vector3(0.0, 0.0, 0.5), 1.0)
    drone.move_on(2.0, 2.0)

    assert drone.is_flying == is_armed
    assert drone.position.z == pytest.approx(0.5 if is_armed else FLOOR_HEIGHT)


@pytest.mark.parametrize("duration", [0.0, -1.0])
def test_a_move_of_no_duration_is_a_bug_as_in_both_adapters(duration: float) -> None:
    # Take-off and landing sends its own moves straight to the fake drone, so a tuning of 0 s for one would otherwise
    # reach the straight line's division by the duration.
    drone = FakeDrone()
    drone.move_on(0.0, 0.0)  # its first time, which every command takes
    drone.arm()

    with pytest.raises(ValueError, match="duration"):
        drone.go_to(Vector3(0.0, 0.0, 0.5), duration)
