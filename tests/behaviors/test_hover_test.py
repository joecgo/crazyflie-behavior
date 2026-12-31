"""The hover test (ADR-0030, ADR-0053), with hand-built snapshots and a stand-in for the safety rules."""

from dataclasses import replace
from typing import Any, NamedTuple

import pytest
from tests.behaviors.behavior_test_helpers import ARMED, FLYING, ON_THE_FLOOR, BehaviorRunner, snapshot
from tests.command_examples import make_take_off
from tests.default_tuning import HOVER_TEST_TUNING, TAKE_OFF_AND_LANDING_TUNING

from crazyflie_behavior.behaviors.behavior import BehaviorStatus
from crazyflie_behavior.behaviors.hover_test import CHARGE, HoverTest, HoverTestTuning, compute_note_pitch
from crazyflie_behavior.drone_commands import HighLevelMove, Tone
from crazyflie_behavior.safety.requests import (
    ApproachFloorRequest,
    ArmRequest,
    BrokenRule,
    ChirpRequest,
    ClimbToRequest,
    CommandRequest,
    DescendLevelRequest,
    SafetyRule,
    SilenceRequest,
    StopMotorsRequest,
    TakeOffRequest,
    ToneRequest,
)
from crazyflie_behavior.tuning import get_override_range_for

HEIGHT = 0.75
"""Meters: a take-off height other than the default, so a test that ignores its setting fails (ADR-0071)."""
HOVER_DURATION = 2.0


def tuning(hover_duration: float = HOVER_DURATION) -> HoverTestTuning:
    return replace(HOVER_TEST_TUNING, take_off_height=HEIGHT, hover_duration=hover_duration)


def get_steps(requests: list[CommandRequest]) -> list[type]:
    return [type(request) for request in requests]


def get_climb_height(request: CommandRequest) -> float:
    assert isinstance(request, ClimbToRequest)
    assert isinstance(request.command, HighLevelMove)
    return request.command.position.z


def tick_until_hovering() -> BehaviorRunner[Any]:
    """A hover test that armed at 0 s, took off at 0.25 s and hovers since 0.5 s."""
    runner = BehaviorRunner[Any](HoverTest(tuning()))
    runner.tick(snapshot(0.0, ON_THE_FLOOR))
    runner.tick(snapshot(0.25, ARMED))
    runner.tick(snapshot(0.375, FLYING, HEIGHT))  # the end of the initial climb
    runner.tick(snapshot(0.5, FLYING, HEIGHT))
    return runner


def test_it_takes_off_only_once_the_drone_reports_armed() -> None:
    runner = BehaviorRunner(HoverTest(tuning()))
    runner.tick(snapshot(0.0, ON_THE_FLOOR))

    runner.tick(snapshot(0.25, ON_THE_FLOOR))  # arming hasn't shown yet
    requests_before_armed = list(runner.requests)
    runner.tick(snapshot(0.5, ARMED))

    assert requests_before_armed == [ArmRequest()]
    assert runner.requests == [ArmRequest(), make_take_off(HEIGHT)]


def test_it_stops_if_the_drone_never_reports_armed() -> None:
    runner = BehaviorRunner(HoverTest(tuning()))
    runner.tick(snapshot(0.0, ON_THE_FLOOR))

    still_waiting = runner.tick(snapshot(HOVER_TEST_TUNING.arm_time_limit, ON_THE_FLOOR))
    status = runner.tick(snapshot(HOVER_TEST_TUNING.arm_time_limit + 0.25, ON_THE_FLOOR))

    assert still_waiting is BehaviorStatus.RUNNING
    assert status is BehaviorStatus.FAILED
    assert runner.requests == [ArmRequest()]
    assert runner.errors == ["Hover test failed: the drone didn't report armed within 2 s"]


