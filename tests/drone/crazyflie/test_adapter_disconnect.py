"""How the Crazyflie adapter closes its link: the last-resort landing (ADR-0084), the wait after a motor stop
(ADR-0058), the buzzer's silence (ADR-0085) and a lost link. Against the shared fake cflib (`tests/fake_cflib.py`)."""

import logging
import math
from collections.abc import Callable
from dataclasses import replace
from unittest.mock import call

import pytest
from tests.default_tuning import (
    LINK_TUNING,
    READING_LIMITS,
    TAKE_OFF_AND_LANDING_TUNING,
    crazyflie_adapter_with_defaults,
)
from tests.drone.crazyflie.adapter_test_helpers import FLYING, ON_THE_FLOOR, send_state, status_flags
from tests.fake_cflib import FakeCflib, StreamingSimClock
from tests.limit_test_helpers import limit_cases_in_seconds

from crazyflie_behavior.drone.crazyflie import adapter as adapter_module
from crazyflie_behavior.drone.crazyflie.adapter import CrazyflieAdapter
from crazyflie_behavior.drone.crazyflie.time_limit import WAIT_SLICE
from crazyflie_behavior.drone_commands import Chirp, LevelSetpoint, StartTakeOff
from crazyflie_behavior.flight_state import FlightState, end_flight_with_motor_stop, start_flight
from crazyflie_behavior.snapshot import DroneStatus
from crazyflie_behavior.take_off_and_landing_tuning import TakeOffAndLandingTuning

START = 10.0
TICK = 0.05
LAST_RESORT_LANDING_DURATION = (
    TAKE_OFF_AND_LANDING_TUNING.height_if_unknown / TAKE_OFF_AND_LANDING_TUNING.last_resort_landing_speed
)
"""Seconds: the last-resort landing's fixed time (ADR-0084)."""
NO_WAIT_AFTER_THE_SILENCE = replace(LINK_TUNING, wait_after_silence=0.0)
"""No wait after the silence (ADR-0085), so the wait for not flying starts when `disconnect()` does."""

NEVER_FLEW = FlightState()
FLIGHT_STARTED = start_flight(NEVER_FLEW, START)
MOTORS_STOPPED = end_flight_with_motor_stop(FLIGHT_STARTED, START)


@pytest.fixture
def clock(fake_cflib: FakeCflib) -> StreamingSimClock:
    return StreamingSimClock(fake_cflib, start=START)


@pytest.fixture
def adapter(clock: StreamingSimClock, fake_cflib: FakeCflib) -> CrazyflieAdapter:
    """Connected, with no wait after the silence. The calls a test checks start here."""
    adapter = crazyflie_adapter_with_defaults(clock, link_tuning=NO_WAIT_AFTER_THE_SILENCE)
    adapter.connect()
    fake_cflib.mark_calls()
    return adapter


def note_the_time[**P](clock: StreamingSimClock, times: list[float]) -> Callable[P, None]:
    """A side effect that notes when it's called."""

    def note(*_args: P.args, **_kwargs: P.kwargs) -> None:
        times.append(clock.now())

    return note


def link_close_times(clock: StreamingSimClock, fake_cflib: FakeCflib) -> list[float]:
    """When cflib's own close is called, which sends a zero-thrust setpoint. It fills up as the test runs."""
    closed_at: list[float] = []
    fake_cflib.link.close_link.side_effect = note_the_time(clock, closed_at)
    return closed_at


# --- Never a zero-thrust setpoint in the air (ADR-0038) ---------------------------------


