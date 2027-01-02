# pyright: basic
# Basic mode because cflib has no type hints (ADR-0004). Everything this module
# exposes is fully typed; the looseness stays inside this file.
"""The Crazyflie adapter's log blocks (ADR-0093): starting them, receiving their packets, the take-off block's runs."""

import logging
from collections.abc import Callable
from dataclasses import dataclass

from cflib.crazyflie import Crazyflie
from cflib.crazyflie.log import LogConfig
from cflib.crazyflie.supervisor import (
    BIT_CAN_BE_ARMED,
    BIT_IS_ARMED,
    BIT_IS_CRASHED,
    BIT_IS_FLYING,
    BIT_IS_LOCKED,
    BIT_IS_TUMBLED,
)

from crazyflie_behavior.drone.crazyflie.adapter_tuning import LogPeriods
from crazyflie_behavior.drone.crazyflie.conversions import (
    compute_battery_voltage_from_mv,
    compute_drone_time_from_timestamp,
    compute_velocity_uncertainty_from_variances,
    make_range_reading_from_mm,
)
from crazyflie_behavior.drone.telemetry_buffer import TelemetryBuffer
from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.snapshot import DroneStatus, RangeDirection, RangeReading, Stamped
from crazyflie_behavior.timing.clock import Clock

logger = logging.getLogger(__name__)

_BATTERY_VARIABLE = "pm.vbat"
"""The battery voltage, which streams in a log block of its own."""
_MULTIRANGER_VARIABLES = {
    RangeDirection.FRONT: "range.front",
    RangeDirection.BACK: "range.back",
    RangeDirection.LEFT: "range.left",
    RangeDirection.RIGHT: "range.right",
    RangeDirection.UP: "range.up",
}
_DOWN_RANGE_VARIABLE = "range.zrange"  # on the Flow deck
_VELOCITY_VARIANCE_VARIABLES = ("kalman.varPX", "kalman.varPY")
"""m²/s²: the velocity variances in the drone's forward and sideways directions (ADR-0054)."""
_DOWN_VARIABLES = (_DOWN_RANGE_VARIABLE, *_VELOCITY_VARIANCE_VARIABLES)
"""A uint16 and 2 floats: 10 bytes of a log block's 26 (ADR-0054)."""
_IMAGE_QUALITY_VARIABLE = "motion.squal"
# The diagnostic block (ADR-0050, ADR-0053): 3 floats, 4 uint16, a uint8 and two uint16, 25 bytes.
_ATTITUDE_VARIABLES = ("stateEstimate.roll", "stateEstimate.pitch", "stateEstimate.yaw")
"""Degrees. The firmware is said to log pitch with its sign inverted, a legacy choice; neither that nor which way
is positive is in the facts register."""
_MOTOR_VARIABLES = ("motor.m1", "motor.m2", "motor.m3", "motor.m4")
"""Motor power, 0-65535."""
_FLOW_QUALITY_VARIABLES = (_IMAGE_QUALITY_VARIABLE, "motion.shutter")
"""Surface features seen, and shutter time (longer in low light)."""
_DIAGNOSTIC_BATTERY_VARIABLE = "pm.vbatMV"
"""Millivolts: the battery voltage, faster than the battery block's once a second."""
_DIAGNOSTIC_VARIABLES = (
    *_ATTITUDE_VARIABLES,
    *_MOTOR_VARIABLES,
    *_FLOW_QUALITY_VARIABLES,
    _DIAGNOSTIC_BATTERY_VARIABLE,
)
# The controller block (ADR-0063): 10 floats fetched as FP16, 20 bytes. Each pair is roll, then pitch,
# with the signs the firmware logs.
_CONTROLLER_VARIABLES = (
    "pid_attitude.roll_outI",  # the attitude controllers' integrals: degrees per second of rate setpoint
    "pid_attitude.pitch_outI",
    "pid_rate.roll_outI",  # the rate controllers' integrals, in the same units as the commands below (unchecked)
    "pid_rate.pitch_outI",
    "controller.cmd_roll",  # the controller's commands, stored as 16-bit signed integers; their unit isn't checked
    "controller.cmd_pitch",
    "controller.roll",  # the attitude setpoint: degrees
    "controller.pitch",
    "gyro.x",  # degrees per second
    "gyro.y",
)
_CONTROLLER_FETCH_AS = "FP16"
"""2 bytes a variable, about 3 significant digits (ADR-0063)."""
# The take-off block (ADR-0063): 3 floats and 4 uint16, 20 bytes.
_TAKE_OFF_VARIABLES = (*_ATTITUDE_VARIABLES, *_MOTOR_VARIABLES)
_STATUS_VARIABLE = "supervisor.info"  # the supervisor's state bitfield
_POSITION_VARIABLES = ("stateEstimate.x", "stateEstimate.y", "stateEstimate.z")
_VELOCITY_VARIABLES = ("stateEstimate.vx", "stateEstimate.vy", "stateEstimate.vz")
_STATE_VARIABLES = (*_POSITION_VARIABLES, *_VELOCITY_VARIABLES, _STATUS_VARIABLE)
"""6 floats and a 2-byte bitfield: exactly a log block's 26-byte limit (ADR-0021)."""

