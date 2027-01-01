"""Random flights on the mock adapter: a behavior that often asks for the wrong thing, values that go quiet and sends
that raise. Whatever the mix, the drone comes down with its motors running."""

from dataclasses import dataclass, replace
from random import Random
from typing import cast

import pytest
from tests.command_examples import REQUEST_EXAMPLES, make_take_off
from tests.loop.flight_test_helpers import TICK_PERIOD, WatchedDrone, connect
from tests.type_alias_helpers import classes_in

from crazyflie_behavior.behaviors.behavior import Behavior, BehaviorStatus, Decision
from crazyflie_behavior.behaviors.landing import get_next_landing_request
from crazyflie_behavior.behaviors.take_off import Climbing, get_climb_progress
from crazyflie_behavior.drone.connection_helpers import LinkClosure
from crazyflie_behavior.drone_commands import DroneCommand
from crazyflie_behavior.flight_state import is_landing
from crazyflie_behavior.safety.requests import (
    ArmRequest,
    MovementRequest,
    Refusal,
)
from crazyflie_behavior.safety.tick_context import TickContext
from crazyflie_behavior.snapshot import Snapshot
from crazyflie_behavior.timing.clock import SimClock

GIVE_UP_AFTER_TICKS = 1500
"""75 s: a landing that never ends is an error 60 s after the flight end."""
MOVEMENTS = [
    cast(MovementRequest, REQUEST_EXAMPLES[request_type])
    for request_type in sorted(classes_in(MovementRequest), key=lambda request_type: request_type.__name__)
]


@dataclass(frozen=True, slots=True)
class OftenWrong(Behavior[None]):
    """Takes off to 0.5 m and lands, but on many ticks it asks for any movement at all."""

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
        return ArmRequest() if status is None or not status.value.is_armed else make_take_off(0.5)
    if is_landing(flight_state):
        return get_next_landing_request(tick)
    progress = get_climb_progress(tick, 0.5, height_tolerance=0.0)
    return progress.request if isinstance(progress, Climbing) else None


class FlakyDrone(WatchedDrone):
    """From a random tick on, up to three of its values stay at their last reading or go missing, and up to two of its
    sends raise. Its values never go wrong: a down range that reads falsely low can stop the motors in the air."""

    def __init__(self, clock: SimClock, random: Random) -> None:
        super().__init__(clock, change_snapshot=self._lose_values, breaks_on=self._break_sends)
        self._quiet_from_tick = random.randrange(3, 160)
        self._quiet_values = random.sample(["status", "position", "uncertainty", "down range"], random.randrange(4))
        self._go_missing = random.random() < 0.5
        self._broken_sends = {
            random.randrange(1, 90): random.choice(["before", "after"]) for _ in range(random.choice([0, 0, 1, 2]))
        }

    def _lose_values(self, tick_number: int, snapshot: Snapshot) -> Snapshot:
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


@pytest.mark.parametrize("seed", range(300))
def test_random_flights_never_stop_the_motors_in_the_air(
    seed: int, sim_clock: SimClock, caplog: pytest.LogCaptureFixture
) -> None:
    """Each one ends, with the setpoint stream never a tick late. The last-resort landing counts as an end. The seeds
    are fixed, so every run flies the same flights."""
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
    assert drone.longest_setpoint_pause < 2.5 * TICK_PERIOD
    is_down = not drone.mock.fake_drone.is_flying
    assert is_down or drone.mock.link_closure is LinkClosure.LAST_RESORT_LANDING
