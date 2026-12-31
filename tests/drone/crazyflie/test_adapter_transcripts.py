"""Transcript tests: every cflib call the Crazyflie adapter makes, in order, for five scripted flights (ADR-0093).

Each flight ticks the tick step, with the adapter on the shared fake cflib and a sim clock, and compares the calls with
a stored transcript in `transcripts/`, one call per line, so a change that reorders or changes a send fails. A missing
transcript is written and its test fails: read it, then commit it. A stored one is never rewritten: delete
it to write it again, so the diff shows the change.
"""

# pyright: reportMissingTypeStubs=false

import difflib
from collections.abc import Callable
from pathlib import Path

import pytest
from cflib.crazyflie.supervisor import BIT_IS_ARMED, BIT_IS_FLYING
from tests.command_examples import HOVER
from tests.default_tuning import (
    DECISION_TUNING,
    TAKE_OFF_AND_LANDING_TUNING,
    TICK_TUNING,
    crazyflie_adapter_with_defaults,
)
from tests.drone.crazyflie.adapter_test_helpers import describe_call
from tests.fake_cflib import FakeCflib, StreamingSimClock

from crazyflie_behavior.behaviors.behavior import Behavior, BehaviorStatus, Decision
from crazyflie_behavior.behaviors.landing import land
from crazyflie_behavior.behaviors.take_off import take_off
from crazyflie_behavior.drone.crazyflie.conversions import OUT_OF_RANGE_THRESHOLD_MM
from crazyflie_behavior.flight_state import Cruise, PhaseEndReason
from crazyflie_behavior.loop.tick_step import BehaviorTickStep
from crazyflie_behavior.safety.requests import MovementRequest, Refusal
from crazyflie_behavior.safety.tick_context import TickContext
from crazyflie_behavior.timing.clock import SimClock
from crazyflie_behavior.timing.tick_rate import TICK_RATE

TRANSCRIPTS = Path(__file__).parent / "transcripts"
TICK = 1.0 / TICK_RATE
"""Seconds: one tick period."""
TAKE_OFF_HEIGHT = 0.5
"""Meters: the scripted take-offs' target."""
TAKE_OVER_HEIGHT = 0.6
"""Meters: where the taken-over drone is flying when the link opens."""
FLIGHT_TIME_LIMIT = 60.0
"""Seconds a scripted flight may tick while waiting for something, before its test fails."""
ARMED = float(1 << BIT_IS_ARMED)
FLYING = float(1 << BIT_IS_ARMED | 1 << BIT_IS_FLYING)
"""The status flags of a drone that reports flying."""


class FakeDrone:
    """The fake drone's flight as the script sets it: its height moves at a set speed toward a set height. It writes
    the fake cflib's samples, and their timestamp on its clock, just before each packet."""

    def __init__(self, cflib: FakeCflib, clock: SimClock) -> None:
        self._cflib = cflib
        self._clock = clock
        self._start_height = 0.0
        self._target_height = 0.0
        self._speed = 0.0
        self._moving_since = clock.now()
        self.is_flying = False
        """What its status reports. The motor stop clears it."""
        self.has_down_range = True
        """False: the down range reads out of range."""
        cflib.before_each_packet = self.write_samples
        cflib.link.cf.high_level_commander.stop.side_effect = self.stop_motors

    def height(self) -> float:
        travelled = self._speed * (self._clock.now() - self._moving_since)
        if self._target_height >= self._start_height:
            return min(self._target_height, self._start_height + travelled)
        return max(self._target_height, self._start_height - travelled)

    def move(self, target_height: float, speed: float) -> None:
        """From now on, at `speed` m/s toward `target_height`."""
        self._start_height = self.height()
        self._target_height = target_height
        self._speed = speed
        self._moving_since = self._clock.now()

    def place(self, height: float) -> None:
        """Put it at `height`, still."""
        self._start_height = height
        self._target_height = height
        self._speed = 0.0

    def stop_motors(self, *_: object) -> None:
        self.is_flying = False

    def write_samples(self) -> None:
        """The values that follow the flight, now, in every block's sample that has them."""
        height = self.height()
        flight_values = {
            "stateEstimate.z": height,
            "supervisor.info": FLYING if self.is_flying else ARMED,
            "range.zrange": height * 1000.0 if self.has_down_range else float(OUT_OF_RANGE_THRESHOLD_MM),
        }
        for sample in self._cflib.samples.values():
            for variable in sample.keys() & flight_values.keys():
                sample[variable] = flight_values[variable]
        self._cflib.timestamp_ms = round(self._clock.now() * 1000.0)


type Step = Callable[[TickContext], MovementRequest | PhaseEndReason | None]


def wait(_tick: TickContext) -> None:
    return None


class Pilot(Behavior[None]):
    """Asks for what the script sets, on every tick. It never arms the drone: the fake one says it's armed all along."""

    start_state = None

    def __init__(self) -> None:
        self.step: Step = wait
        self.is_cruising = False

    def decide(self, state: None, tick: TickContext, refusals: tuple[Refusal, ...]) -> Decision[None]:
        assert refusals == ()
        self.is_cruising = isinstance(tick.flight_state.phase, Cruise)
        movement = self.step(tick)
        assert not isinstance(movement, PhaseEndReason)
        return Decision(BehaviorStatus.RUNNING, state, movement)


