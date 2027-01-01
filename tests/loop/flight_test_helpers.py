"""Whole flights on the mock adapter, for the tick step's tests and the random flights: a drone that notes what happens
to it, and can have its sends fail and its snapshots changed."""

from collections.abc import Callable
from dataclasses import replace
from itertools import groupby
from typing import Any

import pytest
from tests.default_tuning import DECISION_TUNING, READING_LIMITS, TICK_TUNING

from crazyflie_behavior.behaviors.behavior import Behavior
from crazyflie_behavior.drone.interface import DroneInterface
from crazyflie_behavior.drone.mock_adapter import MockAdapter
from crazyflie_behavior.drone_commands import (
    Arm,
    DroneCommand,
    HighLevelDescent,
    HighLevelMove,
    LevelSetpoint,
    RelativeHighLevelMove,
    StartTakeOff,
    StopMotors,
    VelocitySetpoint,
)
from crazyflie_behavior.loop.tick_step import BehaviorTickStep
from crazyflie_behavior.recording.recorder import Recorder, TickStepRecord
from crazyflie_behavior.snapshot import Snapshot
from crazyflie_behavior.timing.clock import SimClock

TICK_PERIOD = 0.05
GIVE_UP_AFTER_TICKS = 1500
"""A flight that isn't over by then never ends."""
ON_THE_FLOOR_BELOW = READING_LIMITS.touchdown_down_range + 0.005
"""Meters: motors that stop above this drop the drone."""

LANDING = [VelocitySetpoint, LevelSetpoint, StopMotors]
"""The types of command a normal landing sends, in order."""
WHOLE_FLIGHT = [Arm, StartTakeOff, LevelSetpoint, VelocitySetpoint, HighLevelMove, *LANDING]
"""The types of command a normal flight sends, in order."""


class WatchedDrone:
    """The mock adapter, with a note of every time its motors stopped in the air."""

    def __init__(
        self,
        clock: SimClock,
        *,
        take_over_flight: bool = False,
        change_snapshot: Callable[[int, Snapshot], Snapshot] | None = None,
        breaks_on: Callable[[int, DroneCommand], str | None] | None = None,
    ) -> None:
        """`change_snapshot` gets the tick's number, from 1, and its snapshot. `breaks_on` gets a send's number, from 1,
        and its command: the send raises "before" the command goes out, "after" it, or not at all (None)."""
        self.mock = MockAdapter(clock, take_over_flight=take_over_flight)
        self.stops_in_the_air: list[str] = []
        self.longest_setpoint_pause = 0.0
        """Seconds: the longest the drone followed a setpoint stream without getting a setpoint."""
        self.snapshots: list[Snapshot] = []
        self.commands: list[DroneCommand] = []
        """Every command it was sent, those whose send raised too."""
        self._last_setpoint_at: float | None = None
        """None unless the latest movement that reached the drone was a setpoint."""
        self._change_snapshot = change_snapshot
        self._breaks_on = breaks_on

    def make_interface(self) -> DroneInterface:
        return replace(self.mock.make_interface(), take_snapshot=self.take_snapshot, send=self.send)

    def take_snapshot(self, dt: float) -> Snapshot:
        was_flying, height = self.mock.fake_drone.is_flying, self.mock.fake_drone.position.z
        snapshot = self.mock.take_snapshot(dt)
        if was_flying and not self.mock.fake_drone.is_flying:
            self.stops_in_the_air.append(f"the setpoint stream stopped at {height:.2f} m")
        if self._last_setpoint_at is not None:
            self.longest_setpoint_pause = max(self.longest_setpoint_pause, snapshot.time - self._last_setpoint_at)
        if self._change_snapshot is not None:
            snapshot = self._change_snapshot(len(self.snapshots) + 1, snapshot)
        self.snapshots.append(snapshot)
        return snapshot

    def send(self, command: DroneCommand) -> None:
        self.commands.append(command)
        breaks = None if self._breaks_on is None else self._breaks_on(len(self.commands), command)
        if breaks == "before":
            raise RuntimeError("the send broke before the command went out")
        drone = self.mock.fake_drone
        if isinstance(command, StopMotors) and drone.is_flying and drone.position.z > ON_THE_FLOOR_BELOW:
            self.stops_in_the_air.append(f"a motor stop at {drone.position.z:.2f} m")
        self.mock.send(command)
        if isinstance(command, StartTakeOff | LevelSetpoint | VelocitySetpoint):
            self._last_setpoint_at = self.snapshots[-1].time
        elif isinstance(command, HighLevelMove | RelativeHighLevelMove | HighLevelDescent | StopMotors):
            self._last_setpoint_at = None
        if breaks == "after":
            raise RuntimeError("the send broke after the command went out")


class FakeRecorder(Recorder):
    """Keeps what the tick step hands it instead of writing a file."""

    def __init__(self) -> None:
        super().__init__("mock", ())
        self.records: list[TickStepRecord] = []

    def record_tick(self, record: TickStepRecord) -> None:
        self.records.append(record)


def connect(
    drone: MockAdapter | WatchedDrone | DroneInterface, behavior: Behavior[Any], recorder: Recorder | None = None
) -> BehaviorTickStep[Any]:
    """A tick step for `drone`, connected."""
    interface = drone if isinstance(drone, DroneInterface) else drone.make_interface()
    tick_step = BehaviorTickStep(interface, behavior, DECISION_TUNING, TICK_TUNING, recorder)
    tick_step.connect()
    return tick_step


def fly(tick_step: BehaviorTickStep[Any], clock: SimClock, *, is_stop_requested: bool = False) -> int:
    """Tick until the tick step is done. Returns how many ticks it took."""
    for tick_number in range(1, GIVE_UP_AFTER_TICKS + 1):
        is_done = tick_step.run(clock.now(), TICK_PERIOD, is_stop_requested)
        clock.advance(TICK_PERIOD)
        if is_done:
            return tick_number
    pytest.fail(f"Not done after {GIVE_UP_AFTER_TICKS} ticks")


def fly_through_an_error(tick_step: BehaviorTickStep[Any], clock: SimClock) -> Exception:
    """Tick until a tick raises, then go on with the flight over, as a program does. Returns the error."""
    try:
        fly(tick_step, clock)
    except RuntimeError as error:
        clock.advance(TICK_PERIOD)
        tick_step.stop_after_error()
        fly(tick_step, clock)
        return error
    pytest.fail("No tick raised")


def tick_until(tick_step: BehaviorTickStep[Any], clock: SimClock, is_reached: Callable[[], bool]) -> None:
    """Tick until `is_reached`, which has to come before the tick step is done."""
    for _ in range(GIVE_UP_AFTER_TICKS):
        if is_reached():
            return
        assert not tick_step.run(clock.now(), TICK_PERIOD)
        clock.advance(TICK_PERIOD)
    pytest.fail(f"Not reached after {GIVE_UP_AFTER_TICKS} ticks")


def get_steps(commands: list[DroneCommand]) -> list[type]:
    """The type of each command. One sent again right after itself counts once."""
    return [type(command) for command, _repeats in groupby(commands)]
