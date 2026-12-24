"""Transcript tests: every cflib call the Crazyflie adapter makes, in order, for five scripted flights (ADR-0093).

Each flight runs the adapter against the shared fake cflib on a sim clock and compares its calls with a stored
transcript in `transcripts/`, one call per line, so a move that reorders or changes a send fails. A missing
transcript is written and its test fails: read it, then commit it. A stored one is never rewritten: delete
it to write it again, so the diff shows the change.
"""

# pyright: reportPrivateUsage=false
# pyright: reportMissingTypeStubs=false

import difflib
import inspect
import re
from collections.abc import Callable
from pathlib import Path
from typing import Protocol, cast
from unittest.mock import NonCallableMock

import pytest
from cflib.crazyflie.supervisor import BIT_IS_FLYING
from tests.default_tuning import TAKE_OFF_AND_LANDING_TUNING, crazyflie_adapter_with_defaults
from tests.fake_cflib import FakeCflib, StreamingSimClock

from crazyflie_behavior.drone.crazyflie.adapter import CrazyflieAdapter
from crazyflie_behavior.drone.crazyflie.conversions import OUT_OF_RANGE_THRESHOLD_MM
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
FLYING = float(1 << BIT_IS_FLYING)
"""The status flags of a drone that reports flying."""
TRANSCRIPT_NAMES = [
    (re.compile(r"^SyncCrazyflie\(\)\.cf(?=\.|$)"), "Crazyflie()"),
    (re.compile(r"^SyncCrazyflie\(\)\.(?=log_block_)"), ""),
]
"""How the transcripts name the fake's mocks. cflib's SyncCrazyflie keeps the Crazyflie it's given as `.cf`, so
`Crazyflie()` and `SyncCrazyflie().cf` are two names of one object; the fake keeps its log blocks on the
SyncCrazyflie, and the transcripts name them on their own."""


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
            "supervisor.info": FLYING if self.is_flying else 0.0,
            "range.zrange": height * 1000.0 if self.has_down_range else float(OUT_OF_RANGE_THRESHOLD_MM),
        }
        for sample in self._cflib.samples.values():
            for variable in sample.keys() & flight_values.keys():
                sample[variable] = flight_values[variable]
        self._cflib.timestamp_ms = round(self._clock.now() * 1000.0)


class ScriptedFlight:
    """A sim clock, the fake drone and the fake cflib, wired together."""

    def __init__(self, cflib: FakeCflib) -> None:
        self.cflib = cflib
        self.cflib.parameters["deck.bcBuzzer"] = "1"
        self.clock = StreamingSimClock(cflib, start=10.0)
        self.drone = FakeDrone(cflib, self.clock)


@pytest.fixture
def flight(fake_cflib: FakeCflib) -> ScriptedFlight:
    return ScriptedFlight(fake_cflib)


class _Packet(Protocol):
    port: int
    channel: int
    data: bytes


def transcript_name(name: str) -> str:
    for pattern, replacement in TRANSCRIPT_NAMES:
        name = pattern.sub(replacement, name)
    return name


def describe(value: object) -> str:
    """An argument as transcript text, with nothing in it that changes from run to run."""
    if isinstance(value, NonCallableMock):
        # Its name, never its id. str() on a mock would itself be recorded as a call.
        return transcript_name(value._extract_mock_name().removeprefix("cflib."))
    if inspect.ismethod(value):
        return value.__name__  # a callback the adapter hands cflib
    if type(value).__name__ == "CRTPPacket":
        packet = cast(_Packet, value)
        return f"CRTPPacket(port={packet.port}, channel={packet.channel}, data={bytes(packet.data).hex()})"
    if value is None or isinstance(value, bool | int | float | str):
        return repr(value)  # floats in full, so an arithmetic change shows
    raise TypeError(f"No stable transcript text for a {type(value).__name__}")


def describe_call(name: str, args: tuple[object, ...], kwargs: dict[str, object]) -> str:
    arguments = [describe(value) for value in args] + [f"{key}={describe(value)}" for key, value in kwargs.items()]
    return f"{transcript_name(name)}({', '.join(arguments)})"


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


def tick(adapter: CrazyflieAdapter, flight: ScriptedFlight) -> None:
    """One tick's calls into the adapter, in the tick step's order: the snapshot, then the take-off and landing
    update."""
    flight.clock.sleep_until(flight.clock.now() + TICK)
    adapter.update_take_off_and_landing(adapter.take_snapshot(TICK))