type _LogData = dict[str, float]
"""One log sample: variable name to value, as cflib delivers it."""
type _LogCallback = Callable[[int, _LogData, LogConfig], None]
"""cflib's log callback signature: (timestamp in ms, data, the log block)."""


def make_drone_status_from_flags(drone_status_flags: int) -> DroneStatus:
    """Decode the drone status from its flags, the supervisor's state bitfield (bit positions from cflib)."""

    def bit(position: int) -> bool:
        return bool((drone_status_flags >> position) & 1)

    return DroneStatus(
        is_armed=bit(BIT_IS_ARMED),
        is_flying=bit(BIT_IS_FLYING),
        is_crashed=bit(BIT_IS_CRASHED),
        is_tumbled=bit(BIT_IS_TUMBLED),
        can_arm=bit(BIT_CAN_BE_ARMED),
        is_locked=bit(BIT_IS_LOCKED),
    )


def _read_vector(data: _LogData, variables: tuple[str, str, str]) -> Vector3:
    x, y, z = (data[variable] for variable in variables)
    return Vector3(x, y, z)


class PacketReceiver:
    """Receives the log blocks' packets, on cflib's background thread (ADR-0093). Telemetry goes into the telemetry
    buffer, and the blocks that are only for debugging go into the log. It keeps two latest values itself, since no
    snapshot has them: the drone status's flags and the image quality.

    New for each link, so an old value never counts as the first telemetry (ADR-0031). It keeps no old drone timestamp
    either: the drone may have rebooted and restarted its clock.
    """

    def __init__(self, clock: Clock) -> None:
        self._clock = clock
        self.telemetry_buffer = TelemetryBuffer(clock)
        self._last_drone_time: float | None = None
        self._non_finite_estimate_count = 0
        """Packets of the state block in a row with an estimate that isn't finite."""
        self._latest_drone_status_flags: int | None = None
        """Written on cflib's background thread."""
        self._latest_image_quality: Stamped[int] | None = None
        """Written on cflib's background thread."""

    @property
    def latest_drone_status_flags(self) -> int | None:
        """The drone status's flags from the latest packet of the state block: `connect()` decodes the first drone
        status from them, and they hold bits `DroneStatus` doesn't carry (auto-arming, ADR-0037)."""
        return self._latest_drone_status_flags

    def get_fresh_image_quality(self, time: float, stale_after: float) -> int | None:
        """The latest image quality (`motion.squal`), for the low-light warning (ADR-0054), or None if it's missing or
        over `stale_after` seconds old at `time`."""
        quality = self._latest_image_quality
        return None if quality is None or quality.is_stale(time, stale_after) else quality.value

    # Log callbacks run on cflib's background thread. Keep them tiny: convert, write
    # to the telemetry buffer or a field read on the tick's thread, and log.

    def _update_drone_time(self, timestamp: int) -> float:
        # Every log callback runs on cflib's one background thread, so this
        # state needs no lock.
        self._last_drone_time = compute_drone_time_from_timestamp(timestamp, self._last_drone_time)
        return self._last_drone_time

    def on_state(self, timestamp: int, data: _LogData, log_config: LogConfig) -> None:
        drone_time = self._update_drone_time(timestamp)
        position = _read_vector(data, _POSITION_VARIABLES)
        velocity = _read_vector(data, _VELOCITY_VARIABLES)
        drone_status_flags = int(data[_STATUS_VARIABLE])
        self._latest_drone_status_flags = drone_status_flags
        status = make_drone_status_from_flags(drone_status_flags)
        if position.is_finite() and velocity.is_finite():
            self.telemetry_buffer.write_estimates_and_status(position, velocity, status, drone_time)
            if self._non_finite_estimate_count > 0:
                logger.info(
                    "Finite estimates are back after %d packets of the state block with an estimate that wasn't finite",
                    self._non_finite_estimate_count,
                )
                self._non_finite_estimate_count = 0
            return
        # A position or velocity estimate that isn't finite isn't written, so the
        # last finite one stays in the telemetry buffer and goes stale. The safety
        # pre-check fails on a stale position estimate (ADR-0030); a stale velocity
        # estimate only refuses a take-off (ADR-0101). The drone's own controller
        # flies on this estimate too, so the drone can't fly the failsafe's landing
        # without it (ADR-0045, backlog #45).
        if position.is_finite():
            self.telemetry_buffer.write_position_estimate(position, drone_time)
        if velocity.is_finite():
            self.telemetry_buffer.write_velocity_estimate(velocity, drone_time)
        self.telemetry_buffer.write_drone_status(status, drone_time)
        if self._non_finite_estimate_count == 0:
            logger.warning(
                "Dropped an estimate that isn't finite (position %s, velocity %s). Warned once per streak.",
                position,
                velocity,
            )
        self._non_finite_estimate_count += 1

    def on_battery(self, timestamp: int, data: _LogData, log_config: LogConfig) -> None:
        self.telemetry_buffer.write_battery_voltage(data[_BATTERY_VARIABLE], self._update_drone_time(timestamp))

    def on_down_block(self, timestamp: int, data: _LogData, log_config: LogConfig) -> None:
        drone_time = self._update_drone_time(timestamp)
        reading = make_range_reading_from_mm(int(data[_DOWN_RANGE_VARIABLE]))
        self.telemetry_buffer.write_range_readings({RangeDirection.DOWN: reading}, drone_time)
        # NaN when a variance isn't finite: the safety layer counts it as missing (ADR-0054).
        variance_px, variance_py = (data[variable] for variable in _VELOCITY_VARIANCE_VARIABLES)
        self.telemetry_buffer.write_velocity_uncertainty(
            compute_velocity_uncertainty_from_variances(variance_px, variance_py), drone_time
        )

    def on_diagnostic(self, timestamp: int, data: _LogData, log_config: LogConfig) -> None:
        """One debug line, and the latest image quality for the low-light warning; nothing in the telemetry buffer
        (ADR-0050, ADR-0054)."""
        roll_deg, pitch_deg, yaw_deg = (data[variable] for variable in _ATTITUDE_VARIABLES)
        image_quality, shutter = (int(data[variable]) for variable in _FLOW_QUALITY_VARIABLES)
        drone_time = self._update_drone_time(timestamp)
        self._latest_image_quality = Stamped(image_quality, self._clock.now(), drone_time)
        battery_voltage = compute_battery_voltage_from_mv(int(data[_DIAGNOSTIC_BATTERY_VARIABLE]))
        logger.debug(
            "Diagnostic: drone_time=%.3f roll_deg=%.2f pitch_deg=%.2f yaw_deg=%.2f motors=%s squal=%d shutter=%d "
            "battery_voltage=%.3f",
            drone_time,
            roll_deg,
            pitch_deg,
            yaw_deg,
            [int(data[variable]) for variable in _MOTOR_VARIABLES],
            image_quality,
            shutter,
            battery_voltage,
        )

    def on_controller(self, timestamp: int, data: _LogData, log_config: LogConfig) -> None:
        """One debug line, nothing in the telemetry buffer (ADR-0063)."""
        logger.debug(
            "Controller block: drone_time=%.3f attitude_integral_deg_per_s=[%.4g, %.4g] rate_integral=[%.4g, %.4g] "
            "command=[%.4g, %.4g] attitude_setpoint_deg=[%.4g, %.4g] gyro_deg_per_s=[%.4g, %.4g]",
            self._update_drone_time(timestamp),
            *(data[variable] for variable in _CONTROLLER_VARIABLES),
        )

    def on_take_off_block(self, timestamp: int, data: _LogData, log_config: LogConfig) -> None:
        """One debug line, nothing in the telemetry buffer (ADR-0063)."""
        roll_deg, pitch_deg, yaw_deg = (data[variable] for variable in _ATTITUDE_VARIABLES)
        logger.debug(
            "Take-off block: drone_time=%.3f roll_deg=%.2f pitch_deg=%.2f yaw_deg=%.2f motors=%s",
            self._update_drone_time(timestamp),
            roll_deg,
            pitch_deg,
            yaw_deg,
            [int(data[variable]) for variable in _MOTOR_VARIABLES],
        )

    def on_multiranger(self, timestamp: int, data: _LogData, log_config: LogConfig) -> None:
        readings = {
            direction: make_range_reading_from_mm(int(data[variable]))
            for direction, variable in _MULTIRANGER_VARIABLES.items()
        }
        self.telemetry_buffer.write_range_readings(readings, self._update_drone_time(timestamp))


