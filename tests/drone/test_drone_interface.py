"""The drone interface (ADR-0008): both adapters provide all of it."""

import dataclasses
from collections.abc import Callable

import pytest
from tests.command_examples import COMMAND_EXAMPLES
from tests.default_tuning import crazyflie_adapter_with_defaults
from tests.fake_cflib import FakeCflib, StreamingSimClock
from tests.type_alias_helpers import one_case_per_class_in

from crazyflie_behavior.drone.crazyflie.adapter import CrazyflieAdapter
from crazyflie_behavior.drone.mock_adapter import MockAdapter
from crazyflie_behavior.drone_commands import DroneCommand
from crazyflie_behavior.timing.clock import Clock, SimClock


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


@pytest.mark.parametrize("make_adapter", [crazyflie_adapter_with_defaults, MockAdapter])
def test_each_field_holds_the_adapters_function_of_its_name(
    make_adapter: Callable[[Clock], CrazyflieAdapter | MockAdapter],
) -> None:
    """Pyright can't tell two functions of the same shape apart."""
    adapter = make_adapter(SimClock())

    interface = adapter.make_interface()

    for field in dataclasses.fields(interface):
        assert getattr(interface, field.name) == getattr(adapter, field.name)
