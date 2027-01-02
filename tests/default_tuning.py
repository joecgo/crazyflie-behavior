"""The default tuning groups, and the decision tuning and Crazyflie adapter built with them, for tests.

A test that needs another value builds a variant with `dataclasses.replace` and passes it in.
"""

from crazyflie_behavior.behaviors.failsafe_test import FailsafeTestTuning
from crazyflie_behavior.behaviors.hover_test import HoverTestTuning
from crazyflie_behavior.behaviors.rescue_landing import RescueLandingTuning
from crazyflie_behavior.drone.crazyflie.adapter import DEFAULT_URI, CrazyflieAdapter, CrazyflieSettings
from crazyflie_behavior.drone.crazyflie.adapter_tuning import (
    DroneProfile,
    LinkTuning,
    LogPeriods,
)
from crazyflie_behavior.drone.interface import DroneInterface
from crazyflie_behavior.loop.tick_plan import TickTuning
from crazyflie_behavior.programs.faults.forged_low_battery import ForgedLowBatteryTuning
from crazyflie_behavior.reading_limits import ReadingLimits
from crazyflie_behavior.safety.limits import DecisionTuning, SafetyTuning
from crazyflie_behavior.take_off_and_landing_tuning import TakeOffAndLandingTuning
from crazyflie_behavior.timing.clock import Clock

READING_LIMITS = ReadingLimits()
SAFETY_TUNING = SafetyTuning()
TAKE_OFF_AND_LANDING_TUNING = TakeOffAndLandingTuning()
DECISION_TUNING = DecisionTuning(
    safety=SAFETY_TUNING, reading_limits=READING_LIMITS, take_off_and_landing=TAKE_OFF_AND_LANDING_TUNING
)
LINK_TUNING = LinkTuning()
LOG_PERIODS = LogPeriods()
DRONE_PROFILE = DroneProfile()
TICK_TUNING = TickTuning()
HOVER_TEST_TUNING = HoverTestTuning()
FAILSAFE_TEST_TUNING = FailsafeTestTuning()
FORGED_LOW_BATTERY_TUNING = ForgedLowBatteryTuning()
RESCUE_LANDING_TUNING = RescueLandingTuning()


def crazyflie_adapter_with_defaults(
    clock: Clock,
    uri: str = DEFAULT_URI,
    cache_directory: str = "./cache",
    *,
    reading_limits: ReadingLimits = READING_LIMITS,
    take_off_and_landing_tuning: TakeOffAndLandingTuning = TAKE_OFF_AND_LANDING_TUNING,
    link_tuning: LinkTuning = LINK_TUNING,
    log_periods: LogPeriods = LOG_PERIODS,
    drone_profile: DroneProfile = DRONE_PROFILE,
    take_over_flight: bool = False,
    is_take_off_log_enabled: bool = False,
) -> DroneInterface:
    """A Crazyflie adapter as a program gets it: as the drone interface, with the run's settings."""
    settings = CrazyflieSettings(
        reading_limits=reading_limits,
        take_off_and_landing_tuning=take_off_and_landing_tuning,
        link_tuning=link_tuning,
        log_periods=log_periods,
        drone_profile=drone_profile,
        uri=uri,
        cache_directory=cache_directory,
        take_over_flight=take_over_flight,
        is_take_off_log_enabled=is_take_off_log_enabled,
    )
    return CrazyflieAdapter(clock).make_interface(settings)


ALL_DIFFERENT_TAKE_OFF_AND_LANDING_TUNING = TakeOffAndLandingTuning(
    initial_climb_speed=0.5,
    final_descent_speed=0.25,
    final_descent_height=0.25,
    initial_climb_time_limit=1.25,
    steady_climb_speed=2.0,
    climb_braking_distance=0.125,
    steady_climb_backup_time=2.5,
    landing_approach_speed=0.0625,
    landing_approach_backup_time=3.0,
    landing_brake_time=0.75,
    hover_settle_duration=1.5,
    min_move_duration=0.125,
    take_off_status_grace=0.875,
    touchdown_hold=0.375,
    recent_down_range_window=1.75,
    final_descent_time_margin=2.0,
    height_if_unknown=4.0,
    last_resort_landing_speed=0.125,
)
"""No two speeds or times alike, so reading the wrong one fails. Every value is exact in binary, and so is every number
computed from them."""
