"""The hover test (ADR-0030, ADR-0053), with hand-built snapshots and a stand-in for the safety layer."""

import logging
from dataclasses import replace
from typing import NamedTuple

import pytest
from tests.default_tuning import HOVER_TEST_TUNING, TAKE_OFF_AND_LANDING_TUNING

from crazyflie_behavior.behaviors.behavior import BehaviorStatus
from crazyflie_behavior.behaviors.hover_test import CHARGE, HoverTest, compute_note_pitch
from crazyflie_behavior.drone.crazyflie.conversions import compute_move_duration
from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.safety.requests import Arm, Chirp, CommandRequest, Land, Silence, TakeOff, Tone, Verdict
from crazyflie_behavior.snapshot import DroneStatus, RangeReading, RangeReadings, Snapshot, Stamped
from crazyflie_behavior.tuning import get_override_range_for

HOVER_DURATION = 2.0

ON_THE_FLOOR = DroneStatus(
    is_armed=False, is_flying=False, is_crashed=False, is_tumbled=False, can_arm=True, is_locked=False
)
ARMED = replace(ON_THE_FLOOR, is_armed=True)
FLYING = replace(ARMED, is_flying=True)


class SafetyLayerStandIn:
    """Records every command request and approves it, unless told to refuse."""

    def __init__(self, refuse_with: str | None = None) -> None:
        self.requests: list[CommandRequest] = []
        self._refuse_with = refuse_with

    def __call__(self, command_request: CommandRequest) -> Verdict:
        self.requests.append(command_request)
        if self._refuse_with is not None:
            return Verdict.refused(self._refuse_with)
        return Verdict.approved()


def snapshot(time: float, status: DroneStatus, height: float = 0.0) -> Snapshot:
    """A fresh snapshot at `time`, with the drone at `height`."""

    def fresh[T](value: T) -> Stamped[T]:
        return Stamped(value, arrival_time=time, drone_time=None)

    return Snapshot(
        time=time,
        dt=0.05,
        position_estimate=fresh(Vector3(0.0, 0.0, height)),
        velocity_estimate=fresh(Vector3.ZERO),
        velocity_uncertainty=fresh(0.01),
        range_readings=RangeReadings(None, None, None, None, None, fresh(RangeReading.at_distance(height))),
        battery_voltage=fresh(4.0),
        previous_battery_voltage=None,
        drone_status=fresh(status),
        is_in_initial_climb=False,
        may_be_flying=status.is_flying,
    )


def hovering_test(safety_layer: SafetyLayerStandIn) -> HoverTest:
    """A hover test that armed at 0 s, took off at 0.25 s and reached the height at 0.5 s."""
    hover_test = HoverTest(replace(HOVER_TEST_TUNING, hover_duration=HOVER_DURATION))
    hover_test.tick(snapshot(0.0, ON_THE_FLOOR), safety_layer)
    hover_test.tick(snapshot(0.25, ARMED), safety_layer)
    hover_test.tick(snapshot(0.5, FLYING, HOVER_TEST_TUNING.take_off_height), safety_layer)
    return hover_test


def errors_in(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.levelno == logging.ERROR]


def test_it_asks_to_arm_first() -> None:
    safety_layer = SafetyLayerStandIn()

    HoverTest(HOVER_TEST_TUNING).tick(snapshot(0.0, ON_THE_FLOOR), safety_layer)

    assert safety_layer.requests == [Arm()]


def test_it_takes_off_only_once_the_drone_reports_armed() -> None:
    safety_layer = SafetyLayerStandIn()
    hover_test = HoverTest(HOVER_TEST_TUNING)
    hover_test.tick(snapshot(0.0, ON_THE_FLOOR), safety_layer)

    hover_test.tick(snapshot(0.25, ON_THE_FLOOR), safety_layer)  # arming hasn't shown yet
    requests_before_armed = list(safety_layer.requests)
    hover_test.tick(snapshot(0.5, ARMED), safety_layer)

    assert requests_before_armed == [Arm()]
    assert safety_layer.requests == [Arm(), TakeOff(HOVER_TEST_TUNING.take_off_height)]


