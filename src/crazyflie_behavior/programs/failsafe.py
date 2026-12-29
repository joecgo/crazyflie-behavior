"""The failsafe program (ADR-0041, ADR-0049): runs the Failsafe low or Failsafe high field test once.

Arm, take off to the failsafe test's take-off height and wait for the safety
layer's failsafe to land the drone. The fault that makes it fire is a forged low
battery: a fault drone, the forged low battery drone, hands the safety layer a snapshot with a
low battery voltage, and logs "FAULT INJECTED". `--fault-at climb` (Failsafe
low) forges it during the initial climb; `--fault-at hover` (Failsafe high)
after a few seconds of hovering. The safety layer itself is unmodified.
It uses the mock adapter unless it's run with --crazyflie:

    .venv\\Scripts\\python -m crazyflie_behavior.programs.failsafe --fault-at climb
    .venv\\Scripts\\python -m crazyflie_behavior.programs.failsafe --crazyflie --fault-at hover
    .venv\\Scripts\\python -m crazyflie_behavior.programs.failsafe --crazyflie --fault-at hover --take-off-log

If the fault never takes effect, the failsafe test fails at a time limit and
the flight end lands the drone normally; a fault that fires during that
landing doesn't make it pass (ADR-0122). The exit code is 0 only if the fault was
injected, the safety pre-check failed on the low battery and nothing else, the
test didn't fail by its own rules, and the run ended without an error. So a
second fault on that tick, such as a crash the drone reports, makes it 1
(ADR-0131). The log ends by saying whether the test passed, and why if it didn't.
The failsafe's landing runs inside the tick loop (ADR-0083), and a lost link or
a landing that raises makes the exit code 1 (ADR-0084). ADR-0036 says a program
exits nonzero when the failsafe ends the flight; for this program that is the
pass (ADR-0041 amends the rule).

Exit code 0 doesn't say whether touchdown was confirmed or the final descent
ran out its time limit. The operator's test log records that, from what they
saw and the warnings in the log file.

The interrupt signal makes a stop request: before the fault, the drone lands
and the test hasn't passed.
"""

import argparse
import logging
import sys

from crazyflie_behavior.behaviors.behavior import BehaviorStatus
from crazyflie_behavior.behaviors.failsafe_test import FailsafeTest, FailsafeTestTuning
from crazyflie_behavior.loop.tick_step import BehaviorTickStep
from crazyflie_behavior.programs.faults.forged_low_battery import (
    FaultTrigger,
    ForgedLowBatteryDrone,
    ForgedLowBatteryTuning,
)
from crazyflie_behavior.programs.start_up import (
    add_set_option,
    add_take_off_log_option,
    build_tuning_for_run,
    get_take_off_log_description,
    make_drone,
    make_recorder,
    run_program,
)
from crazyflie_behavior.safety.requests import SafetyRule
from crazyflie_behavior.safety.safety_layer import SafetyLayer
from crazyflie_behavior.timing.clock import Clock, RealClock
from crazyflie_behavior.tuning import TuningGroup

# Not __name__, which is __main__ when this runs as a program: that's outside the project's loggers.
logger = logging.getLogger("crazyflie_behavior.programs.failsafe")

OWN_TUNING_DEFAULTS: tuple[TuningGroup, ...] = (FailsafeTestTuning(), ForgedLowBatteryTuning())
"""The failsafe program's own tuning groups, with their defaults (ADR-0115): the failsafe test's and the forged low
battery drone's."""
TEST_NAMES = {FaultTrigger.CLIMB: "Failsafe low", FaultTrigger.HOVER: "Failsafe high"}


def main(arguments: list[str] | None = None, *, clock: Clock | None = None) -> int:
    """Run the failsafe test once. Returns the exit code: 0 only if it passed, as the module docstring says."""
    parser = argparse.ArgumentParser(
        prog="failsafe",
        description=(
            "Take off, and forge a low battery during the climb or a hover, so the failsafe lands the drone "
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
    add_set_option(parser)
    parsed_arguments = parser.parse_args(arguments)
    use_crazyflie: bool = parsed_arguments.crazyflie
    trigger = FaultTrigger(parsed_arguments.fault_at)
    is_take_off_log_enabled: bool = parsed_arguments.is_take_off_log_enabled
    tuning = build_tuning_for_run(parser, parsed_arguments.tuning_overrides, OWN_TUNING_DEFAULTS)
    shared_tuning = tuning.shared
    failsafe_test_tuning = tuning.get_own_group(FailsafeTestTuning)
    if clock is None:  # a test passes a sim clock (ADR-0076)
        clock = RealClock()
    drone = ForgedLowBatteryDrone(
        make_drone(use_crazyflie, clock, shared_tuning, is_take_off_log_enabled=is_take_off_log_enabled),
        trigger,
        tuning=tuning.get_own_group(ForgedLowBatteryTuning),
        failsafe_test_tuning=failsafe_test_tuning,
    )
    safety_layer = SafetyLayer(drone)
    failsafe_test = FailsafeTest(failsafe_test_tuning)
    adapter_name = "the Crazyflie" if use_crazyflie else "the mock adapter"
    recorder = make_recorder(use_crazyflie, arguments)
    tick_step = BehaviorTickStep(
        drone, safety_layer, failsafe_test, shared_tuning.decision, shared_tuning.tick, recorder
    )
    test_name = TEST_NAMES[trigger]
    description = f"Failsafe program, {adapter_name}, {test_name} ({failsafe_test_tuning.take_off_height:g} m)"
    if is_take_off_log_enabled:
        description += get_take_off_log_description(use_crazyflie)
    return run_program(
        "failsafe",
        description,
        drone,
        tick_step,
        clock,
        tuning,
        recorder,
        lambda: _report_run_result(test_name, drone, safety_layer, tick_step),
    )


def _report_run_result[StateT](
    test_name: str, drone: ForgedLowBatteryDrone, safety_layer: SafetyLayer, tick_step: BehaviorTickStep[StateT]
) -> bool:
    """Log whether the test passed, and why if it didn't. Returns True if it passed.

    Only for a run that ended without an error. It passed if the fault was injected, the low battery
    is the only rule the safety pre-check failed on, and the flight end interrupted the test: it didn't end by its
    own rules (ADR-0122, ADR-0131).
    """
    broken_rules = [failure.rule for failure in safety_layer.pre_check_failures]
    has_test_passed = (
        drone.has_forged_battery_voltage
        and broken_rules == [SafetyRule.LOW_BATTERY]
        and tick_step.behavior_status is BehaviorStatus.INTERRUPTED
    )
    if has_test_passed:
        logger.info("%s passed", test_name)
    elif not broken_rules:  # a stop request, or the test failed by its own rules: an earlier line says which
        logger.error("%s didn't pass: the failsafe didn't end the test", test_name)
    elif not drone.has_forged_battery_voltage:
        logger.error("%s didn't pass: the safety pre-check failed before the battery voltage was forged", test_name)
    else:
        logger.error(
            "%s didn't pass: the safety pre-check failed on something besides the forged low battery", test_name
        )
    return has_test_passed


if __name__ == "__main__":
    sys.exit(main())
