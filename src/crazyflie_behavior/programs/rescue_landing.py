"""The rescue landing program (ADR-0038): lands a drone a lost program left flying.

After a crash, a hang or a stopped program, the drone can still be in the air.
Run this, not the game program: it connects without resetting the position
estimate, takes over the flight and lands the drone with the normal landing.
It uses the mock adapter unless it's run with --crazyflie:

    .venv\\Scripts\\python -m crazyflie_behavior.programs.rescue_landing
    .venv\\Scripts\\python -m crazyflie_behavior.programs.rescue_landing --crazyflie

The exit code says how the rescue ended, not only the program:
- 1 if it failed (a refused landing, or the drone still reporting flying after the time limit), if it
  was cut short (a stop request or a failed safety pre-check, so the flight end landed the drone
  instead), or if the program stopped with an error.
- 130 if the interrupt signal stopped it before the tick loop started.
- 0 otherwise, also if the run ended before the behavior's first tick (ADR-0122).

If this can't bring the drone down, the last resort is `tools/emergency_stop.py`:
slide something soft under the drone first.
"""

import argparse
import sys
from collections.abc import Mapping

from crazyflie_behavior.behaviors.behavior import BehaviorStatus
from crazyflie_behavior.behaviors.rescue_landing import RescueLandingTuning, make_rescue_landing
from crazyflie_behavior.loop.tick_step import BehaviorTickStep
from crazyflie_behavior.programs.start_up import (
    EXIT_ERROR,
    EXIT_OK,
    add_set_option,
    build_tuning_for_run,
    make_drone,
    make_recorder,
    run_program,
)
from crazyflie_behavior.timing.clock import Clock, RealClock
from crazyflie_behavior.tuning import TuningGroup

OWN_TUNING_DEFAULTS: Mapping[str, TuningGroup] = {"rescue_landing": RescueLandingTuning()}
"""The rescue landing program's own tuning groups, with their defaults (ADR-0115)."""


def main(arguments: list[str] | None = None, *, clock: Clock | None = None) -> int:
    """Take over a flying drone and land it. Returns the program's exit code."""
    parser = argparse.ArgumentParser(
        prog="rescue_landing", description="Take over a drone a lost program left flying, and land it (ADR-0038)."
    )
    parser.add_argument(
        "--crazyflie",
        action="store_true",
        help="rescue the real Crazyflie instead of the mock adapter",
    )
    add_set_option(parser)
    parsed_arguments = parser.parse_args(arguments)
    use_crazyflie: bool = parsed_arguments.crazyflie
    tuning = build_tuning_for_run(parser, parsed_arguments.tuning_overrides, OWN_TUNING_DEFAULTS)
    shared_tuning = tuning.shared
    if clock is None:  # a test passes a sim clock (ADR-0076)
        clock = RealClock()
    drone = make_drone(use_crazyflie, clock, shared_tuning, take_over_flight=True)
    rescue_landing = make_rescue_landing(tuning.get_own_group(RescueLandingTuning))
    adapter_name = "the Crazyflie" if use_crazyflie else "the mock adapter"
    recorder = make_recorder(use_crazyflie, arguments)
    tick_step = BehaviorTickStep(drone, rescue_landing, shared_tuning.decision, shared_tuning.tick, recorder)
    description = f"Rescue landing program, {adapter_name}"
    exit_code = run_program("rescue_landing", description, tick_step, clock, tuning, recorder)
    if exit_code != EXIT_OK:
        return exit_code
    # The program ran fine, so what's left is how the rescue ended.
    is_failed = tick_step.run_result.behavior_status in (BehaviorStatus.FAILED, BehaviorStatus.INTERRUPTED)
    return EXIT_ERROR if is_failed else EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
