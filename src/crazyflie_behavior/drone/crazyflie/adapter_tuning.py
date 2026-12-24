"""The Crazyflie adapter's tuning groups (ADR-0115): the link, the log periods and the drone profile."""

from dataclasses import dataclass
from typing import ClassVar

from crazyflie_behavior.tuning import TuningGroup


@dataclass(frozen=True, slots=True)
class LinkTuning(TuningGroup):
    """The time limits for connecting (ADR-0029, ADR-0031, ADR-0038) and closing (ADR-0058, ADR-0085, ADR-0114).

    VERIFY: chosen, not measured on the drone.
    """

    NAME: ClassVar[str] = "link"

    open_link_time_limit: float = 15.0
    """Seconds to open the link and get the drone's variable lists. A first connect,
    with nothing cached, downloads more."""
    parameters_time_limit: float = 10.0
    """Seconds to read the parameter values."""
    close_link_time_limit: float = 5.0
    """Seconds for cflib's `close_link()`, whose wait a link lost during the close can leave with no end; ADR-0114
    says how it adds up. Closing only the radio link has no time limit (ADR-0119)."""
    telemetry_wait_time_limit: float = 3.0
    """Seconds for telemetry to arrive for the first time, in each of connect's two waits: for the drone status
    (ADR-0038), then for every value (ADR-0031). The battery voltage comes last: it streams least often
    (`battery_period_ms`)."""
    not_flying_time_limit: float = 3.0
    """Seconds that closing the link waits, after a motor stop, for the drone to report not flying
    (ADR-0058). Its status keeps saying flying for 2 s after the motors stop."""
    wait_after_silence: float = 1.0
    """Seconds the link stays open after the silence at disconnect: closing it throws away writes not yet sent
    (ADR-0085)."""


@dataclass(frozen=True, slots=True)
class LogPeriods(TuningGroup):
    """Telemetry periods (ADR-0023). The state block and the down range stream faster than the 20 Hz tick, so
    a snapshot's latest value from either is at most about 20 ms old."""

    NAME: ClassVar[str] = "log_periods"

    state_period_ms: int = 20
    """Position, velocity and drone status. The estimate itself updates at 100 Hz (ADR-0023)."""
    down_range_period_ms: int = 20
    """The Flow deck reads the down range every 25 ms (ADR-0023)."""
    multiranger_period_ms: int = 100
    """The firmware reads the Multi-ranger every 100 ms (ADR-0022); faster only repeats."""
    battery_period_ms: int = 1000
    diagnostic_period_ms: int = 100
    """Attitude, motor power and flow quality, for the debug log (ADR-0050). The low-light warning reads the image
    quality from it too (ADR-0054)."""
    controller_period_ms: int = 100
    """The controller block, for the debug log only (ADR-0063)."""
    take_off_block_period_ms: int = 10
    """The take-off block, for the debug log only (ADR-0063)."""
    take_off_block_duration: float = 2.0
    """Seconds the take-off block runs from the first tick and from each take-off (ADR-0065, ADR-0104)."""


@dataclass(frozen=True, slots=True)
class DroneProfile(TuningGroup):
    """Values set for this one drone."""

    NAME: ClassVar[str] = "drone_profile"

    thrust_base: int = 43_000
    """Written to the drone at connect, near this drone's hover thrust (ADR-0061). VERIFY from each hover's
    motor outputs."""
    velocity_cap: float = 0.5
    """Meters per second, written to the drone at connect. In a high-level move, the firmware asks for at most this
    plus 10% on each axis, so a diagonal move can go faster (ADR-0126). Under 0.5, the vertical axis still gets 0.5.
    VERIFY in flight."""
    low_light_image_quality: int = 60
    """The Flow deck's image quality (`motion.squal`) under which a take-off logs a low-light warning
    (ADR-0054)."""
