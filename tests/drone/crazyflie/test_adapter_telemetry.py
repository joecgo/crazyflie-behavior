"""The Crazyflie adapter's telemetry (ADR-0021), against the shared fake cflib (`tests/fake_cflib.py`).

Each test connects, sends the fake drone's packets, and reads them back through a snapshot.
"""

# The block variable lists are private to log_blocks.py.
# pyright: reportPrivateUsage=false
# pyright: reportMissingTypeStubs=false

import logging
import math

import pytest
from cflib.crazyflie.supervisor import BIT_IS_ARMED, BIT_IS_FLYING
from tests.default_tuning import crazyflie_adapter_with_defaults
from tests.fake_cflib import FakeCflib, StreamingSimClock

from crazyflie_behavior.drone.crazyflie.adapter import CrazyflieAdapter
from crazyflie_behavior.drone.crazyflie.log_blocks import (
    _CONTROLLER_VARIABLES,
    _DIAGNOSTIC_VARIABLES,
    _DOWN_VARIABLES,
    _STATE_VARIABLES,
    _TAKE_OFF_VARIABLES,
)
from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.snapshot import DroneStatus, RangeReading, Snapshot

ARMED = 1 << BIT_IS_ARMED
FLYING = 1 << BIT_IS_FLYING

LOG_BLOCK_LIMIT_BYTES = 26  # cflib's LogConfig.MAX_LEN
FP16_SIZE_BYTES = 2  # cflib's size for a variable fetched as FP16

VARIABLE_SIZES_BYTES = {
    "stateEstimate.x": 4,
    "stateEstimate.y": 4,
    "stateEstimate.z": 4,
    "stateEstimate.vx": 4,
    "stateEstimate.vy": 4,
    "stateEstimate.vz": 4,
    "supervisor.info": 2,
    "stateEstimate.roll": 4,
    "stateEstimate.pitch": 4,
    "stateEstimate.yaw": 4,
    "motor.m1": 2,
    "motor.m2": 2,
    "motor.m3": 2,
    "motor.m4": 2,
    "motion.squal": 1,
    "motion.shutter": 2,
    "pm.vbatMV": 2,
    "range.zrange": 2,
    "kalman.varPX": 4,
    "kalman.varPY": 4,
}
"""Sizes as the firmware 2026.08 stores them (ADR-0047)."""

STATE_SAMPLE = {
    "stateEstimate.x": 1.0,
    "stateEstimate.y": 2.0,
    "stateEstimate.z": 0.5,
    "stateEstimate.vx": 0.1,
    "stateEstimate.vy": -0.2,
    "stateEstimate.vz": 0.0,
    "supervisor.info": float(ARMED | FLYING),
}


ADAPTER_LOGGER = "crazyflie_behavior.drone.crazyflie"


@pytest.fixture
def clock(fake_cflib: FakeCflib) -> StreamingSimClock:
    return StreamingSimClock(fake_cflib, start=10.0)


@pytest.fixture
def adapter(clock: StreamingSimClock) -> CrazyflieAdapter:
    adapter = crazyflie_adapter_with_defaults(clock)
    adapter.connect()
    return adapter


def snapshot_of(adapter: CrazyflieAdapter) -> Snapshot:
    return adapter.take_snapshot(0.05)


def test_the_state_block_writes_position_velocity_and_status(adapter: CrazyflieAdapter, fake_cflib: FakeCflib) -> None:
    fake_cflib.send("state", STATE_SAMPLE, timestamp_ms=1500)

    snapshot = snapshot_of(adapter)

    assert snapshot.position_estimate is not None
    assert snapshot.position_estimate.value == Vector3(1.0, 2.0, 0.5)
    assert snapshot.velocity_estimate is not None
    assert snapshot.velocity_estimate.value == Vector3(0.1, -0.2, 0.0)
    assert snapshot.drone_status is not None
    assert snapshot.drone_status.value == DroneStatus(
        is_armed=True, is_flying=True, is_crashed=False, is_tumbled=False, can_arm=False, is_locked=False
    )


def test_position_velocity_and_status_share_one_drone_time(adapter: CrazyflieAdapter, fake_cflib: FakeCflib) -> None:
    fake_cflib.send("state", STATE_SAMPLE, timestamp_ms=1500)

    snapshot = snapshot_of(adapter)

    assert snapshot.position_estimate is not None
    assert snapshot.velocity_estimate is not None
    assert snapshot.drone_status is not None
    assert snapshot.position_estimate.drone_time == 1.5
    assert snapshot.velocity_estimate.drone_time == 1.5
    assert snapshot.drone_status.drone_time == 1.5