def test_it_stops_if_the_drone_never_reports_armed(caplog: pytest.LogCaptureFixture) -> None:
    safety_layer = SafetyLayerStandIn()
    hover_test = HoverTest(HOVER_TEST_TUNING)
    hover_test.tick(snapshot(0.0, ON_THE_FLOOR), safety_layer)

    still_waiting = hover_test.tick(snapshot(HOVER_TEST_TUNING.arm_time_limit, ON_THE_FLOOR), safety_layer)
    status = hover_test.tick(snapshot(HOVER_TEST_TUNING.arm_time_limit + 0.25, ON_THE_FLOOR), safety_layer)

    assert still_waiting is BehaviorStatus.RUNNING
    assert status is BehaviorStatus.FAILED
    assert safety_layer.requests == [Arm()]
    assert errors_in(caplog) == ["Hover test failed: the drone didn't report armed within 2 s"]


def test_it_starts_hovering_once_close_to_the_take_off_height() -> None:
    safety_layer = SafetyLayerStandIn()
    hover_test = HoverTest(replace(HOVER_TEST_TUNING, hover_duration=0.0))
    hover_test.tick(snapshot(0.0, ON_THE_FLOOR), safety_layer)
    hover_test.tick(snapshot(0.25, ARMED), safety_layer)

    hover_test.tick(snapshot(0.5, FLYING, height=0.375), safety_layer)  # 0.125 m short
    hover_test.tick(snapshot(0.75, FLYING, height=0.4375), safety_layer)  # close enough
    requests_when_it_got_there = list(safety_layer.requests)
    hover_test.tick(snapshot(1.0, FLYING, height=0.5), safety_layer)

    assert requests_when_it_got_there == [Arm(), TakeOff(HOVER_TEST_TUNING.take_off_height)]
    assert safety_layer.requests[-1] == Land()  # hovered for 0 s, so it lands


@pytest.mark.parametrize(
    ("off_by", "counts_as_there"),
    [
        (HOVER_TEST_TUNING.height_tolerance - 0.001, True),
        (-HOVER_TEST_TUNING.height_tolerance + 0.001, True),
        (HOVER_TEST_TUNING.height_tolerance + 0.001, False),
        (-HOVER_TEST_TUNING.height_tolerance - 0.001, False),
    ],
    ids=["1 mm inside, above", "1 mm inside, below", "1 mm outside, above", "1 mm outside, below"],
)
def test_within_the_height_tolerance_of_the_take_off_height_counts_as_there(
    off_by: float, counts_as_there: bool
) -> None:
    safety_layer = SafetyLayerStandIn()
    hover_test = HoverTest(replace(HOVER_TEST_TUNING, hover_duration=0.0))
    hover_test.tick(snapshot(0.0, ON_THE_FLOOR), safety_layer)
    hover_test.tick(snapshot(0.25, ARMED), safety_layer)

    hover_test.tick(snapshot(0.5, FLYING, HOVER_TEST_TUNING.take_off_height + off_by), safety_layer)
    hover_test.tick(snapshot(0.75, FLYING, HOVER_TEST_TUNING.take_off_height + off_by), safety_layer)

    # With a hover of 0 s, the tick after it counts as there lands.
    assert (safety_layer.requests[-1] == Land()) == counts_as_there


def test_it_hovers_for_the_hover_duration_then_lands() -> None:
    safety_layer = SafetyLayerStandIn()
    hover_test = hovering_test(safety_layer)  # hovering since 0.5 s

    hover_test.tick(snapshot(0.5 + HOVER_DURATION - 0.25, FLYING, 0.5), safety_layer)
    requests_before_the_end = list(safety_layer.requests)
    hover_test.tick(snapshot(0.5 + HOVER_DURATION, FLYING, 0.5), safety_layer)

    assert Land() not in requests_before_the_end
    assert safety_layer.requests[-1] == Land()