def test_it_starts_hovering_once_close_to_the_take_off_height() -> None:
    runner = BehaviorRunner(HoverTest(tuning(hover_duration=0.0)))
    runner.tick(snapshot(0.0, ON_THE_FLOOR))
    runner.tick(snapshot(0.25, ARMED))
    runner.tick(snapshot(0.375, FLYING, height=0.25))  # the end of the initial climb

    runner.tick(snapshot(0.5, FLYING, height=0.625))  # 0.125 m short
    runner.tick(snapshot(0.75, FLYING, height=0.6875))  # close enough
    requests_when_it_got_there = list(runner.requests)
    runner.tick(snapshot(1.0, FLYING, height=HEIGHT))

    assert get_steps(requests_when_it_got_there) == [ArmRequest, TakeOffRequest, ClimbToRequest]
    assert get_climb_height(requests_when_it_got_there[-1]) == HEIGHT
    assert isinstance(runner.requests[-1], ApproachFloorRequest)  # hovered for 0 s, so it lands


def test_it_hovers_for_the_hover_duration_then_lands() -> None:
    runner = tick_until_hovering()  # hovering since 0.5 s

    runner.tick(snapshot(0.5 + HOVER_DURATION - 0.25, FLYING, HEIGHT))
    requests_before_the_end = list(runner.requests)
    runner.tick(snapshot(0.5 + HOVER_DURATION, FLYING, HEIGHT))

    assert get_steps(requests_before_the_end) == [ArmRequest, TakeOffRequest, ClimbToRequest]
    assert isinstance(runner.requests[-1], ApproachFloorRequest)


def test_it_succeeds_once_the_drone_reports_it_landed() -> None:
    runner = tick_until_hovering()
    runner.tick(snapshot(3.0, FLYING, HEIGHT))  # lands
    runner.tick(snapshot(3.5, FLYING, 0.0))
    runner.tick(snapshot(4.0, FLYING, 0.0))  # touchdown

    still_reported_flying = runner.tick(snapshot(4.5, FLYING, 0.0))
    status = runner.tick(snapshot(5.0, ARMED, 0.0))

    assert still_reported_flying is BehaviorStatus.RUNNING
    assert status is BehaviorStatus.SUCCEEDED
    assert get_steps(runner.requests) == [
        ArmRequest,
        TakeOffRequest,
        ClimbToRequest,
        ApproachFloorRequest,
        DescendLevelRequest,
        StopMotorsRequest,
    ]


def tick_a_slow_take_off() -> BehaviorRunner[Any]:
    """A hover test that took off at 0.25 s and is still at 0.25 m when its take-off's time is up."""
    runner = BehaviorRunner[Any](HoverTest(tuning()))
    runner.tick(snapshot(0.0, ON_THE_FLOOR))
    runner.tick(snapshot(0.25, ARMED))
    runner.tick(snapshot(0.5, FLYING, 0.25))  # the end of the initial climb
    runner.tick(snapshot(0.25 + HOVER_TEST_TUNING.take_off_time_limit, FLYING, 0.25))
    return runner


def test_a_take_off_that_does_not_reach_the_height_in_time_has_failed_even_once_landed() -> None:
    runner = tick_a_slow_take_off()
    for seconds, height in ((0.5, 0.25), (1.0, 0.0), (1.5, 0.0)):  # lands, down to the touchdown
        runner.tick(snapshot(seconds + HOVER_TEST_TUNING.take_off_time_limit, FLYING, height))

    status = runner.tick(snapshot(2.0 + HOVER_TEST_TUNING.take_off_time_limit, ARMED, 0.0))

    assert runner.requests[-1] == StopMotorsRequest()
    assert status is BehaviorStatus.FAILED


def test_it_lands_if_the_take_off_does_not_reach_the_height_in_time() -> None:
    runner = tick_a_slow_take_off()
    requests_at_the_limit = list(runner.requests)

    runner.tick(snapshot(0.5 + HOVER_TEST_TUNING.take_off_time_limit, FLYING, 0.25))

    assert get_steps(requests_at_the_limit) == [ArmRequest, TakeOffRequest, ClimbToRequest]
    assert isinstance(runner.requests[-1], ApproachFloorRequest)
    assert runner.errors == ["Hover test failed: not at 0.75 m after 5 s (at 0.25 m). Landing."]