@pytest.mark.parametrize(
    ("variable", "value"),
    [("stateEstimate.z", math.nan), ("stateEstimate.x", math.inf), ("stateEstimate.vy", -math.inf)],
)
def test_an_estimate_that_isnt_finite_is_dropped_and_the_last_finite_one_goes_stale(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib, clock: StreamingSimClock, variable: str, value: float
) -> None:
    fake_cflib.send("state", STATE_SAMPLE, timestamp_ms=1500)
    clock.advance(1.0)

    fake_cflib.send("state", {**STATE_SAMPLE, variable: value, "supervisor.info": float(ARMED)}, timestamp_ms=2500)

    snapshot = snapshot_of(adapter)
    assert snapshot.position_estimate is not None
    assert snapshot.velocity_estimate is not None
    assert snapshot.drone_status is not None
    is_velocity = variable.startswith("stateEstimate.v")
    estimate = snapshot.velocity_estimate if is_velocity else snapshot.position_estimate
    assert estimate.value.is_finite()
    assert estimate.compute_age(clock.now()) == 1.0  # still the earlier one
    assert not snapshot.drone_status.value.is_flying  # the status in the same packet still arrives


def test_dropped_estimates_are_warned_once_per_streak(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger=ADAPTER_LOGGER)
    nan_sample = {**STATE_SAMPLE, "stateEstimate.z": math.nan}

    for timestamp in (1500, 1520, 1540):
        fake_cflib.send("state", nan_sample, timestamp_ms=timestamp)
    fake_cflib.send("state", STATE_SAMPLE, timestamp_ms=1560)
    fake_cflib.send("state", nan_sample, timestamp_ms=1580)  # a new streak

    assert [record.levelno for record in caplog.records] == [logging.WARNING, logging.INFO, logging.WARNING]
    assert "isn't finite" in caplog.messages[0]
    assert (
        caplog.messages[1]
        == "Finite estimates are back after 3 packets of the state block with an estimate that wasn't finite"
    )


def test_drone_status_is_unknown_until_the_first_state_arrives(clock: StreamingSimClock) -> None:
    # Unknown is None, never a made-up "all flags false". Only before connecting: connect() waits for the status.
    assert snapshot_of(crazyflie_adapter_with_defaults(clock)).drone_status is None


def test_the_state_block_fits_in_one_log_block() -> None:
    # A new variable without a size here fails this test, so the budget is
    # checked in continuous integration, not first at the bench.
    size = sum(VARIABLE_SIZES_BYTES[variable] for variable in _STATE_VARIABLES)

    assert size <= LOG_BLOCK_LIMIT_BYTES


def test_the_diagnostic_block_fits_in_one_log_block() -> None:
    size = sum(VARIABLE_SIZES_BYTES[variable] for variable in _DIAGNOSTIC_VARIABLES)

    assert size <= LOG_BLOCK_LIMIT_BYTES


def test_the_controller_block_fits_in_one_log_block() -> None:
    """Every variable fetched as FP16 (ADR-0063)."""
    assert len(_CONTROLLER_VARIABLES) * FP16_SIZE_BYTES <= LOG_BLOCK_LIMIT_BYTES


def test_the_take_off_block_fits_in_one_log_block() -> None:
    assert sum(VARIABLE_SIZES_BYTES[variable] for variable in _TAKE_OFF_VARIABLES) <= LOG_BLOCK_LIMIT_BYTES


def test_a_controller_sample_is_one_debug_line_and_never_telemetry(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture
) -> None:
    sample = {  # a value with 4 significant digits in each pair: FP16 keeps about 3.3
        "pid_attitude.roll_outI": 1.234,
        "pid_attitude.pitch_outI": -0.25,
        "pid_rate.roll_outI": 1234.0,
        "pid_rate.pitch_outI": -56.0,
        "controller.cmd_roll": 2048.0,
        "controller.cmd_pitch": -1024.0,
        "controller.roll": 0.5625,
        "controller.pitch": -0.75,
        "gyro.x": 12.34,
        "gyro.y": -3.0,
    }
    before = snapshot_of(adapter)

    with caplog.at_level(logging.DEBUG, logger=ADAPTER_LOGGER):
        fake_cflib.send("controller", sample, timestamp_ms=3000)

    assert [r.getMessage() for r in caplog.records] == [
        "Controller block: drone_time=3.000 attitude_integral_deg_per_s=[1.234, -0.25] rate_integral=[1234, -56] "
        "command=[2048, -1024] attitude_setpoint_deg=[0.5625, -0.75] gyro_deg_per_s=[12.34, -3]"
    ]
    assert caplog.records[0].levelno == logging.DEBUG
    assert snapshot_of(adapter) == before