def test_it_succeeds_once_the_drone_reports_it_landed() -> None:
    safety_layer = SafetyLayerStandIn()
    hover_test = hovering_test(safety_layer)
    hover_test.tick(snapshot(3.0, FLYING, 0.5), safety_layer)  # lands

    still_landing = hover_test.tick(snapshot(3.25, FLYING, 0.25), safety_layer)
    status = hover_test.tick(snapshot(3.5, ARMED, 0.0), safety_layer)

    assert still_landing is BehaviorStatus.RUNNING
    assert status is BehaviorStatus.SUCCEEDED
    assert safety_layer.requests == [Arm(), TakeOff(HOVER_TEST_TUNING.take_off_height), Land()]


def test_its_own_landing_ends_once_the_drone_may_no_longer_be_flying() -> None:
    """The safety layer or a stop request ends the run without ticking it again: a hover cut short
    at any step has failed. The drone status says landed only later, so it isn't waited for (ADR-0062)."""
    safety_layer = SafetyLayerStandIn()
    hover_test = HoverTest(replace(HOVER_TEST_TUNING, hover_duration=HOVER_DURATION))
    has_ended_before_any_tick = hover_test.has_own_landing_ended_without_failing
    has_ended_after_each_tick: list[bool] = []

    for time, status, height, may_be_flying in [
        (0.0, ON_THE_FLOOR, 0.0, False),  # arms
        (0.25, ARMED, 0.0, False),  # takes off
        (0.5, FLYING, HOVER_TEST_TUNING.take_off_height, True),  # hovers
        (0.5 + HOVER_DURATION, FLYING, HOVER_TEST_TUNING.take_off_height, True),  # lands
        (2.75, FLYING, 0.25, True),  # still landing
        (3.0, FLYING, 0.0, False),  # touchdown: the motors are stopped, the status still says flying
    ]:
        hover_test.tick(replace(snapshot(time, status, height), may_be_flying=may_be_flying), safety_layer)
        has_ended_after_each_tick.append(hover_test.has_own_landing_ended_without_failing)

    assert not has_ended_before_any_tick
    assert has_ended_after_each_tick == [False, False, False, False, False, True]
    assert safety_layer.requests == [Arm(), TakeOff(HOVER_TEST_TUNING.take_off_height), Land()]


def test_the_drone_may_no_longer_be_flying_before_its_own_landing_is_no_landing() -> None:
    """Only its own landing counts (ADR-0062)."""
    safety_layer = SafetyLayerStandIn()
    hover_test = HoverTest(replace(HOVER_TEST_TUNING, hover_duration=HOVER_DURATION))
    hover_test.tick(snapshot(0.0, ON_THE_FLOOR), safety_layer)  # arms
    hover_test.tick(snapshot(0.25, ARMED), safety_layer)  # takes off

    hover_test.tick(
        replace(snapshot(0.5, FLYING, HOVER_TEST_TUNING.take_off_height), may_be_flying=False), safety_layer
    )

    assert not hover_test.has_own_landing_ended_without_failing
    assert safety_layer.requests == [Arm(), TakeOff(HOVER_TEST_TUNING.take_off_height)]


def test_a_take_off_that_does_not_reach_the_height_in_time_has_failed_even_once_landed() -> None:
    safety_layer = SafetyLayerStandIn()
    hover_test = HoverTest(HOVER_TEST_TUNING)
    hover_test.tick(snapshot(0.0, ON_THE_FLOOR), safety_layer)
    hover_test.tick(snapshot(0.25, ARMED), safety_layer)  # take-off starts
    hover_test.tick(snapshot(0.5 + HOVER_TEST_TUNING.take_off_time_limit, FLYING, 0.25), safety_layer)  # lands

    status = hover_test.tick(snapshot(0.75 + HOVER_TEST_TUNING.take_off_time_limit, ARMED, 0.0), safety_layer)

    assert status is BehaviorStatus.FAILED
    assert not hover_test.has_own_landing_ended_without_failing


