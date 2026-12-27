"""The Crazyflie adapter's landing (ADR-0012, ADR-0019, ADR-0032, ADR-0048), against the shared fake cflib
(`tests/fake_cflib.py`).

The landing without a position estimate, which no adapter has after `connect()`, is tested on take-off and landing
itself, in `test_take_off_and_landing.py`.

Each test checks what the adapter would send to a real drone.
"""

# pyright: reportPrivateUsage=false

import itertools
import logging
import math
import struct
from collections.abc import Callable
from dataclasses import replace
from typing import Any
from unittest.mock import call

import pytest
from tests.default_tuning import (
    LINK_TUNING,
    READING_LIMITS,
    TAKE_OFF_AND_LANDING_TUNING,
    crazyflie_adapter_with_defaults,
    tick_context_with_defaults,
)
from tests.drone.crazyflie.adapter_test_helpers import (
    get_landing_approach_end,
    send_down_range,
    send_state,
    status_flags,
    update_from_a_new_snapshot,
)
from tests.fake_cflib import FakeCflib, StreamingSimClock
from tests.limit_test_helpers import limit_cases_in_seconds

from crazyflie_behavior.drone.crazyflie import adapter as adapter_module
from crazyflie_behavior.drone.crazyflie.adapter import LANDING_AT_DISCONNECT_PASS_PERIOD, CrazyflieAdapter
from crazyflie_behavior.drone.crazyflie.adapter_tuning import LinkTuning
from crazyflie_behavior.drone.crazyflie.commands import MOVE_YAW_RAD
from crazyflie_behavior.drone.crazyflie.conversions import OUT_OF_RANGE_THRESHOLD_MM
from crazyflie_behavior.drone.crazyflie.time_limit import WAIT_SLICE
from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.safety.tick_context import is_possibly_flying_this_tick
from crazyflie_behavior.snapshot import DroneStatus, Snapshot
from crazyflie_behavior.take_off_and_landing_events import TakeOffAndLandingEventKind
from crazyflie_behavior.take_off_and_landing_tuning import TakeOffAndLandingTuning

TICK = 0.05
CLIMB_STEP = TAKE_OFF_AND_LANDING_TUNING.initial_climb_speed * TICK
"""Meters climbed per tick."""
WORK_TIME = 0.02
"""Seconds a pass of disconnect()'s waits takes for its work, after its snapshot."""
START = 10.0
TIME_LIMIT = 100.0
"""Simulated seconds after which a test fails instead of waiting forever."""
LAST_RESORT_LANDING_DURATION = (
    TAKE_OFF_AND_LANDING_TUNING.height_if_unknown / TAKE_OFF_AND_LANDING_TUNING.last_resort_landing_speed
)
"""Seconds: the last-resort landing's fixed time (ADR-0084)."""
OUT_OF_RANGE = OUT_OF_RANGE_THRESHOLD_MM / 1000.0
"""Meters: a down range the Flow deck reports as out of range, so no distance."""
FLYING = DroneStatus(is_armed=True, is_flying=True, is_crashed=False, is_tumbled=False, can_arm=False, is_locked=False)
ON_THE_FLOOR = DroneStatus(
    is_armed=True, is_flying=False, is_crashed=False, is_tumbled=False, can_arm=False, is_locked=False
)


class BoundedSimClock(StreamingSimClock):
    """A streaming sim clock that fails the test if a loop keeps waiting or ticking past TIME_LIMIT.

    With pytest.fail, which raises a BaseException that the landing at disconnect lets through: it catches an
    AssertionError and runs the last-resort landing."""

    def sleep_until(self, deadline: float) -> None:
        if deadline > START + TIME_LIMIT:
            pytest.fail(f"still waiting at t={deadline:.1f} s: the motors never stopped")
        super().sleep_until(deadline)

    def advance(self, duration: float) -> None:
        if self.now() + duration > START + TIME_LIMIT:
            pytest.fail(f"still ticking at t={self.now():.1f} s: the motors never stopped")
        super().advance(duration)


UNIQUE_SPEED = (
    min(
        TAKE_OFF_AND_LANDING_TUNING.landing_approach_speed,
        TAKE_OFF_AND_LANDING_TUNING.take_off_height_speed,
        TAKE_OFF_AND_LANDING_TUNING.final_descent_speed,
        TAKE_OFF_AND_LANDING_TUNING.last_resort_landing_speed,
    )
    / 2
)
"""Meters per second, unlike every speed in the take-off and landing group: a test that gives one move this speed
shows that move reads its own value (ADR-0099)."""


@pytest.fixture
def clock(fake_cflib: FakeCflib) -> BoundedSimClock:
    return BoundedSimClock(fake_cflib, start=START)


@pytest.fixture
def take_off_and_landing_tuning() -> TakeOffAndLandingTuning:
    """The adapter's take-off and landing group. A test that needs another value parametrizes this fixture."""
    return TAKE_OFF_AND_LANDING_TUNING


@pytest.fixture
def link_tuning() -> LinkTuning:
    """The adapter's link group. A test that needs another value parametrizes this fixture."""
    return LINK_TUNING


def adapter_on_the_floor(
    clock: BoundedSimClock,
    fake_cflib: FakeCflib,
    *,
    take_over_flight: bool = False,
    link_tuning: LinkTuning = LINK_TUNING,
) -> CrazyflieAdapter:
    """A connected adapter that never took off. The calls a test checks start here."""
    adapter = crazyflie_adapter_with_defaults(clock, link_tuning=link_tuning, take_over_flight=take_over_flight)
    adapter.connect()
    fake_cflib.mark_calls()
    return adapter


def fly_above_the_bad_flow_zone(adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib) -> None:
    """Take off to 1.0 m and tick the initial climb with good flow until it hands over (ADR-0048)."""
    update_from_a_new_snapshot(adapter)  # the take-off's tick
    adapter.take_off(1.0)
    height = 0.0
    while adapter._take_off_and_landing.is_in_initial_climb:
        if height > 1.0:
            pytest.fail("the initial climb never handed over")
        clock.advance(TICK)
        height += CLIMB_STEP
        send_state(
            fake_cflib,
            status=FLYING,
            position=Vector3(0.5, -0.25, height),
            velocity=Vector3(0.0, 0.0, TAKE_OFF_AND_LANDING_TUNING.initial_climb_speed),
        )
        send_down_range(fake_cflib, height, velocity_uncertainty=0.01)
        adapter.update_take_off_and_landing(adapter.take_snapshot(TICK))


@pytest.fixture
def adapter(
    clock: BoundedSimClock,
    fake_cflib: FakeCflib,
    take_off_and_landing_tuning: TakeOffAndLandingTuning,
    link_tuning: LinkTuning,
) -> CrazyflieAdapter:
    """A connected adapter whose drone took off, crossed the bad-flow zone and is flying at 1.0 m, after a tick's
    update that saw it there. The calls a test checks start here."""
    adapter = crazyflie_adapter_with_defaults(
        clock, take_off_and_landing_tuning=take_off_and_landing_tuning, link_tuning=link_tuning
    )
    adapter.connect()
    fly_above_the_bad_flow_zone(adapter, clock, fake_cflib)
    send_state(fake_cflib, status=FLYING, position=Vector3(0.5, -0.25, 1.0), velocity=Vector3.ZERO)
    send_down_range(fake_cflib, 1.0)
    update_from_a_new_snapshot(adapter)
    fake_cflib.mark_calls()
    return adapter


def skip_to_a_whole_second(clock: BoundedSimClock) -> None:
    """Move the clock to the next whole second, so a time limit counted from there adds up exactly."""
    clock.sleep_until(math.floor(clock.now()) + 1.0)


def sent_since_mark(fake_cflib: FakeCflib, name: str) -> list[Any]:
    """The calls to `name` since the mark, with their `args` and `kwargs`."""
    return fake_cflib.calls_since_mark(name)


