"""The bench program (ADR-0028): connect, tick, and record every snapshot. Never commands the drone.

For the Bench field test, with the propellers on (ADR-0044). It uses the mock
adapter unless it's run with --crazyflie:

    .venv\\Scripts\\python -m crazyflie_behavior.programs.bench
    .venv\\Scripts\\python -m crazyflie_behavior.programs.bench --crazyflie
    .venv\\Scripts\\python -m crazyflie_behavior.programs.bench --crazyflie --take-off-log

Each snapshot goes to the recording (ADR-0034); the console and the log file get a summary every second.
With --take-off-log, the take-off block runs from connect until just after the
first tick (glossary: Take-off block), so the data ages show what its radio load
does (ADR-0063, ADR-0065).
"""

import argparse
import logging
import sys
from collections.abc import Callable

from crazyflie_behavior.drone.interface import DroneInterface
from crazyflie_behavior.flight_state import FlightState
from crazyflie_behavior.log_helpers import format_yes_or_no
from crazyflie_behavior.loop.tick_loop import TickStep
from crazyflie_behavior.programs.start_up import (
    add_set_option,
    add_take_off_log_option,
    build_tuning_for_run,
    get_take_off_log_description,
    make_drone,
    make_recorder,
    run_program,
)
from crazyflie_behavior.recording.recorder import Recorder, TickStepRecord
from crazyflie_behavior.snapshot import RangeReading, RangeStatus, Snapshot, Stamped
from crazyflie_behavior.timing.clock import Clock, RealClock
from crazyflie_behavior.tuning import TuningGroup

# Not __name__: run as a program, this module is called __main__, which is
# outside the project's loggers and would lose the debug lines.
logger = logging.getLogger("crazyflie_behavior.programs.bench")

SUMMARY_PERIOD = 1.0
"""Seconds between snapshot summaries on the console."""
OWN_TUNING_DEFAULTS: tuple[TuningGroup, ...] = ()
"""The bench program has no tuning groups of its own (ADR-0115)."""


class BenchTickStep(TickStep):
    """Takes a snapshot each tick and logs a summary every second. Never commands the drone.

    With a recorder, each snapshot is recorded, with the flight state `connect()` returned and no attempts or events
    (ADR-0088).
    """

    def __init__(self, drone: DroneInterface, recorder: Recorder | None = None) -> None:
        self._drone = drone
        self._recorder = recorder
        self._flight_state: FlightState | None = None
        """None until `connect()` has returned. Nothing changes it after that: the bench never flies."""
        self._next_summary_time: float | None = None
        self._is_stop_requested = False

    def connect(self) -> None:
        self._flight_state = self._drone.connect()

    def disconnect(self) -> None:
        self._drone.disconnect(self._flight_state)

    def request_stop(self) -> None:
        """Makes the next `run()` report done. The bench never flies, so nothing lands (ADR-0083)."""
        self._is_stop_requested = True

    def stop_after_error(self) -> None:
        """As after a stop request: there's nothing to land."""
        self._is_stop_requested = True

    def run(self, time: float, dt: float) -> bool:
        snapshot = self._drone.take_snapshot(dt)
        if self._recorder is not None and self._flight_state is not None:
            self._recorder.record_tick(TickStepRecord(snapshot, self._flight_state))
        if self._next_summary_time is None or time >= self._next_summary_time:
            logger.info("%s", format_snapshot_summary(snapshot))
            self._next_summary_time = time + SUMMARY_PERIOD
        return self._is_stop_requested  # runs until stopped


def format_snapshot_summary(snapshot: Snapshot) -> str:
    """One line describing a snapshot, with how old each value is."""
    now = snapshot.time
    parts = [
        _format_stamped(
            "position",
            snapshot.position_estimate,
            now,
            lambda p: f"{p.x:.2f}, {p.y:.2f}, {p.z:.2f} m",
        ),
        _format_stamped(
            "velocity",
            snapshot.velocity_estimate,
            now,
            lambda v: f"{v.x:.2f}, {v.y:.2f}, {v.z:.2f} m/s",
        ),
        _format_stamped("velocity uncertainty", snapshot.velocity_uncertainty, now, lambda u: f"{u:.3f} m/s"),
        _format_stamped("battery", snapshot.battery_voltage, now, lambda v: f"{v:.2f} V"),
        _format_stamped(
            "status",
            snapshot.drone_status,
            now,
            lambda s: (
                f"armed {format_yes_or_no(s.is_armed)}, flying {format_yes_or_no(s.is_flying)}, "
                f"crashed {format_yes_or_no(s.is_crashed)}, tumbled {format_yes_or_no(s.is_tumbled)}"
            ),
        ),
    ]
    readings = snapshot.range_readings
    for name, reading in [
        ("front", readings.front),
        ("back", readings.back),
        ("left", readings.left),
        ("right", readings.right),
        ("up", readings.up),
        ("down", readings.down),
    ]:
        parts.append(_format_stamped(name, reading, now, _format_range))
    return " | ".join(parts)


def _format_stamped[T](name: str, stamped: Stamped[T] | None, now: float, format_value: Callable[[T], str]) -> str:
    if stamped is None:
        return f"{name} no reading yet"
    # `now` is the snapshot's time, so the age isn't negative (ADR-0046); max() is only a guard.
    age_ms = max(0.0, stamped.compute_age(now)) * 1000.0
    return f"{name} {format_value(stamped.value)} ({age_ms:.0f} ms old)"


def _format_range(reading: RangeReading) -> str:
    if reading.status is RangeStatus.DISTANCE and reading.distance is not None:
        return f"{reading.distance:.2f} m"
    return "out of range" if reading.status is RangeStatus.OUT_OF_RANGE else "invalid"


def main(arguments: list[str] | None = None, *, clock: Clock | None = None) -> int:
    """Run the bench program until a stop request. Returns the program's exit code."""
    parser = argparse.ArgumentParser(
        prog="bench", description="Connect, tick and record every snapshot (the Bench field test)."
    )
    parser.add_argument(
        "--crazyflie",
        action="store_true",
        help="use the real Crazyflie instead of the mock adapter",
    )
    add_take_off_log_option(parser)
    add_set_option(parser)
    parsed_arguments = parser.parse_args(arguments)
    use_crazyflie: bool = parsed_arguments.crazyflie
    is_take_off_log_enabled: bool = parsed_arguments.is_take_off_log_enabled
    tuning = build_tuning_for_run(parser, parsed_arguments.tuning_overrides, OWN_TUNING_DEFAULTS)
    if clock is None:  # a test passes a sim clock (ADR-0076)
        clock = RealClock()
    drone = make_drone(use_crazyflie, clock, tuning.shared, is_take_off_log_enabled=is_take_off_log_enabled)
    adapter_name = "the Crazyflie" if use_crazyflie else "the mock adapter"
    recorder = make_recorder(use_crazyflie, arguments)
    description = f"Bench program, {adapter_name}"
    if is_take_off_log_enabled:
        description += get_take_off_log_description(use_crazyflie)
    tick_step = BenchTickStep(drone, recorder)
    return run_program("bench", description, tick_step, clock, tuning, recorder)


if __name__ == "__main__":
    sys.exit(main())