def test_a_take_off_block_sample_is_one_debug_line_and_never_telemetry(
    fake_cflib: FakeCflib, clock: StreamingSimClock, caplog: pytest.LogCaptureFixture
) -> None:
    adapter = crazyflie_adapter_with_defaults(clock, is_take_off_log_enabled=True)
    adapter.connect()
    sample = {
        "stateEstimate.roll": 0.42,
        "stateEstimate.pitch": -0.9,
        "stateEstimate.yaw": 1.0,
        "motor.m1": 40000.0,
        "motor.m2": 41000.0,
        "motor.m3": 42000.0,
        "motor.m4": 43000.0,
    }
    before = snapshot_of(adapter)

    with caplog.at_level(logging.DEBUG, logger=ADAPTER_LOGGER):
        fake_cflib.send("take_off", sample, timestamp_ms=3010)

    assert [r.getMessage() for r in caplog.records] == [
        "Take-off block: drone_time=3.010 roll_deg=0.42 pitch_deg=-0.90 yaw_deg=1.00 "
        "motors=[40000, 41000, 42000, 43000]"
    ]
    assert caplog.records[0].levelno == logging.DEBUG
    assert snapshot_of(adapter) == before


def test_a_diagnostic_sample_is_one_debug_line_and_never_telemetry(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture
) -> None:
    sample = {
        "stateEstimate.roll": 1.5,
        "stateEstimate.pitch": -2.25,
        "stateEstimate.yaw": 10.0,
        "motor.m1": 40000.0,
        "motor.m2": 41000.0,
        "motor.m3": 42000.0,
        "motor.m4": 43000.0,
        "motion.squal": 90.0,
        "motion.shutter": 2500.0,
        "pm.vbatMV": 3871.0,
    }
    before = snapshot_of(adapter)

    with caplog.at_level(logging.DEBUG, logger=ADAPTER_LOGGER):
        fake_cflib.send("diagnostic", sample, timestamp_ms=3000)

    assert [r.getMessage() for r in caplog.records] == [
        "Diagnostic: drone_time=3.000 roll_deg=1.50 pitch_deg=-2.25 yaw_deg=10.00 "
        "motors=[40000, 41000, 42000, 43000] squal=90 shutter=2500 battery_voltage=3.871"
    ]
    assert caplog.records[0].levelno == logging.DEBUG
    assert snapshot_of(adapter) == before


def test_the_down_range_arrives_in_meters(adapter: CrazyflieAdapter, fake_cflib: FakeCflib) -> None:
    fake_cflib.send("down", {"range.zrange": 250.0, "kalman.varPX": 1e-4, "kalman.varPY": 1e-4}, timestamp_ms=2000)

    down = snapshot_of(adapter).range_readings.down

    assert down is not None
    assert down.value == RangeReading.at_distance(0.25)
    assert down.drone_time == 2.0


def test_each_multi_ranger_direction_reads_its_own_variable(fake_cflib: FakeCflib, clock: StreamingSimClock) -> None:
    fake_cflib.parameters["deck.bcMultiranger"] = "1"
    adapter = crazyflie_adapter_with_defaults(clock)
    adapter.connect()
    sample = {
        "range.front": 100.0,
        "range.back": 200.0,
        "range.left": 300.0,
        "range.right": 400.0,
        "range.up": 8000.0,
    }

    fake_cflib.send("multiranger", sample, timestamp_ms=2000)
    readings = snapshot_of(adapter).range_readings

    distances = {
        "front": readings.front,
        "back": readings.back,
        "left": readings.left,
        "right": readings.right,
        "up": readings.up,
    }
    assert {name: r.value if r else None for name, r in distances.items()} == {
        "front": RangeReading.at_distance(0.1),
        "back": RangeReading.at_distance(0.2),
        "left": RangeReading.at_distance(0.3),
        "right": RangeReading.at_distance(0.4),
        "up": RangeReading.out_of_range(),
    }


def test_the_down_range_block_fits_one_log_block() -> None:
    assert sum(VARIABLE_SIZES_BYTES[variable] for variable in _DOWN_VARIABLES) <= LOG_BLOCK_LIMIT_BYTES


def test_the_down_range_block_writes_the_velocity_uncertainty_from_the_larger_variance(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib
) -> None:
    fake_cflib.send("down", {"range.zrange": 250.0, "kalman.varPX": 1e-4, "kalman.varPY": 4e-4}, timestamp_ms=2000)

    uncertainty = adapter.take_snapshot(0.05).velocity_uncertainty
    assert uncertainty is not None
    assert uncertainty.value == pytest.approx(0.02)
    assert uncertainty.drone_time == 2.0
