"""Every drone command but the emergency stop needs a snapshot, in both adapters (ADR-0104).

A command decides from the snapshot `update_take_off_and_landing()` last handed over, so with none since `connect()`
it raises first thing and sends nothing. The emergency stop goes out at any time: the kill switch calls it on its own
thread (ADR-0013).
"""

from collections.abc import Callable
from typing import NamedTuple

import pytest
from tests.default_tuning import MockAdapterWithDefaults, crazyflie_adapter_with_defaults
from tests.fake_cflib import FakeCflib, StreamingSimClock

from crazyflie_behavior.drone.interface import DroneInterface
from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.timing.clock import SimClock

NOT_COMMANDS = {
    "connect",
    "disconnect",
    "take_snapshot",
    "get_flight_state",
    "update_take_off_and_landing",
    "drain_events",
}
"""The drone interface's methods that aren't commands: a program's and the tick step's."""

COMMANDS: dict[str, Callable[[DroneInterface], None]] = {
    "arm": lambda drone: drone.arm(),
    "disarm": lambda drone: drone.disarm(),
    "take_off": lambda drone: drone.take_off(0.5),
    "land": lambda drone: drone.land(),
    "set_velocity": lambda drone: drone.set_velocity(Vector3(0.1, 0.0, 0.0)),
    "move_to": lambda drone: drone.move_to(Vector3(1.0, 0.0, 0.5), duration=2.0),
    "hover": lambda drone: drone.hover(),
    "reset_estimate": lambda drone: drone.reset_estimate(),
    "chirp": lambda drone: drone.chirp(),
    "play_tone": lambda drone: drone.play_tone(440.0),
    "silence": lambda drone: drone.silence(),
}
"""Each command that needs a snapshot, called with arguments it accepts."""


class Connected(NamedTuple):
    """A connected adapter whose take-off and landing hasn't been updated yet."""

    drone: DroneInterface
    sent: Callable[[], list[str]]
    """What the drone has been sent since connecting: cflib calls, or the mock adapter's command log."""
    emergency_stop: str
    """What an emergency stop sends, as `sent` names it."""


def connected_crazyflie_adapter(fake_cflib: FakeCflib) -> Connected:
    """Connected on the shared fake cflib, which records every call."""
    adapter = crazyflie_adapter_with_defaults(StreamingSimClock(fake_cflib, start=10.0))
    adapter.connect()
    fake_cflib.mark_calls()
    return Connected(adapter, fake_cflib.call_names_since_mark, "cf.supervisor.send_emergency_stop")


def connected_mock_adapter(_: FakeCflib) -> Connected:
    """The fake cflib goes unused: the mock adapter has no cflib."""
    drone = MockAdapterWithDefaults(SimClock(start=10.0))
    drone.connect()
    drone.command_log.clear()
    return Connected(drone, lambda: list(drone.command_log), "emergency_stop")


ADAPTERS = {"Crazyflie adapter": connected_crazyflie_adapter, "mock adapter": connected_mock_adapter}


def test_every_command_of_the_drone_interface_but_the_emergency_stop_is_checked_here() -> None:
    """A new command fails this test until it's in `COMMANDS`, so it can't skip the rule."""
    commands = set(DroneInterface.__abstractmethods__) - NOT_COMMANDS

    assert set(COMMANDS) == commands - {"emergency_stop"}


@pytest.mark.parametrize("connected", ADAPTERS.values(), ids=ADAPTERS.keys())
@pytest.mark.parametrize("command", COMMANDS.values(), ids=COMMANDS.keys())
def test_a_command_before_the_first_snapshot_raises_and_sends_nothing(
    connected: Callable[[FakeCflib], Connected],
    command: Callable[[DroneInterface], None],
    fake_cflib: FakeCflib,
) -> None:
    drone, sent, _ = connected(fake_cflib)

    with pytest.raises(RuntimeError, match="No snapshot yet"):
        command(drone)

    assert sent() == []


@pytest.mark.parametrize("connected", ADAPTERS.values(), ids=ADAPTERS.keys())
@pytest.mark.parametrize("command", COMMANDS.values(), ids=COMMANDS.keys())
def test_after_the_first_update_no_command_raises(
    connected: Callable[[FakeCflib], Connected],
    command: Callable[[DroneInterface], None],
    fake_cflib: FakeCflib,
) -> None:
    drone, _, _ = connected(fake_cflib)
    drone.update_take_off_and_landing(drone.take_snapshot(0.0))

    command(drone)


@pytest.mark.parametrize("connected", ADAPTERS.values(), ids=ADAPTERS.keys())
def test_the_emergency_stop_goes_out_with_no_snapshot(
    connected: Callable[[FakeCflib], Connected], fake_cflib: FakeCflib
) -> None:
    drone, sent, emergency_stop = connected(fake_cflib)

    drone.emergency_stop()

    assert sent() == [emergency_stop]