def motors_stopped(fake_cflib: FakeCflib) -> bool:
    return bool(fake_cflib.calls_since_mark("cf.high_level_commander.stop"))


def tick(adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib, down: float | None = None) -> None:
    """One tick: optionally a down-range packet arrives (`down`, meters), then a snapshot is taken and the landing
    updated."""
    clock.advance(TICK)
    if down is not None:
        send_down_range(fake_cflib, down)
    adapter.update_take_off_and_landing(adapter.take_snapshot(TICK))


def tick_for(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib, seconds: float, down: float
) -> None:
    for _ in range(round(seconds / TICK)):
        tick(adapter, clock, fake_cflib, down)


def level_setpoints(fake_cflib: FakeCflib) -> list[float]:
    """The vertical speed of each level setpoint sent since the mark, in order (meters per second, up)."""
    return [struct.unpack("<Bffff", sent.args[0].data)[4] for sent in sent_since_mark(fake_cflib, "cf.send_packet")]


def high_level_descent_moves(fake_cflib: FakeCflib) -> list[Any]:
    """The final descent without a fresh down range distance: a relative, constant-speed go_to."""
    return [
        sent
        for sent in sent_since_mark(fake_cflib, "cf.high_level_commander.go_to")
        if sent.kwargs.get("relative") and sent.kwargs.get("linear")
    ]


def landing_approach_moves(fake_cflib: FakeCflib) -> list[Any]:
    """The landing approach: a smooth go_to down (not constant speed)."""
    return [
        sent for sent in sent_since_mark(fake_cflib, "cf.high_level_commander.go_to") if not sent.kwargs.get("linear")
    ]


def go_to_duration(fake_cflib: FakeCflib) -> float:
    """The latest go_to's duration, in seconds."""
    return fake_cflib.link.cf.high_level_commander.go_to.call_args.args[4]


def land_and_wait_for_the_landing_approach(adapter: CrazyflieAdapter, clock: BoundedSimClock) -> None:
    adapter.land()
    clock.sleep_until(get_landing_approach_end(adapter._take_off_and_landing))


# --- The landing approach -------------------------------------------------------------


def test_the_landing_approach_logs_its_start(adapter: CrazyflieAdapter, caplog: pytest.LogCaptureFixture) -> None:
    # Each take-off and landing event has its own log line (ADR-0121).
    with caplog.at_level(logging.INFO, logger=adapter_module.__package__):
        adapter.land()

    assert "Landing approach: down to" in caplog.text


def test_the_landing_approach_is_a_go_to_aimed_below_the_final_descent_height_not_the_firmware_landing(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib
) -> None:
    # The firmware's landing switches the motors off when it ends (ADR-0032).
    height = TAKE_OFF_AND_LANDING_TUNING.final_descent_height - TAKE_OFF_AND_LANDING_TUNING.landing_approach_aim_below

    adapter.land()

    assert fake_cflib.calls_since_mark("cf.high_level_commander.land") == []
    assert fake_cflib.calls_since_mark("cf.high_level_commander.go_to") == [
        call(
            0.5,
            -0.25,
            height,
            MOVE_YAW_RAD,
            pytest.approx((1.0 - height) / TAKE_OFF_AND_LANDING_TUNING.landing_approach_speed),
        )
    ]


@pytest.mark.parametrize(
    "take_off_and_landing_tuning", [replace(TAKE_OFF_AND_LANDING_TUNING, landing_approach_speed=UNIQUE_SPEED)]
)
def test_the_landing_approach_goes_at_its_own_speed(adapter: CrazyflieAdapter, fake_cflib: FakeCflib) -> None:
    speed = UNIQUE_SPEED
    height = TAKE_OFF_AND_LANDING_TUNING.final_descent_height - TAKE_OFF_AND_LANDING_TUNING.landing_approach_aim_below

    adapter.land()

    assert fake_cflib.calls_since_mark("cf.high_level_commander.go_to") == [
        call(0.5, -0.25, height, MOVE_YAW_RAD, pytest.approx((1.0 - height) / speed))
    ]


def test_after_an_estimate_that_isnt_finite_the_landing_approach_goes_to_the_last_finite_one(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib
) -> None:
    send_state(fake_cflib, position=Vector3(math.nan, 0.0, 1.0))
    update_from_a_new_snapshot(adapter)
    height = TAKE_OFF_AND_LANDING_TUNING.final_descent_height - TAKE_OFF_AND_LANDING_TUNING.landing_approach_aim_below

    adapter.land()

    assert fake_cflib.calls_since_mark("cf.high_level_commander.go_to") == [
        call(
            0.5,
            -0.25,
            height,
            MOVE_YAW_RAD,
            pytest.approx((1.0 - height) / TAKE_OFF_AND_LANDING_TUNING.landing_approach_speed),
        )
    ]


def test_the_landing_approach_ends_early_when_the_down_range_reaches_the_final_descent_height(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture
) -> None:
    landing_starts = clock.now()
    adapter.land()
    duration = go_to_duration(fake_cflib)

    tick(adapter, clock, fake_cflib, TAKE_OFF_AND_LANDING_TUNING.final_descent_height)

    assert clock.now() < landing_starts + duration
    assert "hasn't reached the final descent height" not in caplog.text
    assert level_setpoints(fake_cflib) == [pytest.approx(-TAKE_OFF_AND_LANDING_TUNING.final_descent_speed)]


def test_the_landing_approach_waits_a_backup_past_the_end_of_its_go_to_for_the_down_range(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture
) -> None:
    # The drone trails the `go_to`, so it is still above the final descent height when the `go_to` ends (ADR-0068).
    still_above = TAKE_OFF_AND_LANDING_TUNING.final_descent_height + 0.05
    landing_starts = clock.now()
    adapter.land()
    backup_ends = landing_starts + go_to_duration(fake_cflib) + TAKE_OFF_AND_LANDING_TUNING.landing_approach_backup_time

    clock.sleep_until(backup_ends - 1.5 * TICK)
    tick(adapter, clock, fake_cflib, still_above)
    assert level_setpoints(fake_cflib) == []
    assert "hasn't reached the final descent height" not in caplog.text

    tick(adapter, clock, fake_cflib, still_above)
    assert level_setpoints(fake_cflib) == [pytest.approx(-TAKE_OFF_AND_LANDING_TUNING.final_descent_speed)]
    assert "hasn't reached the final descent height" in caplog.text


def test_the_down_range_reaching_the_final_descent_height_at_the_backup_time_ends_the_landing_approach_with_no_warning(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture
) -> None:
    landing_starts = clock.now()
    adapter.land()

    clock.sleep_until(
        landing_starts + go_to_duration(fake_cflib) + TAKE_OFF_AND_LANDING_TUNING.landing_approach_backup_time
    )
    tick(adapter, clock, fake_cflib, TAKE_OFF_AND_LANDING_TUNING.final_descent_height)

    assert level_setpoints(fake_cflib) == [pytest.approx(-TAKE_OFF_AND_LANDING_TUNING.final_descent_speed)]
    assert "hasn't reached the final descent height" not in caplog.text


def test_the_landing_approach_does_not_climb_to_its_aim(adapter: CrazyflieAdapter, fake_cflib: FakeCflib) -> None:
    # The estimate already reads below the aim, but the down range says above the final descent height.
    below_the_aim = (
        TAKE_OFF_AND_LANDING_TUNING.final_descent_height - TAKE_OFF_AND_LANDING_TUNING.landing_approach_aim_below - 0.02
    )
    send_state(fake_cflib, position=Vector3(0.5, -0.25, below_the_aim))
    update_from_a_new_snapshot(adapter)

    adapter.land()

    assert fake_cflib.calls_since_mark("cf.high_level_commander.go_to") == [
        call(0.5, -0.25, below_the_aim, MOVE_YAW_RAD, TAKE_OFF_AND_LANDING_TUNING.min_move_duration)
    ]