def test_it_lands_if_the_take_off_does_not_reach_the_height_in_time(
    caplog: pytest.LogCaptureFixture,
) -> None:
    safety_layer = SafetyLayerStandIn()
    hover_test = HoverTest(HOVER_TEST_TUNING)
    hover_test.tick(snapshot(0.0, ON_THE_FLOOR), safety_layer)
    hover_test.tick(snapshot(0.25, ARMED), safety_layer)  # take-off starts

    hover_test.tick(snapshot(0.25 + HOVER_TEST_TUNING.take_off_time_limit, FLYING, 0.25), safety_layer)
    requests_at_the_limit = list(safety_layer.requests)
    hover_test.tick(snapshot(0.5 + HOVER_TEST_TUNING.take_off_time_limit, FLYING, 0.25), safety_layer)

    assert Land() not in requests_at_the_limit
    assert safety_layer.requests[-1] == Land()
    assert errors_in(caplog) == ["Hover test failed: not at 0.50 m after 5 s (at 0.25 m). Landing."]


def test_a_refused_request_ends_the_hover_test(caplog: pytest.LogCaptureFixture) -> None:
    safety_layer = SafetyLayerStandIn(refuse_with="the drone is already flying")

    status = HoverTest(HOVER_TEST_TUNING).tick(snapshot(0.0, ON_THE_FLOOR), safety_layer)

    assert status is BehaviorStatus.FAILED
    assert errors_in(caplog) == ["Hover test failed: Arm() was refused: the drone is already flying"]


@pytest.mark.parametrize("missing", ["drone_status", "position_estimate"])
def test_a_tick_without_a_drone_status_or_position_is_a_bug(missing: str) -> None:
    """The safety pre-check rules this out, so if it happens, it must not pass silently."""
    incomplete = replace(snapshot(0.0, ON_THE_FLOOR), **{missing: None})

    with pytest.raises(RuntimeError, match="safety pre-check should rule this out"):
        HoverTest(HOVER_TEST_TUNING).tick(incomplete, SafetyLayerStandIn())


def test_it_makes_each_request_once() -> None:
    safety_layer = SafetyLayerStandIn()
    hover_test = hovering_test(safety_layer)

    for tick_number in range(40):  # 10 s of quarter-second ticks: hover, land, done
        time = 0.75 + tick_number * 0.25
        status, height = (FLYING, 0.5) if time < 3.0 else (ARMED, 0.0)
        hover_test.tick(snapshot(time, status, height), safety_layer)

    assert safety_layer.requests == [Arm(), TakeOff(HOVER_TEST_TUNING.take_off_height), Land()]


# --- A set take-off height (ADR-0071) --------------------------------------------------

SET_HEIGHT = 1.0
"""Meters: a take-off height other than the default."""


def test_the_take_off_time_limit_leaves_room_for_the_slowest_take_off_to_the_highest_target() -> None:
    take_off_height_range = get_override_range_for(HOVER_TEST_TUNING, "take_off_height")
    assert take_off_height_range is not None
    # The initial climb's whole time limit, then the high-level climb from the final descent height (ADR-0077).
    slowest = TAKE_OFF_AND_LANDING_TUNING.initial_climb_time_limit + compute_move_duration(
        take_off_height_range.highest - TAKE_OFF_AND_LANDING_TUNING.final_descent_height,
        TAKE_OFF_AND_LANDING_TUNING.take_off_height_speed,
        TAKE_OFF_AND_LANDING_TUNING.min_move_duration,
    )

    assert slowest < HOVER_TEST_TUNING.take_off_time_limit


def test_with_a_set_take_off_height_it_takes_off_to_that_height() -> None:
    safety_layer = SafetyLayerStandIn()
    hover_test = HoverTest(replace(HOVER_TEST_TUNING, take_off_height=SET_HEIGHT))
    hover_test.tick(snapshot(0.0, ON_THE_FLOOR), safety_layer)

    hover_test.tick(snapshot(0.25, ARMED), safety_layer)

    assert safety_layer.requests == [Arm(), TakeOff(SET_HEIGHT)]


