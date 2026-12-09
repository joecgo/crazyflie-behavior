"""The hover program (ADR-0030): runs the hover test once, for the Hover field test.

Arm, take off, hover, land. It uses the mock adapter unless it's run with
--crazyflie. With --chirp, the hover test also chirps and ends with "Charge"
(ADR-0053). --take-off-height sets the height to take off to and hover at
(ADR-0071):

    .venv\\Scripts\\python -m crazyflie_behavior.programs.hover
    .venv\\Scripts\\python -m crazyflie_behavior.programs.hover --crazyflie
    .venv\\Scripts\\python -m crazyflie_behavior.programs.hover --crazyflie --hover-seconds 60
    .venv\\Scripts\\python -m crazyflie_behavior.programs.hover --crazyflie --chirp
    .venv\\Scripts\\python -m crazyflie_behavior.programs.hover --crazyflie --hover-seconds 5 --take-off-height 1.0
    .venv\\Scripts\\python -m crazyflie_behavior.programs.hover --crazyflie --take-off-log

Each snapshot goes to the log file; the console shows the hover test's steps
and each command sent. In a terminal, Ctrl+C sends the interrupt signal, which
makes a stop request: the drone lands.

The exit code is 1 when the hover test failed, even if the program ran fine:
a refused request, a time limit, or a hover the safety layer or a stop request
cut short (ADR-0062). The log shows the cause, not the exit code (ADR-0066).
"""

import argparse
import sys

from crazyflie_behavior.behaviors.hover_test import (
    ARM_TIME_LIMIT,
    CHARGE_MELODY_WAIT,
    CHIRP_PERIOD,
    DEFAULT_HOVER_DURATION,
    FLOOR_CHIRP_WAIT,
    HEIGHT_TOLERANCE,
    LANDED_CHIRP_DELAY,
    MAX_TAKE_OFF_HEIGHT,
    MIN_TAKE_OFF_HEIGHT,
    SILENCE_HOLD,
    TAKE_OFF_HEIGHT,
    TAKE_OFF_TIME_LIMIT,
    HoverTest,
    check_take_off_height,
)
from crazyflie_behavior.loop.tick_step import BehaviorTickStep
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


def hover_test_tuning_group(take_off_height: float) -> TuningGroup:
    """The hover program's own group. `take_off_height` is the height the run flies to."""
    return TuningGroup(
        "hover_test",
        (
            ("take_off_height", take_off_height),
            ("min_take_off_height", MIN_TAKE_OFF_HEIGHT),
            ("max_take_off_height", MAX_TAKE_OFF_HEIGHT),
            ("default_hover_duration", DEFAULT_HOVER_DURATION),
            ("height_tolerance", HEIGHT_TOLERANCE),
            ("arm_time_limit", ARM_TIME_LIMIT),
            ("take_off_time_limit", TAKE_OFF_TIME_LIMIT),
            ("floor_chirp_wait", FLOOR_CHIRP_WAIT),
            ("chirp_period", CHIRP_PERIOD),
            ("landed_chirp_delay", LANDED_CHIRP_DELAY),
            ("charge_melody_wait", CHARGE_MELODY_WAIT),
            ("silence_hold", SILENCE_HOLD),
        ),
    )


def main(arguments: list[str] | None = None, *, clock: Clock | None = None) -> int:
    """Run the hover test once. Returns the program's exit code."""
    parser = argparse.ArgumentParser(prog="hover", description="Arm, take off, hover, land (the Hover field test).")
    parser.add_argument(
        "--crazyflie",
        action="store_true",
        help="fly the real Crazyflie instead of the mock adapter",
    )
    parser.add_argument(
        "--hover-seconds",
        type=float,
        default=DEFAULT_HOVER_DURATION,
        metavar="SECONDS",
        help=f"how long to hover at the take-off height (default: {DEFAULT_HOVER_DURATION:g})",
    )
    parser.add_argument(
        "--chirp",
        action="store_true",
        help=f'chirp on the floor, every {CHIRP_PERIOD:g} s in flight and after landing, then play "Charge"',
    )
    parser.add_argument(
        "--take-off-height",
        type=float,
        default=TAKE_OFF_HEIGHT,
        metavar="METERS",
        help=(
            f"the height to take off to and hover at, {MIN_TAKE_OFF_HEIGHT:g}-{MAX_TAKE_OFF_HEIGHT:g} m "
            f"(default: {TAKE_OFF_HEIGHT:g})"
        ),
    )
    add_take_off_log_option(parser)
    parsed_arguments = parser.parse_args(arguments)
    use_crazyflie: bool = parsed_arguments.crazyflie
    hover_duration: float = parsed_arguments.hover_seconds
    chirp: bool = parsed_arguments.chirp
    take_off_height: float = parsed_arguments.take_off_height
    is_take_off_log_enabled: bool = parsed_arguments.is_take_off_log_enabled
    # Checked first, so a bad height isn't reported as a bad --hover-seconds.
    try:
        check_take_off_height(take_off_height)
    except ValueError as error:
        parser.error(f"--take-off-height: {error}")
    try:
        hover_test = HoverTest(hover_duration, take_off_height=take_off_height, chirp=chirp)
    except ValueError as error:
        parser.error(f"--hover-seconds: {error}")
    if clock is None:  # a test passes a sim clock (ADR-0076)
        clock = RealClock()
    drone = make_drone(use_crazyflie, clock, is_take_off_log_enabled=is_take_off_log_enabled)
    adapter_name = "the Crazyflie" if use_crazyflie else "the mock adapter"
    recorder = make_recorder(use_crazyflie, arguments)
    tick_step = BehaviorTickStep(drone, SafetyLayer(drone), hover_test, recorder)
    description = f"Hover program, {adapter_name}, hovering {hover_duration:g} s at {take_off_height:g} m"
    if chirp:
        description += ", with chirps"
    if is_take_off_log_enabled:
        description += take_off_log_description(use_crazyflie)
    tuning = (*shared_tuning_groups(), hover_test_tuning_group(take_off_height))
    exit_code = run_program("hover", description, drone, tick_step, clock, tuning, recorder)
    # A failed hover test exits 1 even though the program itself ran fine: see `has_failed` (ADR-0062).
    return EXIT_ERROR if exit_code == EXIT_OK and hover_test.has_failed else exit_code


if __name__ == "__main__":
    sys.exit(main())