def test_a_landing_already_at_the_final_descent_height_skips_the_landing_approach(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib
) -> None:
    send_down_range(fake_cflib, TAKE_OFF_AND_LANDING_TUNING.final_descent_height - 0.02)
    update_from_a_new_snapshot(adapter)

    adapter.land()

    assert fake_cflib.calls_since_mark("cf.high_level_commander.go_to") == []
    assert level_setpoints(fake_cflib) == [pytest.approx(-TAKE_OFF_AND_LANDING_TUNING.final_descent_speed)]


def test_a_landing_at_exactly_the_final_descent_height_skips_the_landing_approach(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib
) -> None:
    send_down_range(fake_cflib, TAKE_OFF_AND_LANDING_TUNING.final_descent_height)
    update_from_a_new_snapshot(adapter)

    adapter.land()

    assert fake_cflib.calls_since_mark("cf.high_level_commander.go_to") == []
    assert level_setpoints(fake_cflib) == [pytest.approx(-TAKE_OFF_AND_LANDING_TUNING.final_descent_speed)]


def test_a_landing_1_cm_above_the_final_descent_height_starts_the_landing_approach(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib
) -> None:
    send_down_range(fake_cflib, TAKE_OFF_AND_LANDING_TUNING.final_descent_height + 0.01)
    update_from_a_new_snapshot(adapter)

    adapter.land()

    assert len(landing_approach_moves(fake_cflib)) == 1
    assert level_setpoints(fake_cflib) == []


def test_the_motors_keep_running_when_the_landing_approach_ends_without_touchdown(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib
) -> None:
    land_and_wait_for_the_landing_approach(adapter, clock)

    tick(adapter, clock, fake_cflib, 0.6)  # the height estimate was stale: still well up

    assert not motors_stopped(fake_cflib)
    assert level_setpoints(fake_cflib) == [pytest.approx(-TAKE_OFF_AND_LANDING_TUNING.final_descent_speed)]


def hover(adapter: CrazyflieAdapter) -> None:
    adapter.hover()


def steer(adapter: CrazyflieAdapter) -> None:
    adapter.set_velocity(Vector3(0.2, 0.0, 0.0))


def move(adapter: CrazyflieAdapter) -> None:
    adapter.move_to(Vector3(1.0, 0.0, 1.0), duration=2.0)


@pytest.mark.parametrize("command", [hover, steer, move])
def test_a_new_command_cancels_the_landing_approach(
    adapter: CrazyflieAdapter,
    clock: BoundedSimClock,
    fake_cflib: FakeCflib,
    caplog: pytest.LogCaptureFixture,
    command: Callable[[CrazyflieAdapter], None],
) -> None:
    land_and_wait_for_the_landing_approach(adapter, clock)
    with caplog.at_level(logging.INFO, logger=adapter_module.__package__):
        command(adapter)
    assert "Landing cancelled" in caplog.text

    tick_for(adapter, clock, fake_cflib, TAKE_OFF_AND_LANDING_TUNING.touchdown_hold + TICK, 0.02)

    assert not motors_stopped(fake_cflib)
    assert level_setpoints(fake_cflib) == []


# --- The final descent ----------------------------------------------------------------


def test_the_final_descent_is_level_one_setpoint_each_tick(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib
) -> None:
    land_and_wait_for_the_landing_approach(adapter, clock)

    tick_for(adapter, clock, fake_cflib, 1.0, 0.6)

    assert level_setpoints(fake_cflib) == [pytest.approx(-TAKE_OFF_AND_LANDING_TUNING.final_descent_speed)] * round(
        1.0 / TICK
    )
    assert high_level_descent_moves(fake_cflib) == []
    assert fake_cflib.calls_since_mark("cf.commander.send_notify_setpoint_stop") == []


def test_a_down_range_that_stays_low_stops_the_motors(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib
) -> None:
    land_and_wait_for_the_landing_approach(adapter, clock)

    tick_for(adapter, clock, fake_cflib, TAKE_OFF_AND_LANDING_TUNING.touchdown_hold + TICK, 0.02)

    assert motors_stopped(fake_cflib)


def test_one_low_reading_does_not_stop_the_motors(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib
) -> None:
    land_and_wait_for_the_landing_approach(adapter, clock)

    tick(adapter, clock, fake_cflib, 0.02)
    tick_for(adapter, clock, fake_cflib, TAKE_OFF_AND_LANDING_TUNING.touchdown_hold, 0.6)

    assert not motors_stopped(fake_cflib)


def test_the_final_descent_ends_when_the_floor_is_reached(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib
) -> None:
    land_and_wait_for_the_landing_approach(adapter, clock)
    tick_for(adapter, clock, fake_cflib, 1.0, 0.3)
    assert not motors_stopped(fake_cflib)

    tick_for(adapter, clock, fake_cflib, TAKE_OFF_AND_LANDING_TUNING.touchdown_hold + TICK, 0.03)

    assert motors_stopped(fake_cflib)


def test_a_down_range_lost_mid_descent_keeps_it_level_until_its_time_limit(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib
) -> None:
    land_and_wait_for_the_landing_approach(adapter, clock)
    tick(adapter, clock, fake_cflib, 0.6)
    final_descent_starts = clock.now()

    while not motors_stopped(fake_cflib):
        tick(adapter, clock, fake_cflib, OUT_OF_RANGE)

    # From the highest recent down range, 1.0 m, on the first tick past it.
    time_limit = (
        1.0 / TAKE_OFF_AND_LANDING_TUNING.final_descent_speed + TAKE_OFF_AND_LANDING_TUNING.final_descent_time_margin
    )
    assert time_limit <= clock.now() - final_descent_starts < time_limit + TICK
    assert all(
        speed == pytest.approx(-TAKE_OFF_AND_LANDING_TUNING.final_descent_speed)
        for speed in level_setpoints(fake_cflib)
    )
    assert high_level_descent_moves(fake_cflib) == []


def test_a_short_outlier_does_not_shorten_the_time_limit(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib
) -> None:
    adapter.land()
    approach_ends_at = get_landing_approach_end(adapter._take_off_and_landing)
    tick_for(adapter, clock, fake_cflib, approach_ends_at - clock.now() - TICK, 0.9)
    tick(adapter, clock, fake_cflib, 0.1)  # an outlier, as the final descent starts
    final_descent_starts = clock.now()

    while not motors_stopped(fake_cflib):
        tick(adapter, clock, fake_cflib, OUT_OF_RANGE)

    assert clock.now() >= final_descent_starts + 0.9 / TAKE_OFF_AND_LANDING_TUNING.final_descent_speed


@pytest.mark.parametrize("later_readings", ["correct", "none"])
def test_a_landing_on_a_falsely_low_first_down_range_after_taking_over_never_stops_the_motors_in_the_air(
    clock: BoundedSimClock, fake_cflib: FakeCflib, later_readings: str
) -> None:
    # A rescue landing asks to land on its first tick, so the false reading starts the final descent too.
    height = 1.5  # meters: the highest a flight box can go
    adapter = adapter_on_the_floor(clock, fake_cflib, take_over_flight=True)
    # The helper's drone starts on the floor. This state puts it in the air, where the taken-over flight is.
    send_state(fake_cflib, status=FLYING, position=Vector3(0.5, -0.25, height), velocity=Vector3.ZERO)
    tick(adapter, clock, fake_cflib, 0.1)
    adapter.land()

    while height > 0.05:  # meters: down to just above the floor
        height -= TAKE_OFF_AND_LANDING_TUNING.final_descent_speed * TICK
        tick(adapter, clock, fake_cflib, height if later_readings == "correct" else OUT_OF_RANGE)

        assert not motors_stopped(fake_cflib), f"stopped {height:.2f} m above the floor"