def test_with_a_set_take_off_height_it_starts_hovering_only_close_to_that_height() -> None:
    safety_layer = SafetyLayerStandIn()
    hover_test = HoverTest(replace(HOVER_TEST_TUNING, hover_duration=0.0, take_off_height=SET_HEIGHT))
    hover_test.tick(snapshot(0.0, ON_THE_FLOOR), safety_layer)
    hover_test.tick(snapshot(0.25, ARMED), safety_layer)

    hover_test.tick(snapshot(0.5, FLYING, height=HOVER_TEST_TUNING.take_off_height), safety_layer)  # the default height
    hover_test.tick(snapshot(0.75, FLYING, height=SET_HEIGHT), safety_layer)
    requests_when_it_got_there = list(safety_layer.requests)
    hover_test.tick(snapshot(1.0, FLYING, height=SET_HEIGHT), safety_layer)

    assert requests_when_it_got_there == [Arm(), TakeOff(SET_HEIGHT)]
    assert safety_layer.requests[-1] == Land()  # hovered for 0 s, so it lands


def test_with_a_set_take_off_height_the_time_limit_failure_names_that_height(
    caplog: pytest.LogCaptureFixture,
) -> None:
    safety_layer = SafetyLayerStandIn()
    hover_test = HoverTest(replace(HOVER_TEST_TUNING, take_off_height=SET_HEIGHT))
    hover_test.tick(snapshot(0.0, ON_THE_FLOOR), safety_layer)
    hover_test.tick(snapshot(0.25, ARMED), safety_layer)  # take-off starts

    hover_test.tick(
        snapshot(0.5 + HOVER_TEST_TUNING.take_off_time_limit, FLYING, HOVER_TEST_TUNING.take_off_height), safety_layer
    )

    assert safety_layer.requests[-1] == Land()
    assert errors_in(caplog) == ["Hover test failed: not at 1.00 m after 5 s (at 0.50 m). Landing."]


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
    """Ticks a hover test every `TICK`, with a drone that carries out each movement request by the next tick.

    After a land request, the drone status keeps saying flying for `landing_lag` seconds.
    """

    def __init__(self, hover_test: HoverTest, landing_lag: float = 0.0) -> None:
        self.hover_test = hover_test
        self.safety_layer = SafetyLayerStandIn()
        self.timeline: list[TimedRequest] = []
        self.done_at: float | None = None
        self._landing_lag = landing_lag
        self._status = ON_THE_FLOOR
        self._height = 0.0
        self.behavior_status = BehaviorStatus.RUNNING
        """The hover test's last status."""
        self._land_requested_at: float | None = None

    def run(self, until: float, start: float = 0.0) -> None:
        """Tick from `start` until done or until `until`, whichever comes first."""
        tick_number = 0
        while self.done_at is None and (time := start + tick_number * TICK) <= until:
            self.tick(time)
            tick_number += 1

    def tick(self, time: float) -> None:
        if self._land_requested_at is not None and time >= self._land_requested_at + self._landing_lag:
            self._status = ARMED
        requests_before = len(self.safety_layer.requests)
        self.behavior_status = self.hover_test.tick(snapshot(time, self._status, self._height), self.safety_layer)
        for command_request in self.safety_layer.requests[requests_before:]:
            self.timeline.append(TimedRequest(time, command_request))
            match command_request:
                case Arm():
                    self._status = ARMED
                case TakeOff(height=height):
                    self._status, self._height = FLYING, height
                case Land():
                    self._height, self._land_requested_at = 0.0, time + TICK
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
        return [timed for timed in self.timeline if isinstance(timed.request, Chirp | Tone | Silence)]


def on_its_tick(time: float, due: float) -> bool:
    """Whether `time` is the first tick at or after `due`."""
    return due <= time < due + TICK


def test_with_chirps_it_chirps_on_the_floor_first() -> None:
    safety_layer = SafetyLayerStandIn()

    HoverTest(HOVER_TEST_TUNING, should_chirp=True).tick(snapshot(0.0, ON_THE_FLOOR), safety_layer)

    assert safety_layer.requests == [Chirp()]


