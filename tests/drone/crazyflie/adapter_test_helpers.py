# cflib has no type stubs; its bit positions are plain ints.
# pyright: reportMissingTypeStubs=false

"""Helpers for the Crazyflie adapter's tests on the shared fake cflib (ADR-0106, ADR-0107)."""

from cflib.crazyflie.supervisor import (
    BIT_CAN_BE_ARMED,
    BIT_IS_ARMED,
    BIT_IS_CRASHED,
    BIT_IS_FLYING,
    BIT_IS_LOCKED,
    BIT_IS_TUMBLED,
)
from tests.fake_cflib import FakeCflib

from crazyflie_behavior.drone.crazyflie.adapter import CrazyflieAdapter
from crazyflie_behavior.drone.crazyflie.take_off_and_landing import TakeOffAndLanding
from crazyflie_behavior.flight_state import LandingApproach
from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.snapshot import DroneStatus


def update_from_a_new_snapshot(adapter: CrazyflieAdapter) -> None:
    """A tick's take-off and landing update, from a snapshot taken now: the adapter's commands decide from it, and
    need one after `connect()` (ADR-0104)."""
    adapter.update_take_off_and_landing(adapter.take_snapshot(0.0))


def get_landing_approach_end(take_off_and_landing: TakeOffAndLanding) -> float:
    """When the backup time ends the landing approach under way."""
    phase = take_off_and_landing.flight_state.phase
    assert isinstance(phase, LandingApproach)
    return phase.ends_at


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
