"""The Crazyflie adapter's tuning groups (ADR-0115): take-off and landing, the link, the log periods and the drone
profile.

This module doesn't import cflib, so the mock adapter takes the take-off and landing group from here for the
numbers it mimics.
"""

from dataclasses import dataclass
from typing import ClassVar

from crazyflie_behavior.tuning import TuningGroup


@dataclass(frozen=True, slots=True)
class TakeOffAndLandingTuning(TuningGroup):
    """Take-off and landing: crossing the bad-flow zone level, the high-level moves and touchdown."""

    NAME: ClassVar[str] = "take_off_and_landing"

    # Crossing the bad-flow zone level (ADR-0048, ADR-0056, ADR-0077).
    initial_climb_speed: float = 0.4
    """Meters per second: up in the level initial climb (ADR-0070, ADR-0077)."""
    final_descent_speed: float = 0.3
    """Meters per second: down in the final descent, level or by one high-level move; it also sets the final
    descent's time limit (ADR-0072, ADR-0099)."""
    final_descent_height: float = 0.15
    """Meters, by the down range: the initial climb ends here and the final descent starts here. Take-off
    targets must be above it."""
    initial_climb_time_limit: float = 1.5
    """Seconds from the take-off to the end of the initial climb, or the drone lands."""

    landing_approach_aim_below: float = 0.05
    """How far below the final descent height the landing approach aims, in meters (ADR-0068)."""
    landing_approach_backup_time: float = 1.0
    """Seconds after the landing approach's `go_to` ends before the final descent starts anyway, if
    the down range hasn't started it (ADR-0068)."""
    landing_approach_speed: float = 0.3
    """Meters per second: down in the landing approach's high-level move (ADR-0099)."""
    take_off_height_speed: float = 0.3
    """Meters per second: the high-level move to a take-off height, up or down (ADR-0099)."""
    hover_settle_duration: float = 1.0
    """Seconds to settle into a hover."""
    min_move_duration: float = 0.5
    """Seconds. The shortest move ever requested from the high-level commander."""
    take_off_status_grace: float = 1.0
    """Seconds after a take-off is sent during which the drone may be flying before its
    status shows it (ADR-0032). VERIFY at the bench."""

    # Touchdown (ADR-0012, ADR-0019).
    touchdown_hold: float = 0.3
    """Seconds the down range must stay at or below the reading limits' `touchdown_down_range` to confirm
    touchdown, so one noisy reading can't."""
    recent_down_range_window: float = 1.0
    """Seconds of down range history used to set the final descent's time limit."""
    final_descent_time_margin: float = 2.0
    """Seconds added to the final descent's time limit."""
    height_if_unknown: float = 2.0
    """Meters. The most the drone could be above the floor (about the ceiling),
    assumed when its height is unknown."""

    last_resort_landing_speed: float = 0.3
    """Meters per second: sets the last-resort landing's fixed time, the time to come down from the highest
    height assumed (ADR-0084, ADR-0099)."""
    low_light_image_quality: int = 60
    """The Flow deck's image quality (`motion.squal`) under which a take-off logs a low-light warning
    (ADR-0054)."""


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