def test_with_chirps_it_arms_once_the_floor_wait_is_over() -> None:
    flight = ScriptedFlight(HoverTest(replace(HOVER_TEST_TUNING, hover_duration=LONG_HOVER), should_chirp=True))

    flight.run(until=HOVER_TEST_TUNING.floor_chirp_wait + 1.0)

    assert flight.timeline[0] == TimedRequest(0.0, Chirp())
    assert on_its_tick(flight.time_of(Arm()), due=HOVER_TEST_TUNING.floor_chirp_wait)


def test_with_chirps_it_chirps_every_period_from_the_take_off_until_the_drone_status_says_landed() -> None:
    flight = ScriptedFlight(HoverTest(replace(HOVER_TEST_TUNING, hover_duration=LONG_HOVER), should_chirp=True))

    flight.run(until=60.0)

    take_off = flight.time_of(TakeOff(HOVER_TEST_TUNING.take_off_height))
    landed = flight.time_of(Land()) + TICK  # the stand-in drone's status says landed a tick after the request
    chirps_in_flight = [time for time in flight.times_of(Chirp()) if take_off <= time < landed]
    assert len(chirps_in_flight) == 2  # in 12 s of hover
    for number, time in enumerate(chirps_in_flight, start=1):
        assert on_its_tick(time, due=take_off + number * HOVER_TEST_TUNING.chirp_period)


def test_with_chirps_it_goes_on_chirping_while_the_drone_status_still_says_flying() -> None:
    """The status lags a landing (glossary: Drone status)."""
    flight = ScriptedFlight(
        HoverTest(replace(HOVER_TEST_TUNING, hover_duration=0.0), should_chirp=True), landing_lag=8.0
    )

    flight.run(until=60.0)

    take_off = flight.time_of(TakeOff(HOVER_TEST_TUNING.take_off_height))
    landed = flight.time_of(Land()) + TICK + 8.0
    chirps_in_flight = [time for time in flight.times_of(Chirp()) if take_off <= time < landed]
    assert len(chirps_in_flight) == 1
    assert on_its_tick(chirps_in_flight[0], due=take_off + HOVER_TEST_TUNING.chirp_period)


def test_with_chirps_it_chirps_after_landing_then_plays_charge_then_silence() -> None:
    flight = ScriptedFlight(HoverTest(replace(HOVER_TEST_TUNING, hover_duration=LONG_HOVER), should_chirp=True))

    flight.run(until=60.0)

    landed = flight.time_of(Land()) + TICK
    chirp_after_landing, *charge_notes, silence = [timed for timed in flight.buzzer_requests() if timed.time >= landed]
    assert chirp_after_landing.request == Chirp()
    assert on_its_tick(chirp_after_landing.time, due=landed + HOVER_TEST_TUNING.landed_chirp_delay)
    note_start = chirp_after_landing.time + HOVER_TEST_TUNING.charge_melody_wait
    assert len(charge_notes) == len(CHARGE)
    for timed, note in zip(charge_notes, CHARGE, strict=True):
        assert timed.request == Tone(compute_note_pitch(note.name, 4 + note.octaves_up))
        assert on_its_tick(timed.time, due=note_start)
        note_start += note.length
    assert silence.request == Silence()
    assert on_its_tick(silence.time, due=note_start)


def test_with_chirps_it_is_done_only_after_the_silence_hold() -> None:
    flight = ScriptedFlight(HoverTest(replace(HOVER_TEST_TUNING, hover_duration=LONG_HOVER), should_chirp=True))

    flight.run(until=60.0)

    assert flight.done_at is not None
    assert on_its_tick(flight.done_at, due=flight.time_of(Silence()) + HOVER_TEST_TUNING.silence_hold)
    assert flight.timeline[-1].request == Silence()


def test_with_chirps_a_full_run_passes() -> None:
    flight = ScriptedFlight(HoverTest(replace(HOVER_TEST_TUNING, hover_duration=LONG_HOVER), should_chirp=True))

    flight.run(until=60.0)

    assert flight.done_at is not None
    assert flight.behavior_status is BehaviorStatus.SUCCEEDED