def fly_until(adapter: CrazyflieAdapter, flight: ScriptedFlight, is_done: Callable[[], bool]) -> None:
    deadline = flight.clock.now() + FLIGHT_TIME_LIMIT
    while not is_done():
        assert flight.clock.now() < deadline, "The scripted flight never got there."
        tick(adapter, flight)


def take_off(adapter: CrazyflieAdapter, flight: ScriptedFlight) -> None:
    adapter.take_off(TAKE_OFF_HEIGHT)
    flight.drone.is_flying = True
    flight.drone.move(TAKE_OFF_HEIGHT, TAKE_OFF_AND_LANDING_TUNING.initial_climb_speed)


def take_off_and_hover(adapter: CrazyflieAdapter, flight: ScriptedFlight) -> None:
    """Take off once the take-off block's run that starts at connect is over, climb to the take-off height, then
    hover."""
    tick(adapter, flight)
    fly_until(adapter, flight, lambda: not flight.cflib.is_running("take_off"))
    take_off(adapter, flight)
    fly_until(
        adapter, flight, lambda: flight.drone.height() >= TAKE_OFF_HEIGHT and not flight.cflib.is_running("take_off")
    )
    adapter.hover()
    tick(adapter, flight)


def land_and_wait_for_the_motor_stop(adapter: CrazyflieAdapter, flight: ScriptedFlight) -> None:
    adapter.land()
    flight.drone.move(0.0, TAKE_OFF_AND_LANDING_TUNING.final_descent_speed)
    fly_until(adapter, flight, lambda: not flight.drone.is_flying)


def test_a_take_off_to_touchdown_sends_what_its_transcript_says(flight: ScriptedFlight) -> None:
    # The take-off log is on, so the take-off block's runs from connect and from the take-off are in it (ADR-0065).
    adapter = crazyflie_adapter_with_defaults(flight.clock, is_take_off_log_enabled=True)
    adapter.connect()
    take_off_and_hover(adapter, flight)
    land_and_wait_for_the_motor_stop(adapter, flight)
    adapter.disconnect()
    check_transcript(flight, "take_off_to_touchdown")


def test_a_landing_during_the_initial_climb_sends_what_its_transcript_says(flight: ScriptedFlight) -> None:
    adapter = crazyflie_adapter_with_defaults(flight.clock)
    adapter.connect()
    tick(adapter, flight)
    take_off(adapter, flight)
    # Half the final descent height: still in the initial climb, above the touchdown range.
    fly_until(adapter, flight, lambda: flight.drone.height() >= TAKE_OFF_AND_LANDING_TUNING.final_descent_height / 2)
    land_and_wait_for_the_motor_stop(adapter, flight)
    adapter.disconnect()
    check_transcript(flight, "landing_during_the_initial_climb")


def test_a_landing_with_no_usable_down_range_sends_what_its_transcript_says(flight: ScriptedFlight) -> None:
    adapter = crazyflie_adapter_with_defaults(flight.clock)
    adapter.connect()
    take_off_and_hover(adapter, flight)
    flight.drone.has_down_range = False
    tick(adapter, flight)
    land_and_wait_for_the_motor_stop(adapter, flight)  # at the final descent's time limit
    adapter.disconnect()
    check_transcript(flight, "landing_with_no_usable_down_range")


def test_a_take_over_then_a_landing_sends_what_its_transcript_says(flight: ScriptedFlight) -> None:
    flight.drone.place(TAKE_OVER_HEIGHT)
    flight.drone.is_flying = True
    adapter = crazyflie_adapter_with_defaults(flight.clock, take_over_flight=True)
    adapter.connect()
    tick(adapter, flight)
    land_and_wait_for_the_motor_stop(adapter, flight)
    adapter.disconnect()
    check_transcript(flight, "take_over_then_landing")


def test_a_disconnect_while_flying_lands_then_sends_what_its_transcript_says(flight: ScriptedFlight) -> None:
    adapter = crazyflie_adapter_with_defaults(flight.clock)
    adapter.connect()
    take_off_and_hover(adapter, flight)
    # It follows the landing that disconnect() sends.
    flight.drone.move(0.0, TAKE_OFF_AND_LANDING_TUNING.final_descent_speed)
    adapter.disconnect()
    check_transcript(flight, "disconnect_while_flying")
