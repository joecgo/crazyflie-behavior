"""The hover program (ADR-0030): runs the hover test once, for the Hover field test.

Arm, take off, hover, land. It uses the mock adapter unless it's run with
--crazyflie. With --chirp, the hover test also chirps and ends with "Charge"
(ADR-0053). --set overrides a tuning value for the run, within its override
range, such as the take-off height or the hover duration (ADR-0071, ADR-0116):

    .venv\\Scripts\\python -m crazyflie_behavior.programs.hover
    .venv\\Scripts\\python -m crazyflie_behavior.programs.hover --crazyflie
    .venv\\Scripts\\python -m crazyflie_behavior.programs.hover --crazyflie --set hover_test.hover_duration=60
    .venv\\Scripts\\python -m crazyflie_behavior.programs.hover --crazyflie --chirp
    .venv\\Scripts\\python -m crazyflie_behavior.programs.hover --crazyflie --set hover_test.take_off_height=1.0
    .venv\\Scripts\\python -m crazyflie_behavior.programs.hover --crazyflie --take-off-log

Each snapshot goes to the recording (ADR-0034); the console shows the hover test's steps
and each command sent. In a terminal, Ctrl+C sends the interrupt signal, which
makes a stop request: the drone lands.

The exit code is 1 when the hover test failed, even if the program ran fine:
a refused request, a time limit, or a hover the safety layer or a stop request
cut short (ADR-0062). The log shows the cause, not the exit code (ADR-0066).
"""

import argparse
import sys

from crazyflie_behavior.behaviors.behavior import BehaviorStatus
from crazyflie_behavior.behaviors.hover_test import HoverTest, HoverTestTuning
from crazyflie_behavior.loop.tick_step import BehaviorTickStep
from crazyflie_behavior.programs.start_up import (
    EXIT_ERROR,
    EXIT_OK,
    add_set_option,
    add_take_off_log_option,
    build_tuning_for_run,
    get_take_off_log_description,
    make_drone,
    make_recorder,
    run_program,
)
from crazyflie_behavior.safety.safety_layer import SafetyLayer
from crazyflie_behavior.timing.clock import Clock, RealClock
from crazyflie_behavior.tuning import TuningGroup

OWN_TUNING_DEFAULTS: tuple[TuningGroup, ...] = (HoverTestTuning(),)
"""The hover program's own tuning groups, with their defaults (ADR-0115)."""


def main(arguments: list[str] | None = None, *, clock: Clock | None = None) -> int:
    """Run the hover test once. Returns the program's exit code."""
    parser = argparse.ArgumentParser(prog="hover", description="Arm, take off, hover, land (the Hover field test).")
    parser.add_argument(
        "--crazyflie",
        action="store_true",
        help="fly the real Crazyflie instead of the mock adapter",
    )
    parser.add_argument(
        "--chirp",
        dest="should_chirp",
        action="store_true",
        help=(
            f"chirp on the floor, every {HoverTestTuning().chirp_period:g} s in flight and after landing, "
            'then play "Charge"'
        ),
    )
    add_take_off_log_option(parser)
    add_set_option(parser)
    parsed_arguments = parser.parse_args(arguments)
    use_crazyflie: bool = parsed_arguments.crazyflie
    should_chirp: bool = parsed_arguments.should_chirp
    is_take_off_log_enabled: bool = parsed_arguments.is_take_off_log_enabled
    tuning = build_tuning_for_run(parser, parsed_arguments.tuning_overrides, OWN_TUNING_DEFAULTS)
    hover_tuning = tuning.get_own_group(HoverTestTuning)
    hover_test = HoverTest(hover_tuning, should_chirp=should_chirp)
    if clock is None:  # a test passes a sim clock (ADR-0076)
        clock = RealClock()
    shared_tuning = tuning.shared
    drone = make_drone(use_crazyflie, clock, shared_tuning, is_take_off_log_enabled=is_take_off_log_enabled)
    adapter_name = "the Crazyflie" if use_crazyflie else "the mock adapter"
    recorder = make_recorder(use_crazyflie, arguments)
    safety_layer = SafetyLayer(drone, safety=shared_tuning.safety, reading_limits=shared_tuning.reading_limits)
    tick_step = BehaviorTickStep(drone, safety_layer, hover_test, shared_tuning.tick, recorder)
    description = (
        f"Hover program, {adapter_name}, hovering {hover_tuning.hover_duration:g} s "
        f"at {hover_tuning.take_off_height:g} m"
    )
    if should_chirp:
        description += ", with chirps"
    if is_take_off_log_enabled:
        description += get_take_off_log_description(use_crazyflie)
    exit_code = run_program("hover", description, drone, tick_step, clock, tuning, recorder)
    if exit_code != EXIT_OK:
        return exit_code
    # A failed hover test exits 1 even though the program itself ran fine. One the flight end interrupted passed
    # only if its own landing was over, with no failure before it (ADR-0062, ADR-0122).
    match tick_step.behavior_status:
        case BehaviorStatus.SUCCEEDED:
            has_test_passed = True
        case BehaviorStatus.FAILED | BehaviorStatus.RUNNING:
            has_test_passed = False
        case BehaviorStatus.INTERRUPTED:
            has_test_passed = hover_test.has_own_landing_ended_without_failing
    return EXIT_OK if has_test_passed else EXIT_ERROR


if __name__ == "__main__":
    sys.exit(main())