def test_a_refused_request_ends_the_hover_test() -> None:
    runner = BehaviorRunner(
        HoverTest(tuning()), refuse_with=BrokenRule(SafetyRule.ALREADY_FLYING, "the drone is already flying")
    )

    status = runner.tick(snapshot(0.0, ON_THE_FLOOR))

    assert status is BehaviorStatus.FAILED
    assert runner.errors == ["Hover test failed: ArmRequest(command=Arm()) was refused: the drone is already flying"]


@pytest.mark.parametrize("missing", ["drone_status", "position_estimate"])
def test_a_tick_without_a_drone_status_or_position_is_a_bug(missing: str) -> None:
    """The safety pre-check rules this out, so if it happens, it must not pass silently."""
    incomplete = replace(snapshot(0.0, ON_THE_FLOOR), **{missing: None})

    with pytest.raises(RuntimeError, match="safety pre-check should rule this out"):
        BehaviorRunner(HoverTest(tuning())).tick(incomplete)


def test_the_take_off_time_limit_leaves_room_for_the_slowest_take_off_to_the_highest_target() -> None:
    take_off_height_range = get_override_range_for(HOVER_TEST_TUNING, "take_off_height")
    assert take_off_height_range is not None
    # The initial climb's whole time limit, then the high-level climb from the final descent height (ADR-0077).
    climb = take_off_height_range.highest - TAKE_OFF_AND_LANDING_TUNING.final_descent_height
    high_level_climb_duration = climb / TAKE_OFF_AND_LANDING_TUNING.take_off_height_speed
    slowest = TAKE_OFF_AND_LANDING_TUNING.initial_climb_time_limit + high_level_climb_duration

    assert slowest < HOVER_TEST_TUNING.take_off_time_limit


# --- With chirps (ADR-0053) -----------------------------------------------------------

TICK = 1 / 32
"""Seconds between ticks in a scripted flight. A power of two, so tick times add up exactly
and "the first tick at or after" needs no tolerance; the behavior doesn't depend on the tick rate."""
LONG_HOVER = 12.0
"""Seconds: long enough for two chirps in flight."""


class TimedRequest(NamedTuple):
    time: float
    request: CommandRequest


class ScriptedFlight:
    """Ticks a hover test every `TICK`, with a drone that's at each step's height by the next tick.

    After the motor stop, the drone status keeps saying flying for `landing_lag` seconds.
    """

    def __init__(self, hover_test: HoverTest, landing_lag: float = 0.0) -> None:
        self.runner = BehaviorRunner[Any](hover_test)
        self.timeline: list[TimedRequest] = []
        self.done_at: float | None = None
        self._landing_lag = landing_lag
        self._status = ON_THE_FLOOR
        self._height = 0.0
        self.behavior_status = BehaviorStatus.RUNNING
        """The hover test's last status."""
        self._motors_stopped_at: float | None = None

    def run(self, until: float, start: float = 0.0) -> None:
        """Tick from `start` until done or until `until`, whichever comes first."""
        tick_number = 0
        while self.done_at is None and (time := start + tick_number * TICK) <= until:
            self.tick(time)
            tick_number += 1

    def tick(self, time: float) -> None:
        if self._motors_stopped_at is not None and time >= self._motors_stopped_at + self._landing_lag:
            self._status = ARMED
        requests_before = len(self.runner.requests)
        self.behavior_status = self.runner.tick(snapshot(time, self._status, self._height))
        for command_request in self.runner.requests[requests_before:]:
            self.timeline.append(TimedRequest(time, command_request))
            match command_request:
                case ArmRequest():
                    self._status = ARMED
                case TakeOffRequest():
                    self._status = FLYING
                    self._height = command_request.height
                case ApproachFloorRequest():
                    self._height = 0.0
                case StopMotorsRequest():
                    self._motors_stopped_at = time + TICK
                case _:
                    pass
        if self.behavior_status is not BehaviorStatus.RUNNING:
            self.done_at = time

    def times_of(self, command_request: CommandRequest) -> list[float]:
        return [timed.time for timed in self.timeline if timed.request == command_request]

    def time_of(self, command_request: CommandRequest) -> float:
        (time,) = self.times_of(command_request)
        return time

    def buzzer_requests(self) -> list[TimedRequest]:
        return [
            timed for timed in self.timeline if isinstance(timed.request, ChirpRequest | ToneRequest | SilenceRequest)
        ]


