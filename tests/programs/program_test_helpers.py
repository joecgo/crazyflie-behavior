"""Has a program fly the test's own mock drone, for the program tests."""

import signal
from collections.abc import Callable
from types import ModuleType
from typing import Any
from unittest.mock import create_autospec

import pytest
from tests.loop.flight_test_helpers import WatchedDrone

from crazyflie_behavior.drone.interface import DroneInterface
from crazyflie_behavior.programs import start_up
from crazyflie_behavior.snapshot import Snapshot


def use_drone(monkeypatch: pytest.MonkeyPatch, program: ModuleType, drone: WatchedDrone | DroneInterface) -> Any:
    """Has `program` fly `drone` instead of making its own. Returns the stand-in for `make_drone`, a mock that knows
    what it was called with."""
    interface = drone.make_interface() if isinstance(drone, WatchedDrone) else drone
    make_drone = create_autospec(start_up.make_drone, return_value=interface)
    monkeypatch.setattr(program, "make_drone", make_drone)
    return make_drone


def send_the_interrupt_signal() -> None:
    signal.raise_signal(signal.SIGINT)


def once_at(height: float, act: Callable[[], None]) -> Callable[[int, Snapshot], Snapshot]:
    """For a `WatchedDrone`'s `change_snapshot`: calls `act` at the first snapshot that shows the drone at `height`
    meters or above, and changes nothing itself."""
    has_acted = False

    def act_once(_number: int, snapshot: Snapshot) -> Snapshot:
        nonlocal has_acted
        position = snapshot.position_estimate
        if not has_acted and position is not None and position.value.z >= height:
            has_acted = True
            act()
        return snapshot

    return act_once