def test_a_failed_connect_or_a_started_flight_never_gets_a_zero_thrust_setpoint(
    clock: StreamingSimClock, fake_cflib: FakeCflib
) -> None:
    """cflib's own close sends one, which would drop a flying drone. Both close only the radio link. The second connect
    fails before it finds out whether the drone flies: that the first one saw it on the floor says nothing now."""
    adapter = crazyflie_adapter_with_defaults(clock)
    adapter.connect()
    fake_cflib.mark_calls()
    adapter.disconnect(FLIGHT_STARTED)
    after_a_started_flight = fake_cflib.call_names_since_mark()

    fake_cflib.link.cf.link = fake_cflib.radio_link
    fake_cflib.parameters["deck.bcFlow2"] = "0"
    fake_cflib.mark_calls()
    with pytest.raises(RuntimeError, match="Flow deck not detected"):
        adapter.connect()
    adapter.disconnect(None)
    after_a_failed_connect = fake_cflib.call_names_since_mark()

    for calls in (after_a_failed_connect, after_a_started_flight):
        assert calls.count("cf.link.close") == 1
        assert "close_link" not in calls
        assert "cf.commander.send_setpoint" not in calls


@pytest.mark.parametrize("take_over_flight", [False, True], ids=["on the floor", "taken over"])
def test_a_disconnect_right_after_connect_without_its_flight_state_closes_by_what_connect_saw(
    take_over_flight: bool, clock: StreamingSimClock, fake_cflib: FakeCflib
) -> None:
    """The interrupt signal can come after connect() returns and before the tick step keeps the flight state."""
    adapter = crazyflie_adapter_with_defaults(clock, take_over_flight=take_over_flight)
    adapter.connect()
    fake_cflib.mark_calls()

    adapter.disconnect(None)

    calls = fake_cflib.call_names_since_mark()
    assert ("close_link" in calls) == (not take_over_flight)
    assert ("cf.link.close" in calls) == take_over_flight


# --- The last-resort landing (ADR-0084) -------------------------------------------------


def test_the_last_resort_landing_is_the_firmwares_land_then_the_release_with_the_link_open_until_its_down(
    adapter: CrazyflieAdapter, clock: StreamingSimClock, fake_cflib: FakeCflib
) -> None:
    land_times: list[float] = []
    close_times: list[float] = []
    fake_cflib.link.cf.high_level_commander.land.side_effect = note_the_time(clock, land_times)
    fake_cflib.radio_link.close.side_effect = note_the_time(clock, close_times)

    adapter.disconnect(FLIGHT_STARTED)

    assert fake_cflib.calls_since_mark("cf.high_level_commander.land") == [call(0.0, LAST_RESORT_LANDING_DURATION)]
    calls = fake_cflib.call_names_since_mark()
    # Released before the land, the firmware's motors-off setpoint would get through first.
    assert calls[:2] == ["cf.high_level_commander.land", "cf.commander.send_notify_setpoint_stop"]
    assert close_times == [pytest.approx(land_times[0] + LAST_RESORT_LANDING_DURATION)]
    assert fake_cflib.calls_since_mark("cf.param.set_value") == []  # no silence: nothing may hold the landing up


def test_the_last_resort_landing_takes_its_fixed_time_from_its_own_speed(
    clock: StreamingSimClock, fake_cflib: FakeCflib
) -> None:
    speed = 0.11  # unlike every other speed in the group (ADR-0099)
    tuning = TakeOffAndLandingTuning(last_resort_landing_speed=speed)
    adapter = crazyflie_adapter_with_defaults(clock, take_off_and_landing_tuning=tuning)
    adapter.connect()

    adapter.disconnect(FLIGHT_STARTED)

    assert fake_cflib.calls_since_mark("cf.high_level_commander.land") == [
        call(0.0, pytest.approx(tuning.height_if_unknown / speed))
    ]


def test_an_error_in_the_last_resort_is_logged_not_raised_and_the_radio_link_still_closes(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture
) -> None:
    fake_cflib.link.cf.high_level_commander.land.side_effect = OSError("made-up error in the last resort")

    adapter.disconnect(FLIGHT_STARTED)

    assert "The last-resort landing wasn't sent" in caplog.text
    # Released alone, the firmware's motors-off setpoint would get through.
    assert fake_cflib.calls_since_mark("cf.commander.send_notify_setpoint_stop") == []
    assert len(fake_cflib.calls_since_mark("cf.link.close")) == 1
    assert fake_cflib.calls_since_mark("close_link") == []