def start_state_block(crazyflie: Crazyflie, receiver: PacketReceiver, log_periods: LogPeriods) -> LogConfig:
    """Create and start the state block, the first one `connect()` needs (ADR-0038)."""
    return _start_log_block(crazyflie, "state", log_periods.state_period_ms, list(_STATE_VARIABLES), receiver.on_state)


def start_remaining_blocks(
    crazyflie: Crazyflie,
    receiver: PacketReceiver,
    log_periods: LogPeriods,
    *,
    has_multiranger: bool,
    take_over_flight: bool,
) -> list[LogConfig]:
    """Create and start the log blocks after the state block: battery, down and, when attached, the multiranger's; the
    diagnostic and controller blocks too, unless the flight is taken over (ADR-0067). The take-off block comes from
    `start_take_off_block()`."""
    log_configs = [
        _start_log_block(crazyflie, "battery", log_periods.battery_period_ms, [_BATTERY_VARIABLE], receiver.on_battery),
        _start_log_block(
            crazyflie, "down", log_periods.down_range_period_ms, list(_DOWN_VARIABLES), receiver.on_down_block
        ),
    ]
    # A take-over connects to a drone that is possibly flying: a missing debug-only variable mustn't fail it
    # (ADR-0067).
    if not take_over_flight:
        log_configs += [
            _start_log_block(
                crazyflie,
                "diagnostic",
                log_periods.diagnostic_period_ms,
                list(_DIAGNOSTIC_VARIABLES),
                receiver.on_diagnostic,
            ),
            _start_log_block(
                crazyflie,
                "controller",
                log_periods.controller_period_ms,
                list(_CONTROLLER_VARIABLES),
                receiver.on_controller,
                fetch_as=_CONTROLLER_FETCH_AS,
            ),
        ]
    if has_multiranger:
        log_configs.append(
            _start_log_block(
                crazyflie,
                "multiranger",
                log_periods.multiranger_period_ms,
                list(_MULTIRANGER_VARIABLES.values()),
                receiver.on_multiranger,
            )
        )
    else:
        # No Multi-ranger: say so explicitly. These directions are unknown,
        # never clear.
        receiver.telemetry_buffer.write_range_readings(
            dict.fromkeys(_MULTIRANGER_VARIABLES, RangeReading.invalid()), drone_time=None
        )
    return log_configs