class ScriptedFlight:
    """A sim clock, the fake drone, the fake cflib and a tick step with its pilot, wired together."""

    def __init__(self, cflib: FakeCflib) -> None:
        self.cflib = cflib
        self.cflib.parameters["deck.bcBuzzer"] = "1"
        self.clock = StreamingSimClock(cflib, start=10.0)
        self.drone = FakeDrone(cflib, self.clock)
        self.pilot = Pilot()

    def connect(self, *, take_over_flight: bool = False, is_take_off_log_enabled: bool = False) -> None:
        adapter = crazyflie_adapter_with_defaults(
            self.clock, take_over_flight=take_over_flight, is_take_off_log_enabled=is_take_off_log_enabled
        )
        self.tick_step = BehaviorTickStep(adapter.make_interface(), self.pilot, DECISION_TUNING, TICK_TUNING)
        self.tick_step.connect()

    def tick(self) -> None:
        self.clock.sleep_until(self.clock.now() + TICK)
        self.tick_step.run(self.clock.now(), TICK)

    def tick_until(self, is_done: Callable[[], bool]) -> None:
        deadline = self.clock.now() + FLIGHT_TIME_LIMIT
        while not is_done():
            assert self.clock.now() < deadline, "The scripted flight never got there."
            self.tick()

    def take_off(self) -> None:
        self.pilot.step = lambda tick: take_off(tick, TAKE_OFF_HEIGHT)
        self.tick()
        self.drone.is_flying = True
        self.drone.move(TAKE_OFF_HEIGHT, TAKE_OFF_AND_LANDING_TUNING.initial_climb_speed)

    def take_off_and_hover(self) -> None:
        """Take off once the take-off block's run that starts at connect is over, climb to the take-off height, then
        hover."""
        self.tick()
        self.tick_until(lambda: not self.cflib.is_running("take_off"))
        self.take_off()
        self.tick_until(lambda: self.pilot.is_cruising and not self.cflib.is_running("take_off"))
        self.pilot.step = lambda _tick: HOVER
        self.tick()
        self.pilot.step = wait

    def land_and_wait_for_the_motor_stop(self) -> None:
        """The tick that starts the landing, then the drone follows it down."""
        self.pilot.step = land
        self.tick()
        self.follow_the_landing_down()

    def follow_the_landing_down(self) -> None:
        self.drone.move(0.0, TAKE_OFF_AND_LANDING_TUNING.final_descent_speed)
        self.tick_until(lambda: not self.drone.is_flying)


@pytest.fixture
def flight(fake_cflib: FakeCflib) -> ScriptedFlight:
    return ScriptedFlight(fake_cflib)


def check_transcript(flight: ScriptedFlight, transcript_name: str) -> None:
    """Compare every cflib call so far with the stored transcript, or write a missing one and fail."""
    calls = [describe_call(name, args, kwargs) for name, args, kwargs in list(flight.cflib.root.mock_calls)]
    path = TRANSCRIPTS / f"{transcript_name}.txt"
    if not path.exists():
        path.parent.mkdir(exist_ok=True)
        path.write_text("\n".join(calls) + "\n", encoding="utf-8", newline="\n")
        pytest.fail(f"Wrote the missing transcript {path.name}: read it, then commit it.")
    stored = path.read_text(encoding="utf-8").splitlines()
    if calls != stored:
        difference = "\n".join(difflib.unified_diff(stored, calls, "stored", "flown", lineterm=""))
        pytest.fail(f"The cflib calls differ from {path.name}:\n{difference}")


def test_a_take_off_to_touchdown_sends_what_its_transcript_says(flight: ScriptedFlight) -> None:
    # The take-off log is on, so the take-off block's runs from connect and from the take-off are in it (ADR-0065).
    flight.connect(is_take_off_log_enabled=True)
    flight.take_off_and_hover()
    flight.land_and_wait_for_the_motor_stop()
    flight.tick_step.disconnect()
    check_transcript(flight, "take_off_to_touchdown")


def test_a_landing_during_the_initial_climb_sends_what_its_transcript_says(flight: ScriptedFlight) -> None:
    flight.connect()
    flight.tick()
    flight.take_off()
    # Half the final descent height: still in the initial climb, above the touchdown range.
    half = TAKE_OFF_AND_LANDING_TUNING.final_descent_height / 2
    climb = flight.pilot.step
    flight.pilot.step = lambda tick: land(tick) if flight.drone.height() >= half else climb(tick)
    flight.tick_until(lambda: flight.drone.height() >= half)
    flight.follow_the_landing_down()
    flight.tick_step.disconnect()
    check_transcript(flight, "landing_during_the_initial_climb")


def test_a_landing_with_no_usable_down_range_sends_what_its_transcript_says(flight: ScriptedFlight) -> None:
    flight.connect()
    flight.take_off_and_hover()
    flight.drone.has_down_range = False
    flight.tick()
    flight.land_and_wait_for_the_motor_stop()  # at the final descent's time limit
    flight.tick_step.disconnect()
    check_transcript(flight, "landing_with_no_usable_down_range")


def test_a_take_over_then_a_landing_sends_what_its_transcript_says(flight: ScriptedFlight) -> None:
    flight.drone.place(TAKE_OVER_HEIGHT)
    flight.drone.is_flying = True
    flight.connect(take_over_flight=True)
    flight.tick()
    flight.land_and_wait_for_the_motor_stop()
    flight.tick_step.disconnect()
    check_transcript(flight, "take_over_then_landing")


def test_an_error_while_flying_lands_then_sends_what_its_transcript_says(flight: ScriptedFlight) -> None:
    def break_down(_tick: TickContext) -> None:
        raise RuntimeError("a bug in a behavior")

    flight.connect()
    flight.take_off_and_hover()
    flight.pilot.step = break_down
    with pytest.raises(RuntimeError, match="a bug in a behavior"):
        flight.tick()
    flight.tick_step.stop_after_error()
    flight.land_and_wait_for_the_motor_stop()  # the failsafe landing: the pilot never runs again
    flight.tick_step.disconnect()
    check_transcript(flight, "disconnect_while_flying")