def test_with_chirps_a_refused_request_after_landing_still_fails_the_test(caplog: pytest.LogCaptureFixture) -> None:
    flight = ScriptedFlight(HoverTest(replace(HOVER_TEST_TUNING, hover_duration=0.0), should_chirp=True))
    after_landing = (
        HOVER_TEST_TUNING.floor_chirp_wait + HOVER_TEST_TUNING.landed_chirp_delay / 2
    )  # landed, and the chirp after landing not yet due
    flight.run(until=after_landing)
    passed_when_landed = flight.hover_test.has_own_landing_ended_without_failing

    flight.safety_layer = SafetyLayerStandIn(refuse_with="made-up reason")
    flight.run(start=after_landing + TICK, until=60.0)

    assert passed_when_landed
    assert flight.done_at is not None
    assert flight.behavior_status is BehaviorStatus.FAILED
    assert errors_in(caplog) == ["Hover test failed: Chirp() was refused: made-up reason"]


def test_charge_is_the_bugle_call_g4_c5_e5_g5_e5_g5() -> None:
    pitches = [compute_note_pitch(note.name, 4 + note.octaves_up) for note in CHARGE]

    assert compute_note_pitch("A", 4) == 440.0
    assert pitches == pytest.approx([392.00, 523.25, 659.26, 783.99, 659.26, 783.99], abs=0.01)
    assert [note.length for note in CHARGE] == pytest.approx([0.150, 0.150, 0.150, 0.300, 0.150, 0.600])


def test_a_note_that_falls_between_two_ticks_is_skipped_so_the_rest_stay_on_time() -> None:
    flight = ScriptedFlight(HoverTest(replace(HOVER_TEST_TUNING, hover_duration=0.0), should_chirp=True))
    flight.run(until=60.0)
    first_note = flight.buzzer_requests()[-len(CHARGE) - 1]
    replay = ScriptedFlight(HoverTest(replace(HOVER_TEST_TUNING, hover_duration=0.0), should_chirp=True))
    replay.run(until=first_note.time)

    replay.tick(first_note.time + 0.5)  # 0.45-0.75 s into "Charge": the fourth note, G5

    assert [timed.request for timed in replay.timeline[-2:]] == [first_note.request, Tone(compute_note_pitch("G", 5))]


def test_in_flight_chirps_after_a_long_gap_between_ticks_restart_the_period_instead_of_catching_up() -> None:
    flight = ScriptedFlight(HoverTest(replace(HOVER_TEST_TUNING, hover_duration=60.0), should_chirp=True))
    flight.run(until=HOVER_TEST_TUNING.floor_chirp_wait + 1.0)
    take_off = flight.time_of(TakeOff(HOVER_TEST_TUNING.take_off_height))
    late_tick = take_off + 2.5 * HOVER_TEST_TUNING.chirp_period  # two chirps late

    flight.tick(late_tick)
    flight.run(start=late_tick + TICK, until=late_tick + 1.5 * HOVER_TEST_TUNING.chirp_period)

    chirps_after_the_gap = [time for time in flight.times_of(Chirp()) if time >= late_tick]
    assert len(chirps_after_the_gap) == 2
    assert chirps_after_the_gap[0] == late_tick
    assert on_its_tick(chirps_after_the_gap[1], due=late_tick + HOVER_TEST_TUNING.chirp_period)


def test_a_refused_chirp_ends_the_hover_test(caplog: pytest.LogCaptureFixture) -> None:
    safety_layer = SafetyLayerStandIn(refuse_with="made-up reason")

    status = HoverTest(HOVER_TEST_TUNING, should_chirp=True).tick(snapshot(0.0, ON_THE_FLOOR), safety_layer)

    assert status is BehaviorStatus.FAILED
    assert errors_in(caplog) == ["Hover test failed: Chirp() was refused: made-up reason"]


def test_without_chirps_it_never_asks_for_the_buzzer() -> None:
    flight = ScriptedFlight(HoverTest(replace(HOVER_TEST_TUNING, hover_duration=LONG_HOVER)))

    flight.run(until=60.0)

    assert flight.done_at is not None
    assert flight.buzzer_requests() == []