def test_a_release_that_raises_in_the_last_resort_is_logged_and_the_link_stays_open_for_the_land(
    adapter: CrazyflieAdapter, clock: StreamingSimClock, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture
) -> None:
    close_times: list[float] = []
    fake_cflib.link.cf.commander.send_notify_setpoint_stop.side_effect = OSError("made-up error in the release")
    fake_cflib.radio_link.close.side_effect = note_the_time(clock, close_times)
    started_at = clock.now()

    adapter.disconnect(FLIGHT_STARTED)

    assert "The last-resort landing was sent, but the setpoint priority wasn't released" in caplog.text
    assert "The last-resort landing wasn't sent" not in caplog.text
    assert close_times == [pytest.approx(started_at + LAST_RESORT_LANDING_DURATION)]  # the land isn't cut off


def test_the_radio_link_closes_after_the_last_resort_even_if_a_log_block_cant_stop(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib
) -> None:
    fake_cflib.link.log_block_state.stop.side_effect = OSError("made-up error stopping a log block")

    with pytest.raises(OSError, match="made-up error stopping a log block"):
        adapter.disconnect(FLIGHT_STARTED)

    assert len(fake_cflib.calls_since_mark("cf.link.close")) == 1


def test_an_error_while_closing_after_a_motor_stop_gets_no_last_resort(
    clock: StreamingSimClock, fake_cflib: FakeCflib
) -> None:
    adapter = crazyflie_adapter_with_defaults(clock, is_take_off_log_enabled=True)
    adapter.connect()
    adapter.take_snapshot(0.0)
    adapter.send(StartTakeOff(0.4))
    fake_cflib.link.log_block_take_off.stop.side_effect = OSError("made-up error stopping the take-off block")

    with pytest.raises(OSError, match="made-up error stopping the take-off block"):
        adapter.disconnect(MOTORS_STOPPED)

    assert fake_cflib.calls_since_mark("cf.high_level_commander.land") == []


# --- Closing the link after a motor stop (ADR-0058) -------------------------------------


def stream_status_while_waiting(
    fake_cflib: FakeCflib, clock: StreamingSimClock, *, after: float, status: DroneStatus
) -> None:
    """From now on, every packet carries a status: flying, then `status` from `after` seconds on. The drone streams
    after every wait."""
    changes_at = clock.now() + after

    def write_the_status() -> None:
        fake_cflib.samples["state"]["supervisor.info"] = status_flags(FLYING if clock.now() < changes_at else status)

    fake_cflib.before_each_packet = write_the_status
    fake_cflib.stream_samples()


def test_after_a_motor_stop_the_link_closes_once_the_drone_reports_not_flying(
    adapter: CrazyflieAdapter, clock: StreamingSimClock, fake_cflib: FakeCflib
) -> None:
    """cflib's close sends a zero-thrust setpoint, which locks a drone that still counts as flying."""
    stopped_at = clock.now()
    stream_status_while_waiting(fake_cflib, clock, after=2.0, status=ON_THE_FLOOR)
    closed_at = link_close_times(clock, fake_cflib)

    adapter.disconnect(MOTORS_STOPPED)

    assert closed_at == [pytest.approx(stopped_at + 2.0, abs=WAIT_SLICE)]


def test_the_wait_for_not_flying_ends_at_its_time_limit_with_a_warning(
    adapter: CrazyflieAdapter, clock: StreamingSimClock, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture
) -> None:
    stopped_at = clock.now()
    stream_status_while_waiting(fake_cflib, clock, after=math.inf, status=ON_THE_FLOOR)
    closed_at = link_close_times(clock, fake_cflib)

    adapter.disconnect(MOTORS_STOPPED)

    assert closed_at == [pytest.approx(stopped_at + LINK_TUNING.not_flying_time_limit)]
    assert "didn't report not flying" in caplog.text


