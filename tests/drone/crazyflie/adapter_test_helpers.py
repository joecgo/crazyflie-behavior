# cflib has no type stubs; its bit positions are plain ints.
# pyright: reportMissingTypeStubs=false

"""Helpers for the Crazyflie adapter's tests on the shared fake cflib (ADR-0106, ADR-0107)."""

import inspect
import re
from typing import Protocol, cast
from unittest.mock import NonCallableMock

from cflib.crazyflie.supervisor import (
    BIT_CAN_BE_ARMED,
    BIT_IS_ARMED,
    BIT_IS_CRASHED,
    BIT_IS_FLYING,
    BIT_IS_LOCKED,
    BIT_IS_TUMBLED,
)
from tests.fake_cflib import FakeCflib

from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.snapshot import DroneStatus

FLYING = DroneStatus(is_armed=True, is_flying=True, is_crashed=False, is_tumbled=False, can_arm=False, is_locked=False)
ON_THE_FLOOR = DroneStatus(
    is_armed=True, is_flying=False, is_crashed=False, is_tumbled=False, can_arm=False, is_locked=False
)

# --- cflib calls as text -----------------------------------------------------------

_TEXT_NAMES = [
    (re.compile(r"^SyncCrazyflie\(\)\.cf(?=\.|$)"), "Crazyflie()"),
    (re.compile(r"^SyncCrazyflie\(\)\.(?=log_block_)"), ""),
]
"""How the text names the fake's mocks. cflib's SyncCrazyflie keeps the Crazyflie it's given as `.cf`, so
`Crazyflie()` and `SyncCrazyflie().cf` are two names of one object; the fake keeps its log blocks on the
SyncCrazyflie, and the text names them on their own."""


class _Packet(Protocol):
    port: int
    channel: int
    data: bytes


def describe_call(name: str, args: tuple[object, ...], kwargs: dict[str, object]) -> str:
    """One cflib call as text, with nothing in it that changes from run to run."""
    arguments = [_describe(value) for value in args] + [f"{key}={_describe(value)}" for key, value in kwargs.items()]
    return f"{_replace_names(name)}({', '.join(arguments)})"


def _replace_names(name: str) -> str:
    for pattern, replacement in _TEXT_NAMES:
        name = pattern.sub(replacement, name)
    return name


def _get_mock_name(mock: NonCallableMock) -> str:
    """Its name, never its id. str() on a mock would itself be recorded as a call, but repr() isn't."""
    named = re.search(r"name='(.*?)' id=", repr(mock))
    if named is None:
        raise TypeError("No stable text for a mock with no name")
    return named[1]


def _describe(value: object) -> str:
    if isinstance(value, NonCallableMock):
        return _replace_names(_get_mock_name(value).removeprefix("cflib."))
    if inspect.ismethod(value):
        return value.__name__  # a callback the adapter hands cflib
    if type(value).__name__ == "CRTPPacket":
        packet = cast(_Packet, value)
        return f"CRTPPacket(port={packet.port}, channel={packet.channel}, data={bytes(packet.data).hex()})"
    if value is None or isinstance(value, bool | int | float | str):
        return repr(value)  # floats in full, so an arithmetic change shows
    raise TypeError(f"No stable text for a {type(value).__name__}")


# --- Packets from the drone ----------------------------------------------------------


def status_flags(status: DroneStatus) -> float:
    """The supervisor's state bitfield for `status`, as the state block delivers it."""
    flags = 0
    for is_set, position in [
        (status.is_armed, BIT_IS_ARMED),
        (status.is_flying, BIT_IS_FLYING),
        (status.is_crashed, BIT_IS_CRASHED),
        (status.is_tumbled, BIT_IS_TUMBLED),
        (status.can_arm, BIT_CAN_BE_ARMED),
        (status.is_locked, BIT_IS_LOCKED),
    ]:
        if is_set:
            flags |= 1 << position
    return float(flags)


def send_state(
    fake_cflib: FakeCflib,
    *,
    status: DroneStatus | None = None,
    position: Vector3 | None = None,
    velocity: Vector3 | None = None,
) -> None:
    """One packet of the state block: the position, velocity and status arrive together. Each one not given repeats
    the latest."""
    sample = dict(fake_cflib.samples["state"])
    if status is not None:
        sample["supervisor.info"] = status_flags(status)
    if position is not None:
        sample |= {"stateEstimate.x": position.x, "stateEstimate.y": position.y, "stateEstimate.z": position.z}
    if velocity is not None:
        sample |= {"stateEstimate.vx": velocity.x, "stateEstimate.vy": velocity.y, "stateEstimate.vz": velocity.z}
    fake_cflib.send("state", sample)


def send_down_range(fake_cflib: FakeCflib, distance: float, *, velocity_uncertainty: float | None = None) -> None:
    """One down-range packet: `distance` in meters, and `velocity_uncertainty` in m/s, the latest when not given."""
    sample = {**fake_cflib.samples["down"], "range.zrange": distance * 1000.0}
    if velocity_uncertainty is not None:
        variance = velocity_uncertainty**2  # NaN stays NaN
        sample |= {"kalman.varPX": variance, "kalman.varPY": variance}
    fake_cflib.send("down", sample)
