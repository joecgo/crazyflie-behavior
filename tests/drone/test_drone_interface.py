"""The drone interface (ADR-0008): both adapters provide all of it."""

import dataclasses

import pytest
from tests.command_examples import COMMAND_EXAMPLES
from tests.default_tuning import (
    DRONE_PROFILE,
    LINK_TUNING,
    LOG_PERIODS,
    READING_LIMITS,
    TAKE_OFF_AND_LANDING_TUNING,
    crazyflie_adapter_with_defaults,
)
from tests.fake_cflib import FakeCflib, StreamingSimClock
from tests.type_alias_helpers import one_case_per_class_in

from crazyflie_behavior.drone.crazyflie.adapter import CrazyflieAdapter, CrazyflieSettings
from crazyflie_behavior.drone.interface import DroneInterface
from crazyflie_behavior.drone.mock_adapter import MockAdapter
from crazyflie_behavior.drone_commands import DroneCommand
from crazyflie_behavior.timing.clock import SimClock


@pytest.mark.parametrize("command_type", one_case_per_class_in(DroneCommand))
def test_both_adapters_handle_every_command(command_type: type, fake_cflib: FakeCflib) -> None:
    """A new command that one of them forgets would raise in the air, or do nothing."""
    clock = StreamingSimClock(fake_cflib, start=10.0)
    crazyflie, mock = crazyflie_adapter_with_defaults(clock), MockAdapter(clock)
    for adapter in (crazyflie, mock):
        adapter.connect()
        adapter.take_snapshot(0.0)
    fake_cflib.mark_calls()

    for adapter in (crazyflie, mock):
        adapter.send(COMMAND_EXAMPLES[command_type])

    assert fake_cflib.call_names_since_mark() != []


MOCK = MockAdapter(SimClock())
CRAZYFLIE = CrazyflieAdapter(SimClock())
CRAZYFLIE_SETTINGS = CrazyflieSettings(
    READING_LIMITS, TAKE_OFF_AND_LANDING_TUNING, LINK_TUNING, LOG_PERIODS, DRONE_PROFILE
)
FUNCTION_NAMES = {field.name for field in dataclasses.fields(DroneInterface)}


@pytest.mark.parametrize(
    ("adapter", "interface", "names"),
    [
        (CRAZYFLIE, CRAZYFLIE.make_interface(CRAZYFLIE_SETTINGS), FUNCTION_NAMES - {"connect"}),
        (MOCK, MOCK.make_interface(), FUNCTION_NAMES),
    ],
    ids=["Crazyflie", "mock"],
)
def test_each_field_holds_the_adapters_function_of_its_name(
    adapter: CrazyflieAdapter | MockAdapter, interface: DroneInterface, names: set[str]
) -> None:
    """Pyright can't tell two functions of the same shape apart. The Crazyflie adapter's `connect` is left out: the
    interface's own passes it the settings, and the adapter's tests connect through that one."""
    for name in names:
        assert getattr(interface, name) == getattr(adapter, name)
