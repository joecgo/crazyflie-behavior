"""The failsafe program (ADR-0041, ADR-0049): runs the Failsafe low or Failsafe high field test once.

Arm, take off to `FAILSAFE_TAKE_OFF_HEIGHT` and wait for the safety layer's
failsafe to land the drone. The fault that makes it fire is a forged low
battery: a wrapper around the drone hands the safety layer a snapshot with a
low battery voltage, and logs "FAULT INJECTED". `--fault-at climb` (Failsafe
low) forges it during the initial climb; `--fault-at hover` (Failsafe high)
after a few seconds of hovering. The safety layer itself is unmodified.
It uses the mock adapter unless it's run with --crazyflie:

    .venv\\Scripts\\python -m crazyflie_behavior.programs.failsafe --fault-at climb
    .venv\\Scripts\\python -m crazyflie_behavior.programs.failsafe --crazyflie --fault-at hover
    .venv\\Scripts\\python -m crazyflie_behavior.programs.failsafe --crazyflie --fault-at hover --take-off-log

If the fault never takes effect, the failsafe test lands the drone normally
after a time limit and has failed. The exit code is 0 only if the fault was
injected, the safety pre-check then failed, the test didn't fail by its own
rules, and the run ended without an error: the failsafe's landing runs inside
the tick loop (ADR-0083), and a lost link or a landing that raises makes the
exit code 1 (ADR-0084). ADR-0036 says a program exits nonzero when the
failsafe ends the flight; for this program that is the pass (ADR-0041 amends
the rule).

Exit code 0 doesn't say whether touchdown was confirmed or the final descent
ran out its time limit. The operator's test log records that, from what they
saw and the warnings in the log file. A pytest test checks that the pre-check
failed because of the battery.

The interrupt signal makes a stop request: before the fault, the drone lands
and the test hasn't passed.
"""

import argparse
import sys

from crazyflie_behavior.behaviors.failsafe_test import HEIGHT_TOLERANCE, HOVER_TIME_LIMIT, FailsafeTest
from crazyflie_behavior.behaviors.hover_test import ARM_TIME_LIMIT, TAKE_OFF_HEIGHT, TAKE_OFF_TIME_LIMIT
from crazyflie_behavior.loop.tick_step import BehaviorTickStep
from crazyflie_behavior.programs.faults.forged_low_battery import (
    CLIMB_FAULT_DOWN_RANGE,
    CLIMB_FAULT_READINGS,
    FORGED_BATTERY_VOLTAGE,
    HOVER_DURATION_BEFORE_FAULT,
    FaultTrigger,
    ForgedLowBatteryDrone,
)
from crazyflie_behavior.programs.start_up import (
    EXIT_ERROR,
    EXIT_OK,
    add_take_off_log_option,
    make_drone,
    make_recorder,
    run_program,
    take_off_log_description,
)
from crazyflie_behavior.programs.tuning_values import shared_tuning_groups
from crazyflie_behavior.recording.encoding import TuningGroup
from crazyflie_behavior.safety.safety_layer import SafetyLayer
from crazyflie_behavior.timing.clock import Clock, RealClock

FAILSAFE_TAKE_OFF_HEIGHT = TAKE_OFF_HEIGHT
"""Meters: both tests' take-off height, the Hover test's (ADR-0049). Failsafe low's fault fires
during the initial climb, so the drone gets there only if the fault never fires."""
TEST_NAMES = {FaultTrigger.CLIMB: "Failsafe low", FaultTrigger.HOVER: "Failsafe high"}


def failsafe_tuning_groups(take_off_height: float) -> tuple[TuningGroup, ...]:
    """The failsafe program's own groups: one for the failsafe test and one for the forged low battery drone.

    The failsafe test uses the hover test's `ARM_TIME_LIMIT` and `TAKE_OFF_TIME_LIMIT`. `take_off_height` is the
    height the run flies to.
    """
    return (
        TuningGroup(
            "failsafe_test",
            (
                ("take_off_height", take_off_height),
                ("height_tolerance", HEIGHT_TOLERANCE),
                ("arm_time_limit", ARM_TIME_LIMIT),
                ("take_off_time_limit", TAKE_OFF_TIME_LIMIT),
                ("hover_time_limit", HOVER_TIME_LIMIT),
            ),
        ),
        TuningGroup(
            "forged_low_battery",
            (
                ("hover_duration_before_fault", HOVER_DURATION_BEFORE_FAULT),
                ("forged_battery_voltage", FORGED_BATTERY_VOLTAGE),
                ("climb_fault_down_range", CLIMB_FAULT_DOWN_RANGE),
                ("climb_fault_readings", CLIMB_FAULT_READINGS),
            ),
        ),
    )


def main(arguments: list[str] | None = None, *, clock: Clock | None = None) -> int:
    """Run the failsafe test once. Returns the exit code: 0 only if it passed, as the module docstring says."""
    parser = argparse.ArgumentParser(
        prog="failsafe",
        description=(
            "Take off, hover, forge a low battery so the failsafe lands the drone "
            "(the Failsafe low and Failsafe high field tests)."
        ),
    )
    parser.add_argument(
        "--crazyflie",
        action="store_true",
        help="fly the real Crazyflie instead of the mock adapter",
    )
    parser.add_argument(
        "--fault-at",
        required=True,
        choices=[trigger.value for trigger in FaultTrigger],
        help="when the battery is forged: during the initial climb (Failsafe low) or after a hover (Failsafe high)",
    )
    add_take_off_log_option(parser)
    parsed_arguments = parser.parse_args(arguments)
    use_crazyflie: bool = parsed_arguments.crazyflie
    trigger = FaultTrigger(parsed_arguments.fault_at)
    is_take_off_log_enabled: bool = parsed_arguments.is_take_off_log_enabled
    height = FAILSAFE_TAKE_OFF_HEIGHT
    if clock is None:  # a test passes a sim clock (ADR-0076)
        clock = RealClock()
    drone = ForgedLowBatteryDrone(
        make_drone(use_crazyflie, clock, is_take_off_log_enabled=is_take_off_log_enabled), trigger
    )
    safety_layer = SafetyLayer(drone)
    failsafe_test = FailsafeTest(height)
    adapter_name = "the Crazyflie" if use_crazyflie else "the mock adapter"
    recorder = make_recorder(use_crazyflie, arguments)
    tick_step = BehaviorTickStep(drone, safety_layer, failsafe_test, recorder)
    test_name = TEST_NAMES[trigger]
    description = f"Failsafe program, {adapter_name}, {test_name} ({height:g} m)"
    if is_take_off_log_enabled:
        description += take_off_log_description(use_crazyflie)
    tuning = (*shared_tuning_groups(), *failsafe_tuning_groups(height))
    exit_code = run_program("failsafe", description, drone, tick_step, clock, tuning, recorder)
    if exit_code != EXIT_OK:
        return exit_code
    # The run ended without an error (`disconnect()` returned). It passed if the fault was injected, the
    # safety pre-check failed, and the test didn't fail by its own rules.
    test_passed = (
        drone.has_forged_battery_voltage and safety_layer.pre_check_has_failed and not failsafe_test.has_failed
    )
    return EXIT_OK if test_passed else EXIT_ERROR


if __name__ == "__main__":
    sys.exit(main())