@pytest.mark.parametrize(("status_age", "is_stale"), limit_cases_in_seconds(READING_LIMITS.stale_after))
def test_a_not_flying_status_ends_the_wait_until_its_age_limit(
    adapter: CrazyflieAdapter, clock: StreamingSimClock, fake_cflib: FakeCflib, status_age: float, is_stale: bool
) -> None:
    """Sent once, never refreshed: the link may have gone quiet. Once it's stale, the wait runs to its time limit."""
    send_state(fake_cflib, status=ON_THE_FLOOR)
    fake_cflib.muted_blocks.add("state")
    clock.advance(status_age)
    closed_at = link_close_times(clock, fake_cflib)
    started_at = clock.now()

    adapter.disconnect(MOTORS_STOPPED)

    assert closed_at == [pytest.approx(started_at + LINK_TUNING.not_flying_time_limit) if is_stale else started_at]


def test_a_locked_drone_is_reported_before_the_link_closes(
    adapter: CrazyflieAdapter, clock: StreamingSimClock, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture
) -> None:
    locked = replace(ON_THE_FLOOR, is_armed=False, is_locked=True)
    stream_status_while_waiting(fake_cflib, clock, after=2.0, status=locked)

    adapter.disconnect(MOTORS_STOPPED)

    assert "The drone reports it's locked" in caplog.text
    assert len(fake_cflib.calls_since_mark("close_link")) == 1


def test_without_a_motor_stop_the_link_closes_at_once(
    adapter: CrazyflieAdapter, clock: StreamingSimClock, fake_cflib: FakeCflib
) -> None:
    """Never flown, and no fresh status: a wait for not flying would run out its whole time limit."""
    fake_cflib.muted_blocks.add("state")
    clock.advance(READING_LIMITS.stale_after + TICK)
    closed_at = link_close_times(clock, fake_cflib)
    started_at = clock.now()

    adapter.disconnect(NEVER_FLEW)

    assert closed_at == [started_at]


# --- The buzzer's silence (ADR-0083, ADR-0085) ------------------------------------------


def test_the_link_stays_open_for_the_wait_after_the_silence_with_no_warning(
    clock: StreamingSimClock, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture
) -> None:
    adapter = crazyflie_adapter_with_defaults(clock)
    adapter.connect()
    fake_cflib.mark_calls()
    fake_cflib.reports_written_values = False  # the drone never answers a write, and nothing waits for an answer
    closed_at = link_close_times(clock, fake_cflib)
    started_at = clock.now()
    caplog.clear()  # connect()'s own log lines

    adapter.disconnect(NEVER_FLEW)

    assert fake_cflib.calls_since_mark("cf.param.set_value") == [call("sound.effect", 0)]
    assert closed_at == [pytest.approx(started_at + LINK_TUNING.wait_after_silence)]
    assert caplog.messages == []


def test_a_drone_without_the_buzzers_parameter_gets_a_warning_and_no_wait(
    clock: StreamingSimClock, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture
) -> None:
    adapter = crazyflie_adapter_with_defaults(clock)
    adapter.connect()
    # cflib's error (facts register)
    fake_cflib.link.cf.param.set_value.side_effect = KeyError("sound.effect not in param TOC")
    closed_at = link_close_times(clock, fake_cflib)
    started_at = clock.now()
    caplog.clear()  # connect()'s own log lines

    adapter.disconnect(NEVER_FLEW)

    assert closed_at == [started_at]
    assert caplog.messages == ["Buzzer not silenced: the drone has no sound.effect parameter."]


# --- A lost link (ADR-0084, ADR-0086) -------------------------------------------------

