"""Random flights on the mock adapter: a behavior that often asks for the wrong thing, values that go quiet and sends
that raise. Whatever the mix, the drone comes down with its motors running."""

from dataclasses import dataclass, replace
from random import Random
from typing import NamedTuple, cast

import pytest
from tests.command_examples import REQUEST_EXAMPLES, make_climb_steady, make_take_off
from tests.default_tuning import READING_LIMITS, TAKE_OFF_AND_LANDING_TUNING
from tests.loop.flight_test_helpers import TICK_PERIOD, WatchedDrone, connect
from tests.type_alias_helpers import classes_in

from crazyflie_behavior.behaviors.behavior import Behavior, BehaviorStatus, Decision
from crazyflie_behavior.behaviors.landing import get_next_landing_request
from crazyflie_behavior.behaviors.take_off import Climbing, get_climb_progress
from crazyflie_behavior.drone.connection_helpers import LinkClosure
from crazyflie_behavior.drone_commands import (
    DroneCommand,
    HighLevelMove,
    LevelSetpoint,
    MovementCommand,
    StartTakeOff,
    StopMotors,
    VelocitySetpoint,
)
from crazyflie_behavior.flight_state import (
    get_estimated_height,
    get_fresh_down_distance,
    has_fresh_flow,
    is_landing,
)
from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.safety.requests import (
    ArmRequest,
    ClimbSteadyRequest,
    MovementRequest,
    Refusal,
)
from crazyflie_behavior.safety.tick_context import TickContext
from crazyflie_behavior.snapshot import Snapshot
from crazyflie_behavior.timing.clock import SimClock

GIVE_UP_AFTER_TICKS = 1500
"""75 s: a landing that never ends is an error 60 s after the flight end."""
TAKE_OFF_HEIGHT = 0.5
"""Meters: every climb here goes to it."""
MOVEMENTS = [
    make_climb_steady(TAKE_OFF_HEIGHT)
    if request_type is ClimbSteadyRequest
    else cast(MovementRequest, REQUEST_EXAMPLES[request_type])
    for request_type in sorted(classes_in(MovementRequest), key=lambda request_type: request_type.__name__)
]
MOVING_COMMANDS = (StartTakeOff, StopMotors, *classes_in(MovementCommand))


@dataclass(frozen=True, slots=True)
class OftenWrong(Behavior[None]):
    """Takes off to `TAKE_OFF_HEIGHT` and hovers until it ends at random, but on many ticks it asks for any movement at
    all. Once one of those starts a landing, it goes on with it."""

    random: Random
    sense: float
    """How often it asks for the right one."""
    start_state: None = None

    def decide(self, state: None, tick: TickContext, refusals: tuple[Refusal, ...]) -> Decision[None]:
        if len(refusals) > 1:
            return Decision(BehaviorStatus.RUNNING, state)
        if self.random.random() < 0.004:
            return Decision(self.random.choice([BehaviorStatus.SUCCEEDED, BehaviorStatus.FAILED]), state)
        # Once refused, it mostly asks for the right one: without a next setpoint, few flights would get off the floor.
        sense = 0.95 if refusals else self.sense
        movement = _choose_right(tick) if self.random.random() < sense else self.random.choice(MOVEMENTS)
        return Decision(BehaviorStatus.RUNNING, state, movement)


def _choose_right(tick: TickContext) -> MovementRequest | None:
    flight_state, status = tick.flight_state, tick.snapshot.drone_status
    if flight_state.flight_started_at is None:
        return ArmRequest() if status is None or not status.value.is_armed else make_take_off(TAKE_OFF_HEIGHT)
    if is_landing(flight_state):
        return get_next_landing_request(tick)
    progress = get_climb_progress(tick, TAKE_OFF_HEIGHT, height_tolerance=0.0)
    return progress.request if isinstance(progress, Climbing) else None


class Send(NamedTuple):
    """A command on its way to the drone, with the snapshot of its tick."""

    snapshot: Snapshot
    command: DroneCommand
    has_raised: bool


class FlakyDrone(WatchedDrone):
    """From a random tick on, up to three of its values stay at their last reading or go missing, and up to two of its
    sends raise. On some flights the estimated height sticks while new estimates still arrive: then only its backup time
    ends a steady climb. No other value goes wrong: a falsely low down range can stop the motors in the air."""

    def __init__(self, clock: SimClock, random: Random) -> None:
        super().__init__(clock, change_snapshot=self._lose_values, breaks_on=self._break_sends)
        self._quiet_from_tick = random.randrange(3, 160)
        self._quiet_values = random.sample(["status", "position", "uncertainty", "down range"], random.randrange(4))
        self._go_missing = random.random() < 0.5
        self._height_sticks_from_tick = random.randrange(3, 30) if random.random() < 0.2 else None
        self._broken_sends = {
            random.randrange(1, 90): random.choice(["before", "after"]) for _ in range(random.choice([0, 0, 1, 2]))
        }
        self.sends: list[Send] = []

    def send(self, command: DroneCommand) -> None:
        try:
            super().send(command)
        except RuntimeError:
            self.sends.append(Send(self.snapshots[-1], command, has_raised=True))
            raise
        self.sends.append(Send(self.snapshots[-1], command, has_raised=False))

    def _lose_values(self, tick_number: int, snapshot: Snapshot) -> Snapshot:
        if self._height_sticks_from_tick is not None and tick_number >= self._height_sticks_from_tick:
            snapshot = with_the_height_of(snapshot, self.snapshots[-1])
        if tick_number < self._quiet_from_tick:
            return snapshot
        last = self.snapshots[-1]
        ranges, last_ranges = snapshot.range_readings, last.range_readings
        for value in self._quiet_values:
            match value:
                case "status":
                    snapshot = replace(snapshot, drone_status=None if self._go_missing else last.drone_status)
                case "position":
                    snapshot = replace(snapshot, position_estimate=None if self._go_missing else last.position_estimate)
                case "uncertainty":
                    last_uncertainty = None if self._go_missing else last.velocity_uncertainty
                    snapshot = replace(snapshot, velocity_uncertainty=last_uncertainty)
                case _:
                    down = None if self._go_missing else last_ranges.down
                    snapshot = replace(snapshot, range_readings=replace(ranges, down=down))
        return snapshot

    def _break_sends(self, send_number: int, _command: DroneCommand) -> str | None:
        return self._broken_sends.get(send_number)