def on_its_tick(time: float, due: float) -> bool:
    """Whether `time` is the first tick at or after `due`."""
    return due <= time < due + TICK


def test_with_chirps_it_arms_once_the_floor_wait_is_over() -> None:
    flight = ScriptedFlight(HoverTest(tuning(hover_duration=LONG_HOVER), should_chirp=True))

    flight.run(until=HOVER_TEST_TUNING.floor_chirp_wait + 1.0)

    assert flight.timeline[0] == TimedRequest(0.0, ChirpRequest())
    assert on_its_tick(flight.time_of(ArmRequest()), due=HOVER_TEST_TUNING.floor_chirp_wait)


def test_with_chirps_it_chirps_every_period_from_the_take_off_until_the_drone_status_says_landed() -> None:
    # Not a whole number of ticks, so the first chirp is half a tick late. That mustn't make the second one later too.
    chirp_period = HOVER_TEST_TUNING.chirp_period + TICK / 2
    hover_test_tuning = replace(tuning(hover_duration=LONG_HOVER), chirp_period=chirp_period)
    flight = ScriptedFlight(HoverTest(hover_test_tuning, should_chirp=True))

    flight.run(until=60.0)

    take_off = flight.time_of(make_take_off(HEIGHT))
    landed = (
        flight.time_of(StopMotorsRequest()) + TICK
    )  # the stand-in drone's status says landed a tick after the request
    chirps_in_flight = [time for time in flight.times_of(ChirpRequest()) if take_off <= time < landed]
    assert len(chirps_in_flight) == 2  # in 12 s of hover
    for number, time in enumerate(chirps_in_flight, start=1):
        assert on_its_tick(time, due=take_off + number * chirp_period)


def test_with_chirps_it_goes_on_chirping_while_the_drone_status_still_says_flying() -> None:
    """The status lags a landing (glossary: Drone status)."""
    flight = ScriptedFlight(HoverTest(tuning(hover_duration=0.0), should_chirp=True), landing_lag=8.0)

    flight.run(until=60.0)

    take_off = flight.time_of(make_take_off(HEIGHT))
    landed = flight.time_of(StopMotorsRequest()) + TICK + 8.0
    chirps_in_flight = [time for time in flight.times_of(ChirpRequest()) if take_off <= time < landed]
    assert len(chirps_in_flight) == 1
    assert on_its_tick(chirps_in_flight[0], due=take_off + HOVER_TEST_TUNING.chirp_period)


def test_with_chirps_it_chirps_after_landing_then_plays_charge_then_silence() -> None:
    flight = ScriptedFlight(HoverTest(tuning(hover_duration=LONG_HOVER), should_chirp=True))

    flight.run(until=60.0)

    landed = flight.time_of(StopMotorsRequest()) + TICK
    chirp_after_landing, *charge_notes, silence = [timed for timed in flight.buzzer_requests() if timed.time >= landed]
    assert chirp_after_landing.request == ChirpRequest()
    assert on_its_tick(chirp_after_landing.time, due=landed + HOVER_TEST_TUNING.landed_chirp_delay)
    note_start = chirp_after_landing.time + HOVER_TEST_TUNING.charge_melody_wait
    assert len(charge_notes) == len(CHARGE)
    for timed, note in zip(charge_notes, CHARGE, strict=True):
        assert timed.request == ToneRequest(Tone(compute_note_pitch(note.name, 4 + note.octaves_up)))
        assert on_its_tick(timed.time, due=note_start)
        note_start += note.length
    assert silence.request == SilenceRequest()
    assert on_its_tick(silence.time, due=note_start)