def test_without_a_fresh_down_range_distance_the_final_descent_is_one_high_level_descent_at_the_final_descent_speed(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib
) -> None:
    land_and_wait_for_the_landing_approach(adapter, clock)

    tick_for(adapter, clock, fake_cflib, 1.0, OUT_OF_RANGE)

    assert not motors_stopped(fake_cflib)
    moves = high_level_descent_moves(fake_cflib)
    assert len(moves) == 1
    _, _, z, _, duration = moves[0].args
    assert z == pytest.approx(-TAKE_OFF_AND_LANDING_TUNING.final_descent_speed * duration)
    assert level_setpoints(fake_cflib) == []


@pytest.mark.parametrize(
    "take_off_and_landing_tuning", [replace(TAKE_OFF_AND_LANDING_TUNING, final_descent_speed=UNIQUE_SPEED)]
)
def test_the_level_final_descent_goes_at_its_own_speed(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib
) -> None:
    speed = UNIQUE_SPEED
    land_and_wait_for_the_landing_approach(adapter, clock)

    tick_for(adapter, clock, fake_cflib, 1.0, 0.6)

    assert level_setpoints(fake_cflib) == [pytest.approx(-speed)] * round(1.0 / TICK)


@pytest.mark.parametrize(
    "take_off_and_landing_tuning", [replace(TAKE_OFF_AND_LANDING_TUNING, final_descent_speed=UNIQUE_SPEED)]
)
def test_the_high_level_final_descent_and_its_time_limit_use_the_final_descent_speed(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib
) -> None:
    speed = UNIQUE_SPEED
    land_and_wait_for_the_landing_approach(adapter, clock)

    tick(adapter, clock, fake_cflib, OUT_OF_RANGE)  # the landing approach's backup starts the final descent

    _, _, z, _, duration = high_level_descent_moves(fake_cflib)[0].args
    assert duration == pytest.approx(
        TAKE_OFF_AND_LANDING_TUNING.height_if_unknown / speed + TAKE_OFF_AND_LANDING_TUNING.final_descent_time_margin
    )
    assert z == pytest.approx(-speed * duration)


# The time limit counts from when the final descent starts, so the cases are times past it.
@pytest.mark.parametrize(
    ("time_past_the_limit", "is_past_the_limit"), limit_cases_in_seconds(0.0, crossed_at_the_limit=True)
)
def test_a_failed_down_sensor_still_stops_the_motors_after_the_time_limit(
    adapter: CrazyflieAdapter,
    clock: BoundedSimClock,
    fake_cflib: FakeCflib,
    time_past_the_limit: float,
    is_past_the_limit: bool,
) -> None:
    land_and_wait_for_the_landing_approach(adapter, clock)
    tick(adapter, clock, fake_cflib, OUT_OF_RANGE)  # the landing approach's backup starts the final descent
    # In the order the flight state's functions add them, so it's exact.
    time_limit = (
        TAKE_OFF_AND_LANDING_TUNING.height_if_unknown / TAKE_OFF_AND_LANDING_TUNING.final_descent_speed
        + TAKE_OFF_AND_LANDING_TUNING.final_descent_time_margin
    )
    deadline = clock.now() + time_limit
    while clock.now() + 2 * TICK < deadline:
        tick(adapter, clock, fake_cflib, OUT_OF_RANGE)
    assert not motors_stopped(fake_cflib)

    clock.sleep_until(deadline + time_past_the_limit)
    send_down_range(fake_cflib, OUT_OF_RANGE)
    adapter.update_take_off_and_landing(adapter.take_snapshot(TICK))

    assert motors_stopped(fake_cflib) == is_past_the_limit


def test_a_land_during_the_final_descent_does_not_restart_the_landing(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib
) -> None:
    land_and_wait_for_the_landing_approach(adapter, clock)
    tick(adapter, clock, fake_cflib, 0.2)

    adapter.land()
    tick(adapter, clock, fake_cflib, 0.19)

    assert len(landing_approach_moves(fake_cflib)) == 1  # no new approach back up to the final descent height
    assert level_setpoints(fake_cflib) == [pytest.approx(-TAKE_OFF_AND_LANDING_TUNING.final_descent_speed)] * 2


def test_commands_during_the_final_descent_are_ignored_and_logged_once(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture
) -> None:
    land_and_wait_for_the_landing_approach(adapter, clock)
    tick(adapter, clock, fake_cflib, 0.2)
    fake_cflib.mark_calls()

    with caplog.at_level(logging.INFO, logger=adapter_module.__package__):
        adapter.hover()
        adapter.move_to(Vector3(1.0, 0.0, 1.0), duration=2.0)
        adapter.set_velocity(Vector3(0.2, 0.0, 0.0))
        adapter.take_off(1.5)

    assert fake_cflib.call_names_since_mark() == []
    ignored = [record for record in caplog.records if "ignored during the final descent" in record.getMessage()]
    assert [record.levelno for record in ignored] == [logging.INFO]
    tick_for(adapter, clock, fake_cflib, TAKE_OFF_AND_LANDING_TUNING.touchdown_hold + TICK, 0.02)
    assert motors_stopped(fake_cflib)  # the landing carried on


# --- Logging touchdown ----------------------------------------------------------------


def touchdown_logs(caplog: pytest.LogCaptureFixture) -> list[logging.LogRecord]:
    return [record for record in caplog.records if "Touchdown confirmed" in record.getMessage()]


def test_touchdown_confirmed_right_after_the_landing_approach_is_logged(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO, logger=adapter_module.__package__):
        adapter.land()
        while not motors_stopped(fake_cflib):
            tick(adapter, clock, fake_cflib, 0.02)

    assert not high_level_descent_moves(fake_cflib)
    assert [record.levelno for record in touchdown_logs(caplog)] == [logging.INFO]


def test_touchdown_confirmed_during_the_final_descent_is_logged(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture
) -> None:
    land_and_wait_for_the_landing_approach(adapter, clock)
    tick_for(adapter, clock, fake_cflib, 1.0, 0.3)

    with caplog.at_level(logging.INFO, logger=adapter_module.__package__):
        tick_for(adapter, clock, fake_cflib, TAKE_OFF_AND_LANDING_TUNING.touchdown_hold + TICK, 0.03)

    assert motors_stopped(fake_cflib)
    assert [record.levelno for record in touchdown_logs(caplog)] == [logging.INFO]


def test_a_time_limit_stop_is_not_logged_as_a_confirmed_touchdown(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture
) -> None:
    land_and_wait_for_the_landing_approach(adapter, clock)

    with caplog.at_level(logging.INFO, logger=adapter_module.__package__):
        while not motors_stopped(fake_cflib):
            tick(adapter, clock, fake_cflib, OUT_OF_RANGE)

    assert not touchdown_logs(caplog)


# --- Shutdown -------------------------------------------------------------------------


def test_shutdown_with_a_failed_down_sensor_lands_and_closes_the_link(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib
) -> None:
    send_down_range(fake_cflib, OUT_OF_RANGE)

    adapter.disconnect()

    assert motors_stopped(fake_cflib)
    assert len(fake_cflib.calls_since_mark("close_link")) == 1


def test_the_landing_at_disconnect_drops_its_take_off_and_landing_events(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib
) -> None:
    # No tick step reads them after the disconnect, so they'd wait for nobody (ADR-0121).
    adapter.drain_events()  # the fixture's take-off
    adapter.land()
    assert [event.kind for event in adapter.drain_events()] == [TakeOffAndLandingEventKind.LANDING_APPROACH_STARTED]
    send_down_range(fake_cflib, OUT_OF_RANGE)

    adapter.disconnect()

    assert motors_stopped(fake_cflib)
    assert adapter.drain_events() == ()