LOST_LINK = "The radio link to the drone was lost: Too many packets lost"
HANDED_TO_CFLIB = (
    "cf.high_level_commander.",
    "cf.commander.",
    "cf.supervisor.",
    "cf.param.set_value",
    "cf.send_packet",
)
"""The calls that hand cflib a command, a packet or a parameter write."""


def commands_sent(fake_cflib: FakeCflib) -> list[str]:
    return [name for name in fake_cflib.call_names_since_mark() if name.startswith(HANDED_TO_CFLIB)]


def test_after_a_lost_link_the_next_snapshot_raises_and_a_started_flight_is_left_flying(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture
) -> None:
    """The rest of the tick's commands never raise: cflib drops them. The tick's error is on its way, so disconnecting
    raises no second one."""
    fake_cflib.lose_the_link()
    adapter.send(LevelSetpoint(0.4))
    adapter.send(Chirp())
    with pytest.raises(ConnectionError, match=LOST_LINK):
        adapter.take_snapshot(TICK)
    fake_cflib.mark_calls()

    adapter.disconnect(FLIGHT_STARTED)

    assert commands_sent(fake_cflib) == []
    assert fake_cflib.calls_since_mark("close_link") == []
    assert "the link is lost and the drone is possibly still flying" in caplog.messages[-1]


@pytest.mark.parametrize("flight_state", [NEVER_FLEW, FLIGHT_STARTED], ids=["never flew", "flying"])
def test_a_link_lost_since_the_last_snapshot_makes_disconnect_raise_and_sends_nothing(
    flight_state: FlightState, adapter: CrazyflieAdapter, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture
) -> None:
    """So the run ends with an error."""
    fake_cflib.lose_the_link()

    with pytest.raises(ConnectionError, match=LOST_LINK):
        adapter.disconnect(flight_state)

    assert commands_sent(fake_cflib) == []
    assert caplog.messages[-1].startswith("Closing without landing: the link is lost")


def test_a_link_lost_while_waiting_for_not_flying_ends_the_wait_at_once(
    adapter: CrazyflieAdapter, clock: StreamingSimClock, fake_cflib: FakeCflib, monkeypatch: pytest.MonkeyPatch
) -> None:
    send_state(fake_cflib, status=FLYING)  # the status still says flying for 2 s after the motors stop
    started_at = clock.now()
    sleep_until = clock.sleep_until

    def sleep_then_lose_the_link(deadline: float) -> None:
        sleep_until(deadline)
        if clock.now() > started_at:  # not at the wait after the silence, which is 0 s here
            fake_cflib.lose_the_link()

    monkeypatch.setattr(clock, "sleep_until", sleep_then_lose_the_link)

    with pytest.raises(ConnectionError, match=LOST_LINK):
        adapter.disconnect(MOTORS_STOPPED)

    assert clock.now() == pytest.approx(started_at + WAIT_SLICE)


@pytest.mark.parametrize("flight_state", [NEVER_FLEW, MOTORS_STOPPED], ids=["no motor stop", "after a motor stop"])
def test_a_link_lost_at_the_silence_still_ends_the_run_with_an_error(
    flight_state: FlightState, adapter: CrazyflieAdapter, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture
) -> None:
    write = fake_cflib.link.cf.param.set_value.side_effect

    def lose_the_link_at_the_write(complete_name: str, value: object) -> None:
        fake_cflib.lose_the_link()
        write(complete_name, value)  # raises KeyError: cflib forgets the parameter list too

    fake_cflib.link.cf.param.set_value.side_effect = lose_the_link_at_the_write

    with (
        caplog.at_level(logging.WARNING, logger=adapter_module.__package__),
        pytest.raises(ConnectionError, match=LOST_LINK),
    ):
        adapter.disconnect(flight_state)

    assert "Buzzer not silenced: the link is closed." in caplog.messages
    assert "Closing without landing: the link is lost. The drone wasn't flying." in caplog.messages
