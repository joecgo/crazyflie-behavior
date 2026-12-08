"""`FaultDrone` (ADR-0112): every call reaches the drone it wraps, unchanged."""

import inspect
from unittest.mock import call, create_autospec

import pytest

from crazyflie_behavior.drone.interface import DroneInterface
from crazyflie_behavior.programs.faults.fault_drone import FaultDrone

DRONE_INTERFACE_METHODS = sorted(DroneInterface.__abstractmethods__)
"""Read from the interface, so a method added to it is tested without editing this file."""
assert "land" in DRONE_INTERFACE_METHODS  # an empty list would skip the test below, not fail it


@pytest.mark.parametrize("method_name", DRONE_INTERFACE_METHODS)
def test_every_drone_interface_method_passes_its_arguments_to_the_wrapped_drone(method_name: str) -> None:
    wrapped_drone = create_autospec(DroneInterface, instance=True)
    parameter_names = list(inspect.signature(getattr(DroneInterface, method_name)).parameters)[1:]  # not self
    arguments = [object() for _ in parameter_names]  # one distinct value each, so a dropped or swapped one shows

    getattr(FaultDrone(wrapped_drone), method_name)(*arguments)

    assert wrapped_drone.mock_calls == [getattr(call, method_name)(*arguments)]  # that call and no other