def test_a_landing_that_raises_sends_the_firmwares_land_then_the_release_then_closes_only_the_radio_link(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib
) -> None:
    # The last-resort landing (ADR-0084): the drone is possibly still flying (ADR-0038).
    commander = fake_cflib.link.cf.high_level_commander
    commander.go_to.side_effect = OSError("made-up landing error")
    land_times: list[float] = []
    close_times: list[float] = []

    def record_the_land_time(absolute_height_m: float, duration_s: float) -> None:
        land_times.append(clock.now())

    commander.land.side_effect = record_the_land_time
    fake_cflib.radio_link.close.side_effect = lambda: close_times.append(clock.now())

    with pytest.raises(OSError, match="made-up landing error"):  # the first error reaches the program
        adapter.disconnect()

    assert fake_cflib.calls_since_mark("cf.high_level_commander.land") == [call(0.0, LAST_RESORT_LANDING_DURATION)]
    calls = fake_cflib.call_names_since_mark()
    land = calls.index("cf.high_level_commander.land")
    assert land < calls.index("cf.commander.send_notify_setpoint_stop", land) < calls.index("cf.link.close")
    assert close_times == [pytest.approx(land_times[0] + LAST_RESORT_LANDING_DURATION)]  # the link stays open
    assert len(fake_cflib.calls_since_mark("cf.link.close")) == 1
    assert fake_cflib.calls_since_mark("close_link") == []  # cflib's close sends a zero-thrust setpoint
    assert fake_cflib.calls_since_mark("cf.commander.send_setpoint") == []
    assert fake_cflib.calls_since_mark("cf.param.set_value") == []  # no silence after a failed landing


@pytest.mark.parametrize(
    "take_off_and_landing_tuning", [replace(TAKE_OFF_AND_LANDING_TUNING, last_resort_landing_speed=UNIQUE_SPEED)]
)
def test_the_last_resort_landing_takes_its_fixed_time_from_its_own_speed(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib
) -> None:
    speed = UNIQUE_SPEED
    fake_cflib.link.cf.high_level_commander.go_to.side_effect = OSError("made-up landing error")

    with pytest.raises(OSError, match="made-up landing error"):
        adapter.disconnect()

    assert fake_cflib.calls_since_mark("cf.high_level_commander.land") == [
        call(0.0, pytest.approx(TAKE_OFF_AND_LANDING_TUNING.height_if_unknown / speed))
    ]


def test_the_last_resort_landing_itself_closes_the_radio_link_before_disconnect_cleans_up(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib, monkeypatch: pytest.MonkeyPatch
) -> None:
    # disconnect()'s cleanup closes only the radio link too: this checks that the last resort closed it first
    # (ADR-0084).
    fake_cflib.link.cf.high_level_commander.go_to.side_effect = OSError("made-up landing error")
    radio_link_closes_at_the_cleanup: list[int] = []
    close_link = adapter._close_link

    def record_then_close_the_link() -> None:
        radio_link_closes_at_the_cleanup.append(len(fake_cflib.calls_since_mark("cf.link.close")))
        close_link()

    monkeypatch.setattr(adapter, "_close_link", record_then_close_the_link)

    with pytest.raises(OSError, match="made-up landing error"):
        adapter.disconnect()

    assert radio_link_closes_at_the_cleanup == [1]


def test_an_error_in_the_last_resort_is_logged_not_raised_and_the_radio_link_still_closes(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture
) -> None:
    commander = fake_cflib.link.cf.high_level_commander
    commander.go_to.side_effect = OSError("made-up landing error")
    commander.land.side_effect = OSError("made-up error in the last resort")

    with pytest.raises(OSError, match="made-up landing error"):
        adapter.disconnect()

    assert "The last-resort landing wasn't sent" in caplog.text
    # Released alone, the firmware's motors-off setpoint would get through (ADR-0084).
    assert fake_cflib.calls_since_mark("cf.commander.send_notify_setpoint_stop") == []
    assert len(fake_cflib.calls_since_mark("cf.link.close")) == 1
    assert fake_cflib.calls_since_mark("close_link") == []


def test_a_release_that_raises_in_the_last_resort_is_logged_and_the_link_stays_open_for_the_land(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture
) -> None:
    crazyflie = fake_cflib.link.cf
    crazyflie.high_level_commander.go_to.side_effect = OSError("made-up landing error")
    land_times: list[float] = []
    close_times: list[float] = []

    def record_the_land_time(absolute_height_m: float, duration_s: float) -> None:
        land_times.append(clock.now())

    def fail_the_release_after_the_land(*args: object, **kwargs: object) -> None:
        if land_times:  # our own landing may release before it
            raise OSError("made-up error in the release")

    crazyflie.high_level_commander.land.side_effect = record_the_land_time
    crazyflie.commander.send_notify_setpoint_stop.side_effect = fail_the_release_after_the_land
    fake_cflib.radio_link.close.side_effect = lambda: close_times.append(clock.now())

    with pytest.raises(OSError, match="made-up landing error"):
        adapter.disconnect()

    assert "The last-resort landing was sent, but the setpoint priority wasn't released" in caplog.text
    assert "The last-resort landing wasn't sent" not in caplog.text
    assert close_times == [pytest.approx(land_times[0] + LAST_RESORT_LANDING_DURATION)]  # the land isn't cut off
    assert len(fake_cflib.calls_since_mark("cf.link.close")) == 1
    assert fake_cflib.calls_since_mark("close_link") == []


def test_an_error_while_disconnecting_a_drone_on_the_floor_gets_no_last_resort(
    clock: BoundedSimClock, fake_cflib: FakeCflib
) -> None:
    # A take-off that never left the floor, then a land that just stopped the motors: the take-off block still runs.
    adapter = crazyflie_adapter_with_defaults(clock, is_take_off_log_enabled=True)
    adapter.connect()
    update_from_a_new_snapshot(adapter)
    adapter.take_off(1.0)
    clock.advance(TAKE_OFF_AND_LANDING_TUNING.take_off_status_grace + TICK)
    send_state(fake_cflib, status=ON_THE_FLOOR)
    update_from_a_new_snapshot(adapter)
    fake_cflib.mark_calls()
    adapter.land()
    assert motors_stopped(fake_cflib)
    assert fake_cflib.is_running("take_off")
    fake_cflib.link.log_block_take_off.stop.side_effect = OSError("made-up error stopping the take-off block")

    with pytest.raises(OSError, match="made-up error stopping the take-off block"):
        adapter.disconnect()

    assert fake_cflib.calls_since_mark("cf.high_level_commander.land") == []


def test_shutdown_during_a_landing_does_not_restart_it_and_keeps_the_level_stream_going(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib
) -> None:
    land_and_wait_for_the_landing_approach(adapter, clock)
    tick(adapter, clock, fake_cflib, 0.6)

    adapter.disconnect()

    assert len(landing_approach_moves(fake_cflib)) == 1
    assert len(level_setpoints(fake_cflib)) > 1
    assert motors_stopped(fake_cflib)


def test_shutdown_that_confirms_touchdown_on_its_first_pass_stops_the_motors_once(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib
) -> None:
    land_and_wait_for_the_landing_approach(adapter, clock)
    tick_for(adapter, clock, fake_cflib, TAKE_OFF_AND_LANDING_TUNING.touchdown_hold - TICK, 0.02)
    assert not motors_stopped(fake_cflib)
    clock.advance(3 * TICK)  # the touchdown hold is over by the first pass's snapshot
    send_down_range(fake_cflib, 0.02)

    adapter.disconnect()

    assert len(fake_cflib.calls_since_mark("cf.high_level_commander.stop")) == 1