def with_the_height_of(snapshot: Snapshot, last: Snapshot) -> Snapshot:
    """`snapshot` with its own position estimate, but for the height, which is `last`'s."""
    estimate = snapshot.position_estimate
    if estimate is None or last.position_estimate is None:
        return snapshot
    stuck = replace(estimate.value, z=last.position_estimate.value.z)
    return replace(snapshot, position_estimate=replace(estimate, value=stuck))


def find_wrong_sends(sends: list[Send]) -> list[str]:
    """The climbs' and landings' commands that should never have gone out, by the snapshot of their own tick."""
    wrong: list[str] = []
    followed: DroneCommand = StopMotors()
    followed_since = 0.0
    for send in sends:
        if not isinstance(send.command, MOVING_COMMANDS):
            continue
        is_new = send.command != followed
        seconds_so_far = 0.0 if is_new else send.snapshot.time - followed_since
        if not may_go_out(send.command, followed, send.snapshot, seconds_so_far):
            wrong.append(f"{send.command} at {send.snapshot.time:.2f} s")
        # A send that raised may never have reached the drone, so a landing then starts its approach again.
        if is_new and not send.has_raised:
            followed = send.command
            followed_since = send.snapshot.time
    return wrong


def may_go_out(command: DroneCommand, followed: DroneCommand, snapshot: Snapshot, seconds_so_far: float) -> bool:
    """`followed`: the movement the drone follows when this one is sent, which may be the same. `seconds_so_far`: for
    how long, if it's the same."""
    tuning = TAKE_OFF_AND_LANDING_TUNING
    height = get_estimated_height(snapshot, READING_LIMITS)
    distance = get_fresh_down_distance(snapshot, READING_LIMITS)
    match command:
        case VelocitySetpoint(Vector3(0.0, 0.0, speed), 0.0) if speed > 0.0:
            is_below = height is not None and TAKE_OFF_HEIGHT - height > tuning.climb_braking_distance
            # No climb is planned for longer than one from the floor.
            longest_plan = (TAKE_OFF_HEIGHT - tuning.climb_braking_distance) / speed
            return is_below and seconds_so_far < longest_plan + tuning.steady_climb_backup_time
        case VelocitySetpoint(Vector3(0.0, 0.0, _), 0.0):
            if distance is None or distance.value <= tuning.final_descent_height:
                return False
            has_flow = has_fresh_flow(snapshot, READING_LIMITS, distance.value)
            return has_flow or seconds_so_far < tuning.landing_brake_time
        case VelocitySetpoint():
            return False
        case HighLevelMove() if command.duration <= 0.0:
            is_climbing = isinstance(followed, LevelSetpoint | VelocitySetpoint)
            is_close = height is not None and abs(command.position.z - height) <= tuning.climb_braking_distance
            return is_climbing and is_close
        case _:
            return True


@pytest.mark.parametrize("seed", range(300))
def test_random_flights_never_stop_the_motors_in_the_air(
    seed: int, sim_clock: SimClock, caplog: pytest.LogCaptureFixture
) -> None:
    """Each one ends, no setpoint stream misses two ticks in a row, and no climb or landing ever sends what it mustn't.
    The last-resort landing counts as an end. The seeds are fixed, so every run flies the same flights."""
    caplog.set_level("CRITICAL")
    random = Random(seed)
    drone = FlakyDrone(sim_clock, random)
    tick_step = connect(drone, OftenWrong(random, sense=random.choice([0.0, 0.5, 0.9, 0.97])))
    stop_request_at = random.randrange(40, 240)

    is_done = False
    errors: list[str] = []
    while not is_done and len(errors) < 2:  # a second loop flies on after one error, as in a program
        assert len(drone.snapshots) < GIVE_UP_AFTER_TICKS, "the flight never ends"
        if len(drone.snapshots) == stop_request_at:
            tick_step.request_stop()
        try:
            is_done = tick_step.run(sim_clock.now(), TICK_PERIOD)
        except (RuntimeError, TimeoutError) as error:
            tick_step.stop_after_error()
            errors.append(str(error))
        sim_clock.advance(TICK_PERIOD)
    tick_step.disconnect()

    assert not [error for error in errors if "The failsafe landing's" in error]  # no step of it is ever refused
    assert drone.stops_in_the_air == []
    assert find_wrong_sends(drone.sends) == []
    assert drone.longest_setpoint_pause < 2.5 * TICK_PERIOD
    is_down = not drone.mock.fake_drone.is_flying
    assert is_down or drone.mock.link_closure is LinkClosure.LAST_RESORT_LANDING