def start_take_off_block(crazyflie: Crazyflie, receiver: PacketReceiver, log_periods: LogPeriods) -> LogConfig:
    """Create the take-off block, at the end of connect. cflib starts it once the drone confirms the create. A
    `TakeOffBlock` runs it from there."""
    return _start_log_block(
        crazyflie,
        "take_off",
        log_periods.take_off_block_period_ms,
        list(_TAKE_OFF_VARIABLES),
        receiver.on_take_off_block,
    )


def _start_log_block(
    crazyflie: Crazyflie,
    name: str,
    period_ms: int,
    variables: list[str],
    on_data: _LogCallback,
    fetch_as: str | None = None,
) -> LogConfig:
    """Create and start a log block. `fetch_as`: the cflib type to fetch every variable as; by default,
    each comes as the type the drone stores."""
    log_config = LogConfig(name=name, period_in_ms=period_ms)
    for variable in variables:
        log_config.add_variable(variable, fetch_as)
    try:
        crazyflie.log.add_config(log_config)
    except KeyError as error:
        raise RuntimeError(
            f"The drone's firmware doesn't log a variable this adapter needs ({error}). Update the firmware."
        ) from error
    log_config.data_received_cb.add_callback(on_data)
    log_config.start()
    return log_config


@dataclass(frozen=True, slots=True)
class _TakeOffBlockRun:
    """The take-off block is on: a start or create was sent, and no stop since."""

    stops_at: float | None
    """When the run is over. None for the run that starts at connect, until the first tick, which it counts from
    (ADR-0104)."""


class TakeOffBlock:
    """The take-off block, which runs for a while from the first tick and from each take-off (ADR-0063, ADR-0065).

    Nothing waits for it. cflib sends one packet for each start or stop, and sets `started` on its background thread
    once the drone confirms a start.
    """

    def __init__(self, log_config: LogConfig, duration: float) -> None:
        """`log_config`: just created, so cflib starts it once the drone confirms that. `duration`: seconds, of each
        run."""
        self._log_config = log_config
        self._duration = duration
        self._run: _TakeOffBlockRun | None = _TakeOffBlockRun(stops_at=None)
        """None while the block is off."""

    def start(self, time: float) -> None:
        """Start the block if it's off, and set it to stop `duration` after `time`: if it's on, only its stop moves
        later."""
        if self._run is None:
            self._log_config.start()  # the drone kept the block from connect, so no create
        self._run = _TakeOffBlockRun(stops_at=time + self._duration)

    def update(self, time: float) -> None:
        """The block's part of each tick: the run that starts at connect counts from the first tick, and a run that's
        over stops. Only once the drone has confirmed its start, so the stop can't overtake cflib's start."""
        if self._run is None:
            return
        stops_at = self._run.stops_at
        if stops_at is None:
            stops_at = time + self._duration
            self._run = _TakeOffBlockRun(stops_at)
        if time >= stops_at and self._log_config.started:
            self.stop()

    def stop(self) -> None:
        """Stop the block if it's on."""
        if self._run is not None:
            self._log_config.stop()
            self._run = None