def test_disconnects_waits_measure_each_snapshots_dt_start_to_start_as_the_tick_loop_does(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Both the landing at disconnect and the wait for not flying; the first pass counts from the latest tick's
    snapshot (ADR-0105). Each pass's work takes a little time, so a nominal period would be off."""
    land_and_wait_for_the_landing_approach(adapter, clock)
    latest = adapter._take_off_and_landing.snapshot
    assert latest is not None
    clock.advance(0.3)  # a pause between the last tick and disconnect()
    passes: list[tuple[float, float]] = []  # (when, dt)
    take_snapshot = adapter.take_snapshot

    def take_snapshot_and_work(dt: float) -> Snapshot:
        passes.append((clock.now(), dt))
        snapshot = take_snapshot(dt)
        clock.advance(WORK_TIME)
        return snapshot

    monkeypatch.setattr(adapter, "take_snapshot", take_snapshot_and_work)

    adapter.disconnect()

    assert motors_stopped(fake_cflib)
    starts = [latest.time, *(when for when, _ in passes)]
    assert [dt for _, dt in passes] == pytest.approx([later - earlier for earlier, later in itertools.pairwise(starts)])


def test_the_landing_at_disconnects_passes_start_a_tick_apart_however_long_each_takes(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib, monkeypatch: pytest.MonkeyPatch
) -> None:
    """As ticks do, so each pass's work doesn't stretch the gaps in the setpoint stream (ADR-0105)."""
    land_and_wait_for_the_landing_approach(adapter, clock)
    starts: list[float] = []
    update = adapter._take_off_and_landing.update

    def update_and_work(snapshot: Snapshot) -> None:
        starts.append(snapshot.time)
        update(snapshot)
        clock.advance(WORK_TIME)

    monkeypatch.setattr(adapter._take_off_and_landing, "update", update_and_work)

    adapter.disconnect()

    assert motors_stopped(fake_cflib)
    assert len(starts) > 2
    gaps = [later - earlier for earlier, later in itertools.pairwise(starts)]
    assert gaps == pytest.approx([LANDING_AT_DISCONNECT_PASS_PERIOD] * len(gaps))


def test_the_landing_at_disconnect_of_a_flight_taken_over_before_any_tick_gives_its_first_pass_a_dt_of_0(
    clock: BoundedSimClock, fake_cflib: FakeCflib, monkeypatch: pytest.MonkeyPatch
) -> None:
    """No update was given a snapshot, so there's no earlier pass to count from: 0.0, as on the first tick
    (ADR-0105)."""
    adapter = adapter_on_the_floor(clock, fake_cflib, take_over_flight=True)
    send_state(fake_cflib, status=ON_THE_FLOOR, position=Vector3(0.5, -0.25, 0.0), velocity=Vector3.ZERO)
    dts: list[float] = []
    take_snapshot = adapter.take_snapshot

    def take_snapshot_noting_its_dt(dt: float) -> Snapshot:
        dts.append(dt)
        return take_snapshot(dt)

    monkeypatch.setattr(adapter, "take_snapshot", take_snapshot_noting_its_dt)
    clock.advance(0.3)  # time since connect(), which the first dt mustn't count

    adapter.disconnect()

    assert dts[0] == 0.0


def test_shutdown_after_our_own_stop_does_not_land_again(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib
) -> None:
    land_and_wait_for_the_landing_approach(adapter, clock)
    tick_for(adapter, clock, fake_cflib, TAKE_OFF_AND_LANDING_TUNING.touchdown_hold + TICK, 0.02)
    assert motors_stopped(fake_cflib)
    # The supervisor keeps saying flying for 2 s after the motors stop.
    send_state(fake_cflib, status=FLYING)

    adapter.disconnect()

    assert len(landing_approach_moves(fake_cflib)) == 1  # only the first landing
    assert len(fake_cflib.calls_since_mark("close_link")) == 1


# --- Closing the link after a motor stop (ADR-0058) -------------------------------------

LOCKED = DroneStatus(is_armed=False, is_flying=False, is_crashed=False, is_tumbled=False, can_arm=False, is_locked=True)


def land_until_the_motors_stop(adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib) -> float:
    """Land and tick until touchdown stops the motors. Returns when they stopped."""
    land_and_wait_for_the_landing_approach(adapter, clock)
    tick_for(adapter, clock, fake_cflib, TAKE_OFF_AND_LANDING_TUNING.touchdown_hold + TICK, 0.02)
    assert motors_stopped(fake_cflib)
    return clock.now()


def stream_status_while_waiting(
    fake_cflib: FakeCflib, clock: BoundedSimClock, *, after: float, status: DroneStatus
) -> None:
    """From now on, every packet carries a status: flying, then `status` from `after` seconds on. The drone streams
    after every wait."""
    changes_at = clock.now() + after

    def write_the_status() -> None:
        fake_cflib.samples["state"]["supervisor.info"] = status_flags(FLYING if clock.now() < changes_at else status)

    fake_cflib.before_each_packet = write_the_status


def record_link_close_time(clock: BoundedSimClock, fake_cflib: FakeCflib) -> list[float]:
    closed_at: list[float] = []
    fake_cflib.link.close_link.side_effect = lambda: closed_at.append(clock.now())
    return closed_at


NO_WAIT_AFTER_THE_SILENCE = replace(LINK_TUNING, wait_after_silence=0.0)
"""No wait after the silence (ADR-0085), so the wait for not flying starts when `disconnect()` does."""


def test_the_motor_stop_at_touchdown_releases_the_setpoint_priority_last(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib
) -> None:
    # First flight 2's lock: the level final descent's stop setpoint, never released.
    land_until_the_motors_stop(adapter, clock, fake_cflib)

    calls = fake_cflib.call_names_since_mark()
    release = calls.index("cf.commander.send_notify_setpoint_stop")
    assert calls.index("cf.commander.send_stop_setpoint") < release
    assert calls.index("cf.high_level_commander.stop") < release


def test_shutdown_after_a_motor_stop_waits_until_the_drone_reports_not_flying(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib
) -> None:
    # cflib's close sends a zero-thrust setpoint, which locks a drone that still counts as flying.
    stopped_at = land_until_the_motors_stop(adapter, clock, fake_cflib)
    stream_status_while_waiting(fake_cflib, clock, after=2.0, status=ON_THE_FLOOR)
    closed_at = record_link_close_time(clock, fake_cflib)

    adapter.disconnect()

    assert closed_at == [pytest.approx(stopped_at + 2.0, abs=WAIT_SLICE)]


@pytest.mark.parametrize("link_tuning", [NO_WAIT_AFTER_THE_SILENCE], ids=["no wait after the silence"])
def test_shutdown_waits_no_longer_than_its_time_limit_and_warns(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture
) -> None:
    stopped_at = land_until_the_motors_stop(adapter, clock, fake_cflib)
    stream_status_while_waiting(fake_cflib, clock, after=math.inf, status=ON_THE_FLOOR)
    closed_at = record_link_close_time(clock, fake_cflib)

    with caplog.at_level(logging.WARNING, logger=adapter_module.__package__):
        adapter.disconnect()

    assert closed_at == [pytest.approx(stopped_at + LINK_TUNING.not_flying_time_limit)]
    assert "didn't report not flying" in caplog.text


@pytest.mark.parametrize("link_tuning", [NO_WAIT_AFTER_THE_SILENCE], ids=["no wait after the silence"])
@pytest.mark.parametrize(("status_age", "is_stale"), limit_cases_in_seconds(READING_LIMITS.stale_after))
def test_a_not_flying_status_ends_the_wait_until_its_age_limit(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib, status_age: float, is_stale: bool
) -> None:
    # Sent once, never refreshed: the link may have gone quiet. Still fresh at exactly its age limit (ADR-0081); once
    # stale, the wait runs to its time limit.
    land_until_the_motors_stop(adapter, clock, fake_cflib)
    skip_to_a_whole_second(clock)
    send_state(fake_cflib, status=ON_THE_FLOOR)
    fake_cflib.muted_blocks.add("state")
    clock.advance(status_age)
    closed_at = record_link_close_time(clock, fake_cflib)
    started_at = clock.now()

    adapter.disconnect()

    assert closed_at == [pytest.approx(started_at + LINK_TUNING.not_flying_time_limit) if is_stale else started_at]


def test_shutdown_reports_a_locked_drone(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture
) -> None:
    land_until_the_motors_stop(adapter, clock, fake_cflib)
    stream_status_while_waiting(fake_cflib, clock, after=2.0, status=LOCKED)

    with caplog.at_level(logging.WARNING, logger=adapter_module.__package__):
        adapter.disconnect()

    assert "locked" in caplog.text
    assert len(fake_cflib.calls_since_mark("close_link")) == 1


def test_shutdown_without_a_motor_stop_does_not_wait_for_not_flying(
    clock: BoundedSimClock, fake_cflib: FakeCflib
) -> None:
    # Never flown, and no fresh status: a wait for not flying would run out its whole time limit.
    adapter = adapter_on_the_floor(clock, fake_cflib, link_tuning=NO_WAIT_AFTER_THE_SILENCE)
    fake_cflib.muted_blocks.add("state")
    clock.advance(READING_LIMITS.stale_after + TICK)
    closed_at = record_link_close_time(clock, fake_cflib)
    started_at = clock.now()

    adapter.disconnect()

    assert closed_at == [started_at]


@pytest.mark.parametrize("link_tuning", [NO_WAIT_AFTER_THE_SILENCE], ids=["no wait after the silence"])
@pytest.mark.parametrize("takes_off_again", [False, True], ids=["with no new take-off", "after another take-off"])
def test_shutdown_after_an_emergency_stop_does_not_wait_for_an_earlier_motor_stop(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib, takes_off_again: bool
) -> None:
    # The wait keeps the link's close from locking the drone, and an emergency stop has already locked it. With no
    # fresh status, a wait would run out its whole time limit.
    land_until_the_motors_stop(adapter, clock, fake_cflib)
    if takes_off_again:
        adapter.take_off(1.0)
    adapter.emergency_stop()
    fake_cflib.muted_blocks.add("state")
    clock.advance(READING_LIMITS.stale_after + TICK)
    closed_at = record_link_close_time(clock, fake_cflib)
    started_at = clock.now()

    adapter.disconnect()

    assert closed_at == [started_at]


# --- Whether the drone is possibly flying (ADR-0039) ---------------------------------------


def test_land_on_the_floor_just_stops_the_motors(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib
) -> None:
    # Armed, but the status says on the floor, and the take-off grace is long over.
    clock.advance(TAKE_OFF_AND_LANDING_TUNING.take_off_status_grace + TICK)
    send_state(fake_cflib, status=ON_THE_FLOOR)
    update_from_a_new_snapshot(adapter)

    adapter.land()

    assert fake_cflib.calls_since_mark("cf.high_level_commander.go_to") == []
    assert motors_stopped(fake_cflib)


def test_land_after_our_own_stop_does_not_land_again(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib
) -> None:
    land_and_wait_for_the_landing_approach(adapter, clock)
    tick_for(adapter, clock, fake_cflib, TAKE_OFF_AND_LANDING_TUNING.touchdown_hold + TICK, 0.02)
    assert motors_stopped(fake_cflib)
    # The supervisor keeps saying flying for 2 s after the motors stop, but a
    # move down now would spin the motors up on the floor.
    send_state(fake_cflib, status=FLYING)
    update_from_a_new_snapshot(adapter)

    adapter.land()

    assert len(landing_approach_moves(fake_cflib)) == 1  # only the first landing


def test_after_our_own_stop_the_drone_isnt_flying_while_the_status_still_says_flying(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib
) -> None:
    land_and_wait_for_the_landing_approach(adapter, clock)
    assert is_possibly_flying_this_tick(tick_context_with_defaults(adapter, TICK))
    tick_for(adapter, clock, fake_cflib, TAKE_OFF_AND_LANDING_TUNING.touchdown_hold + TICK, 0.02)
    assert motors_stopped(fake_cflib)
    send_state(fake_cflib, status=FLYING)

    # So the safety pre-check skips the flow (ADR-0060).
    assert not is_possibly_flying_this_tick(tick_context_with_defaults(adapter, TICK))


def test_each_tick_judges_whether_the_drone_is_possibly_flying_on_its_own_snapshots_status_and_time(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib
) -> None:
    # Not on the snapshot take-off and landing keeps from the last update (ADR-0104).
    clock.advance(TAKE_OFF_AND_LANDING_TUNING.take_off_status_grace + TICK)
    send_state(fake_cflib, status=ON_THE_FLOOR)  # fresh, after the take-off grace
    on_the_floor = tick_context_with_defaults(adapter, TICK)
    adapter.update_take_off_and_landing(on_the_floor.snapshot)
    clock.advance(READING_LIMITS.stale_after + TICK)  # then the status stream stalls

    assert not is_possibly_flying_this_tick(on_the_floor)
    assert is_possibly_flying_this_tick(tick_context_with_defaults(adapter, TICK))  # unsure, so flying (ADR-0039)


@pytest.mark.parametrize(("status_age", "is_stale"), limit_cases_in_seconds(READING_LIMITS.stale_after))
def test_an_on_the_floor_status_counts_until_its_age_limit_so_land_just_stops_the_motors(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib, status_age: float, is_stale: bool
) -> None:
    # Still fresh at exactly its age limit (ADR-0081), after the take-off grace. Once the status stream has stalled
    # past it, the drone is possibly flying: landing is safe, stopping the motors could drop it.
    clock.advance(TAKE_OFF_AND_LANDING_TUNING.take_off_status_grace)
    skip_to_a_whole_second(clock)
    send_state(fake_cflib, status=ON_THE_FLOOR)
    clock.advance(status_age)
    update_from_a_new_snapshot(adapter)

    adapter.land()

    assert len(landing_approach_moves(fake_cflib)) == (1 if is_stale else 0)
    assert motors_stopped(fake_cflib) == (not is_stale)


# --- A lost link (ADR-0084, ADR-0086) -------------------------------------------------

HANDED_TO_CFLIB = (
    "cf.high_level_commander.",
    "cf.commander.",
    "cf.supervisor.",
    "cf.param.set_value",
    "cf.send_packet",
)
"""The calls that hand cflib a command, a packet or a parameter write."""


def handed_to_cflib(fake_cflib: FakeCflib) -> int:
    """How many commands, packets and parameter writes the adapter has handed to cflib since the mark."""
    return sum(name.startswith(HANDED_TO_CFLIB) for name in fake_cflib.call_names_since_mark())


def test_a_link_lost_after_the_ticks_snapshot_raises_at_the_next_snapshot_not_in_the_rest_of_the_tick(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture
) -> None:
    # ADR-0086: every tick starts with a snapshot, so only `take_snapshot()` checks.
    snapshot = adapter.take_snapshot(TICK)
    fake_cflib.lose_the_link()

    with caplog.at_level(logging.WARNING, logger=adapter_module.__package__):
        adapter.update_take_off_and_landing(snapshot)
        adapter.hover()  # sent to cflib, which drops it with no link
        adapter.chirp()

    assert fake_cflib.calls_since_mark("cf.param.set_value") == []  # cflib would raise: it forgets the parameter list
    assert "Buzzer command not sent: the link is closed. Warned once per streak." in caplog.messages
    with pytest.raises(ConnectionError, match="The radio link to the drone was lost: Too many packets lost"):
        adapter.take_snapshot(TICK)


def test_after_a_lost_link_in_flight_disconnect_closes_without_landing_and_says_the_drone_is_possibly_still_flying(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture
) -> None:
    fake_cflib.lose_the_link()
    with pytest.raises(ConnectionError):
        adapter.take_snapshot(TICK)  # the tick's call

    with caplog.at_level(logging.ERROR, logger=adapter_module.__package__):
        adapter.disconnect()  # the tick's error is on its way: no second one

    assert handed_to_cflib(fake_cflib) == 0  # no landing, no silence
    assert fake_cflib.calls_since_mark("close_link") == []
    assert caplog.messages[-1] == (
        "Closing without landing: the link is lost and the drone is possibly still flying. "
        "Run the rescue landing, or tools/emergency_stop.py with something soft under the drone."
    )


def test_a_landing_in_flight_after_a_lost_link_raises_at_the_next_snapshot_not_at_once(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib
) -> None:
    # ADR-0104: `land()` decides from the tick's snapshot and takes none of its own, so like every other command it
    # doesn't check the link (ADR-0086).
    fake_cflib.lose_the_link()

    adapter.land()  # sent to cflib, which drops it with no link

    with pytest.raises(ConnectionError, match="The radio link to the drone was lost: Too many packets lost"):
        adapter.take_snapshot(TICK)


def test_a_link_lost_since_the_last_snapshot_makes_disconnect_raise_so_the_run_ends_with_an_error(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib
) -> None:
    fake_cflib.lose_the_link()

    with pytest.raises(ConnectionError, match="Too many packets lost"):
        adapter.disconnect()

    assert handed_to_cflib(fake_cflib) == 0


def test_a_link_lost_on_the_floor_says_the_drone_wasnt_flying(
    clock: BoundedSimClock, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture
) -> None:
    adapter = adapter_on_the_floor(clock, fake_cflib)
    fake_cflib.lose_the_link()

    with caplog.at_level(logging.ERROR, logger=adapter_module.__package__), pytest.raises(ConnectionError):
        adapter.disconnect()

    assert caplog.messages[-1] == "Closing without landing: the link is lost. The drone wasn't flying."


def lose_the_link_while_waiting(
    clock: BoundedSimClock, fake_cflib: FakeCflib, monkeypatch: pytest.MonkeyPatch, *, after: float = -math.inf
) -> None:
    """From now on, every wait that ends after `after` loses the link as it ends: by default, every wait."""
    sleep_until = clock.sleep_until

    def sleep_and_lose_the_link(deadline: float) -> None:
        sleep_until(deadline)
        if clock.now() > after:
            fake_cflib.lose_the_link()

    monkeypatch.setattr(clock, "sleep_until", sleep_and_lose_the_link)


def test_a_link_lost_while_disconnect_lands_stops_its_wait_with_no_last_resort(
    adapter: CrazyflieAdapter,
    clock: BoundedSimClock,
    fake_cflib: FakeCflib,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    lose_the_link_while_waiting(clock, fake_cflib, monkeypatch)

    with caplog.at_level(logging.ERROR, logger=adapter_module.__package__), pytest.raises(ConnectionError):
        adapter.disconnect()

    assert len(landing_approach_moves(fake_cflib)) == 1  # the landing had started
    assert fake_cflib.calls_since_mark("cf.high_level_commander.land") == []
    assert "is possibly still flying" in caplog.messages[-1]


def test_a_link_lost_while_waiting_for_not_flying_stops_the_wait_at_once(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib, monkeypatch: pytest.MonkeyPatch
) -> None:
    land_until_the_motors_stop(adapter, clock, fake_cflib)
    send_state(fake_cflib, status=FLYING)  # the status still says flying for 2 s after the motors stop
    started_at = clock.now()
    wait_after_the_silence_ends_at = started_at + LINK_TUNING.wait_after_silence
    lose_the_link_while_waiting(clock, fake_cflib, monkeypatch, after=wait_after_the_silence_ends_at)

    with pytest.raises(ConnectionError):
        adapter.disconnect()

    # One slice of the wait for not flying, not LINK_TUNING.not_flying_time_limit.
    assert clock.now() == pytest.approx(wait_after_the_silence_ends_at + WAIT_SLICE)


# --- The buzzer's silence at shutdown (ADR-0083, ADR-0085) ------------------------------


def test_shutdown_silences_the_buzzer_after_the_landing(adapter: CrazyflieAdapter, fake_cflib: FakeCflib) -> None:
    adapter.disconnect()

    assert fake_cflib.calls_since_mark("cf.param.set_value") == [call("sound.effect", 0)]
    calls = fake_cflib.call_names_since_mark()
    assert calls.index("cf.high_level_commander.stop") < calls.index("cf.param.set_value")


def test_shutdown_keeps_the_link_open_for_the_wait_after_the_silence_with_no_warning(
    clock: BoundedSimClock, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture
) -> None:
    adapter = adapter_on_the_floor(clock, fake_cflib)
    fake_cflib.reports_written_values = False  # the drone never answers a write, and nothing waits for an answer
    written_at: list[float] = []
    write = fake_cflib.link.cf.param.set_value.side_effect

    def record_the_write(complete_name: str, value: object) -> None:
        written_at.append(clock.now())
        write(complete_name, value)

    fake_cflib.link.cf.param.set_value.side_effect = record_the_write
    closed_at = record_link_close_time(clock, fake_cflib)
    caplog.clear()  # connect()'s own log lines

    with caplog.at_level(logging.WARNING, logger=adapter_module.__package__):
        adapter.disconnect()

    assert len(written_at) == 1
    assert closed_at == [pytest.approx(written_at[0] + LINK_TUNING.wait_after_silence)]
    assert caplog.messages == []


def test_a_drone_without_the_buzzers_parameter_gets_a_warning_and_no_wait(
    clock: BoundedSimClock, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture
) -> None:
    adapter = adapter_on_the_floor(clock, fake_cflib)

    def fail_the_write(complete_name: str, value: object) -> None:
        raise KeyError(f"{complete_name} not in param TOC")  # cflib's error (facts register)

    fake_cflib.link.cf.param.set_value.side_effect = fail_the_write
    closed_at = record_link_close_time(clock, fake_cflib)
    started_at = clock.now()
    caplog.clear()  # connect()'s own log lines

    with caplog.at_level(logging.WARNING, logger=adapter_module.__package__):
        adapter.disconnect()

    assert closed_at == [started_at]
    assert caplog.messages == ["Buzzer not silenced: the drone has no sound.effect parameter."]


@pytest.mark.parametrize("has_stopped_motors", [False, True], ids=["no motor stop", "after a motor stop"])
def test_a_link_lost_at_the_silence_still_ends_the_run_with_an_error(
    has_stopped_motors: bool, clock: BoundedSimClock, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture
) -> None:
    # The status on the floor stays fresh, so a wait for not flying would end at once.
    adapter = adapter_on_the_floor(clock, fake_cflib)
    if has_stopped_motors:
        update_from_a_new_snapshot(adapter)
        adapter.land()  # on the floor: just stops the motors
        assert motors_stopped(fake_cflib)
    write = fake_cflib.link.cf.param.set_value.side_effect

    def lose_the_link_at_the_write(complete_name: str, value: object) -> None:
        fake_cflib.lose_the_link()
        write(complete_name, value)  # raises KeyError: cflib forgets the parameter list too

    fake_cflib.link.cf.param.set_value.side_effect = lose_the_link_at_the_write

    with (
        caplog.at_level(logging.WARNING, logger=adapter_module.__package__),
        pytest.raises(ConnectionError, match="The radio link to the drone was lost: Too many packets lost"),
    ):
        adapter.disconnect()

    assert "Buzzer not silenced: the link is closed." in caplog.messages
    assert "Closing without landing: the link is lost. The drone wasn't flying." in caplog.messages