def test_with_chirps_it_is_done_only_after_the_silence_hold() -> None:
    flight = ScriptedFlight(HoverTest(tuning(hover_duration=LONG_HOVER), should_chirp=True))

    flight.run(until=60.0)

    assert flight.done_at is not None
    assert on_its_tick(flight.done_at, due=flight.time_of(SilenceRequest()) + HOVER_TEST_TUNING.silence_hold)
    assert flight.timeline[-1].request == SilenceRequest()
    assert flight.behavior_status is BehaviorStatus.SUCCEEDED


def test_with_chirps_a_refused_request_after_landing_still_fails_the_test() -> None:
    flight = ScriptedFlight(HoverTest(tuning(hover_duration=0.0), should_chirp=True))
    # The whole flight takes half a second here, so the chirp after landing isn't due yet.
    after_landing = HOVER_TEST_TUNING.floor_chirp_wait + HOVER_TEST_TUNING.landed_chirp_delay
    flight.run(until=after_landing)
    assert flight.runner.requests[-1] == StopMotorsRequest()

    flight.runner.refuse_with = BrokenRule(SafetyRule.FLIGHT_OVER, "made-up message")
    flight.run(start=after_landing + TICK, until=60.0)

    assert flight.done_at is not None
    assert flight.behavior_status is BehaviorStatus.FAILED
    assert flight.runner.errors == ["Hover test failed: ChirpRequest(command=Chirp()) was refused: made-up message"]


def test_charge_is_the_bugle_call_g4_c5_e5_g5_e5_g5() -> None:
    pitches = [compute_note_pitch(note.name, 4 + note.octaves_up) for note in CHARGE]

    assert compute_note_pitch("A", 4) == 440.0
    assert pitches == pytest.approx([392.00, 523.25, 659.26, 783.99, 659.26, 783.99], abs=0.01)
    assert [note.length for note in CHARGE] == pytest.approx([0.150, 0.150, 0.150, 0.300, 0.150, 0.600])


def test_a_note_that_falls_between_two_ticks_is_skipped_so_the_rest_stay_on_time() -> None:
    flight = ScriptedFlight(HoverTest(tuning(hover_duration=0.0), should_chirp=True))
    flight.run(until=60.0)
    first_note = flight.buzzer_requests()[-len(CHARGE) - 1]
    replay = ScriptedFlight(HoverTest(tuning(hover_duration=0.0), should_chirp=True))
    replay.run(until=first_note.time)

    replay.tick(first_note.time + 0.5)  # 0.45-0.75 s into "Charge": the fourth note, G5

    assert [timed.request for timed in replay.timeline[-2:]] == [
        first_note.request,
        ToneRequest(Tone(compute_note_pitch("G", 5))),
    ]


def test_in_flight_chirps_after_a_long_gap_between_ticks_restart_the_period_instead_of_catching_up() -> None:
    flight = ScriptedFlight(HoverTest(tuning(hover_duration=60.0), should_chirp=True))
    flight.run(until=HOVER_TEST_TUNING.floor_chirp_wait + 1.0)
    take_off = flight.time_of(make_take_off(HEIGHT))
    late_tick = take_off + 2.5 * HOVER_TEST_TUNING.chirp_period  # two chirps late

    flight.tick(late_tick)
    flight.run(start=late_tick + TICK, until=late_tick + 1.5 * HOVER_TEST_TUNING.chirp_period)

    chirps_after_the_gap = [time for time in flight.times_of(ChirpRequest()) if time >= late_tick]
    assert len(chirps_after_the_gap) == 2
    assert chirps_after_the_gap[0] == late_tick
    assert on_its_tick(chirps_after_the_gap[1], due=late_tick + HOVER_TEST_TUNING.chirp_period)


def test_without_chirps_it_never_asks_for_the_buzzer() -> None:
    flight = ScriptedFlight(HoverTest(tuning(hover_duration=LONG_HOVER)))

    flight.run(until=60.0)

    assert flight.done_at is not None
    assert flight.buzzer_requests() == []
