"""The default tuning groups, and the decision tuning, tick contexts and adapters built with them, for tests.

A test that needs another value builds a variant with `dataclasses.replace` and passes it in.
"""

from crazyflie_behavior.behaviors.failsafe_test import FailsafeTestTuning
from crazyflie_behavior.behaviors.hover_test import HoverTestTuning
from crazyflie_behavior.behaviors.rescue_landing import RescueLandingTuning
from crazyflie_behavior.drone.crazyflie.adapter import DEFAULT_URI, CrazyflieAdapter
from crazyflie_behavior.drone.crazyflie.adapter_tuning import (
    DroneProfile,
    LinkTuning,
    LogPeriods,
)
from crazyflie_behavior.drone.interface import DroneInterface
from crazyflie_behavior.drone.mock_adapter import MockAdapter
from crazyflie_behavior.loop.tick_step import TickTuning
from crazyflie_behavior.programs.faults.forged_low_battery import ForgedLowBatteryTuning
from crazyflie_behavior.reading_limits import ReadingLimits
from crazyflie_behavior.safety.limits import DecisionTuning, SafetyTuning
from crazyflie_behavior.safety.tick_context import TickContext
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


def tick_context_with_defaults(drone: DroneInterface, dt: float = 0.0) -> TickContext:
    """The tick context a tick step would build from `drone` now, with the default decision tuning."""
    return TickContext(drone.take_snapshot(dt), drone.get_flight_state(), DECISION_TUNING)


class MockAdapterWithDefaults(MockAdapter):
    """The mock adapter with the default take-off and landing group, for tests to build and to subclass."""

    def __init__(self, clock: Clock, *, take_over_flight: bool = False) -> None:
        super().__init__(
            clock,
            reading_limits=READING_LIMITS,
            take_off_and_landing_tuning=TAKE_OFF_AND_LANDING_TUNING,
            take_over_flight=take_over_flight,
        )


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
) -> CrazyflieAdapter:
    return CrazyflieAdapter(
        clock,
        uri,
        cache_directory,
        reading_limits=reading_limits,
        take_off_and_landing_tuning=take_off_and_landing_tuning,
        link_tuning=link_tuning,
        log_periods=log_periods,
        drone_profile=drone_profile,
        take_over_flight=take_over_flight,
        is_take_off_log_enabled=is_take_off_log_enabled,
    )
