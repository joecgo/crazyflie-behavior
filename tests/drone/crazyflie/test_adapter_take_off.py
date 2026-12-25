"""The Crazyflie adapter's take-off: the initial climb through the bad-flow zone (ADR-0048, ADR-0049, ADR-0056,
ADR-0077), against the shared fake cflib (`tests/fake_cflib.py`).

States no drone packet can produce are tested on take-off and landing itself, in `test_take_off_and_landing.py`.

Each test checks what the adapter would send to a real drone.
"""

# pyright: reportPrivateUsage=false

import itertools
import logging
import math
import struct
from collections.abc import Callable
from dataclasses import replace
from unittest.mock import call

import pytest
from tests.default_tuning import (
    DRONE_PROFILE,
    READING_LIMITS,
    TAKE_OFF_AND_LANDING_TUNING,
    crazyflie_adapter_with_defaults,
    tick_context_with_defaults,
)
from tests.drone.crazyflie.adapter_test_helpers import send_down_range, send_state, update_from_a_new_snapshot
from tests.fake_cflib import FakeCflib, StreamingSimClock

from crazyflie_behavior.drone.crazyflie import adapter as adapter_module
from crazyflie_behavior.drone.crazyflie.adapter import LANDING_AT_DISCONNECT_PASS_PERIOD, CrazyflieAdapter
from crazyflie_behavior.drone.crazyflie.commands import MOVE_YAW_RAD
from crazyflie_behavior.drone.crazyflie.conversions import OUT_OF_RANGE_THRESHOLD_MM, make_alt_hold_packet_data
from crazyflie_behavior.flight_state import is_in_initial_climb
from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.snapshot import DroneStatus
from crazyflie_behavior.take_off_and_landing_tuning import TakeOffAndLandingTuning

TICK = 0.05
CLIMB_STEP = TAKE_OFF_AND_LANDING_TUNING.initial_climb_speed * TICK
"""Meters climbed per tick."""
WORK_TIME = 0.02
"""Seconds of a tick's work time before its commands: an age taken from the clock then would be this much older."""
OUT_OF_RANGE = OUT_OF_RANGE_THRESHOLD_MM / 1000.0
"""Meters: a down range the Flow deck reports as out of range, so no distance."""
FLYING = DroneStatus(is_armed=True, is_flying=True, is_crashed=False, is_tumbled=False, can_arm=False, is_locked=False)
ON_THE_FLOOR = DroneStatus(
    is_armed=True, is_flying=False, is_crashed=False, is_tumbled=False, can_arm=False, is_locked=False
)
START = 10.0
GIVE_UP_AFTER = 30.0
"""Simulated seconds after which a test fails instead of waiting forever."""
GIVE_UP_AFTER_TICKS = round(GIVE_UP_AFTER / TICK)


class BoundedSimClock(StreamingSimClock):
    """A streaming sim clock that fails the test if a loop keeps waiting past GIVE_UP_AFTER.

    With pytest.fail, which raises a BaseException that the landing at disconnect lets through: it catches an
    AssertionError and runs the last-resort landing."""

    def sleep_until(self, deadline: float) -> None:
        if deadline > START + GIVE_UP_AFTER:
            pytest.fail(f"still waiting at t={deadline:.1f} s: the motors never stopped")
        super().sleep_until(deadline)


@pytest.fixture
def clock(fake_cflib: FakeCflib) -> BoundedSimClock:
    return BoundedSimClock(fake_cflib, start=START)


@pytest.fixture
def take_off_and_landing_tuning() -> TakeOffAndLandingTuning:
    """The adapter's take-off and landing group. A test that needs another value parametrizes this fixture."""
    return TAKE_OFF_AND_LANDING_TUNING


@pytest.fixture
def adapter(
    clock: BoundedSimClock, fake_cflib: FakeCflib, take_off_and_landing_tuning: TakeOffAndLandingTuning
) -> CrazyflieAdapter:
    """A connected adapter after its first tick's update, on the floor. The calls a test checks start here."""
    adapter = crazyflie_adapter_with_defaults(clock, take_off_and_landing_tuning=take_off_and_landing_tuning)
    adapter.connect()
    update_from_a_new_snapshot(adapter)
    fake_cflib.mark_calls()
    return adapter


def level_setpoints(fake_cflib: FakeCflib) -> list[float]:
    """The vertical speed of each level setpoint sent, in order (meters per second, up). connect() sends none."""
    return [struct.unpack("<Bffff", sent.args[0].data)[4] for sent in fake_cflib.link.cf.send_packet.call_args_list]


def climb_tick(
    adapter: CrazyflieAdapter,
    clock: BoundedSimClock,
    fake_cflib: FakeCflib,
    height: float,
    *,
    horizontal_speed: float = 0.0,
    down: float | None = None,
    x: float = 0.5,
    velocity_uncertainty: float = 0.01,
    at: float | None = None,
) -> None:
    """One tick of the initial climb: the drone sends a packet of the state block at `height` and a down-range
    packet, then the adapter updates.

    `down`: the down range in meters; None means equal to the height.
    `velocity_uncertainty`: m/s; the default means flow is arriving.
    `at`: the tick's time; None means one tick after the last.
    """
    last_tick = clock.now()
    if at is None:
        clock.advance(TICK)
    else:
        clock.sleep_until(at)
    send_state(
        fake_cflib,
        status=FLYING,
        position=Vector3(x, -0.25, height),
        velocity=Vector3(horizontal_speed, 0.0, TAKE_OFF_AND_LANDING_TUNING.initial_climb_speed),
    )
    send_down_range(fake_cflib, height if down is None else down, velocity_uncertainty=velocity_uncertainty)
    adapter.update_take_off_and_landing(adapter.take_snapshot(clock.now() - last_tick))


def skip_to_a_whole_second(adapter: CrazyflieAdapter, clock: BoundedSimClock) -> None:
    """Move the clock to the next whole second and update there, so a time limit counted from that snapshot adds up
    exactly."""
    clock.sleep_until(math.floor(clock.now()) + 1.0)
    update_from_a_new_snapshot(adapter)


def climb_until_handed_over(adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib) -> list[float]:
    """Tick the initial climb with good flow until it hands over. Returns the height of each tick."""
    heights: list[float] = []
    while adapter._take_off_and_landing.is_in_initial_climb:
        if len(heights) > GIVE_UP_AFTER_TICKS:
            pytest.fail("the initial climb never handed over")
        heights.append((len(heights) + 1) * CLIMB_STEP)
        climb_tick(adapter, clock, fake_cflib, heights[-1])
    return heights


def climb_until_it_lands(fake_cflib: FakeCflib, next_tick: Callable[[int], None]) -> int:
    """Run `next_tick(tick)` for ticks 1, 2, ... until a level setpoint goes down. Returns the last tick."""
    for tick in range(1, GIVE_UP_AFTER_TICKS):
        next_tick(tick)
        if level_setpoints(fake_cflib)[-1] < 0.0:
            return tick
    pytest.fail("the initial climb never landed")


def go_to_calls(fake_cflib: FakeCflib) -> list[object]:
    return fake_cflib.calls_since_mark("cf.high_level_commander.go_to")


def motor_stops(fake_cflib: FakeCflib) -> int:
    return len(fake_cflib.calls_since_mark("cf.high_level_commander.stop"))


# --- The initial climb --------------------------------------------------------------


def test_take_off_starts_the_initial_climb_with_one_level_setpoint_at_once(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib
) -> None:
    adapter.take_off(1.0)

    assert fake_cflib.call_names_since_mark() == ["cf.send_packet"]  # no high-level take-off
    packet = fake_cflib.link.cf.send_packet.call_args.args[0]
    assert (packet.port, packet.channel) == (0x07, 0)  # cflib's COMMANDER_GENERIC port, the setpoint channel
    assert bytes(packet.data) == make_alt_hold_packet_data(TAKE_OFF_AND_LANDING_TUNING.initial_climb_speed)


def test_each_tick_of_the_initial_climb_sends_one_level_setpoint_up(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib
) -> None:
    adapter.take_off(1.0)

    for tick in range(1, 6):
        climb_tick(adapter, clock, fake_cflib, tick * CLIMB_STEP)

    assert level_setpoints(fake_cflib) == [pytest.approx(TAKE_OFF_AND_LANDING_TUNING.initial_climb_speed)] * 6
    assert fake_cflib.call_names_since_mark() == ["cf.send_packet"] * 6


def test_take_snapshot_sends_nothing_to_the_drone(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib
) -> None:
    adapter.take_off(1.0)
    climb_tick(adapter, clock, fake_cflib, CLIMB_STEP)
    fake_cflib.mark_calls()

    clock.advance(TICK)
    adapter.take_snapshot(TICK)

    assert fake_cflib.call_names_since_mark() == []


def test_the_climb_hands_over_at_the_final_descent_height_last_setpoint_then_go_to_then_release(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib
) -> None:
    adapter.take_off(1.0)

    heights = climb_until_handed_over(adapter, clock, fake_cflib)

    assert (
        heights[-1] >= TAKE_OFF_AND_LANDING_TUNING.final_descent_height > heights[-2]
    )  # not before the down range reached it
    assert len(level_setpoints(fake_cflib)) == 1 + len(heights)  # the take-off's, then one per tick, hand-over too
    assert fake_cflib.call_names_since_mark()[-3:] == [
        "cf.send_packet",
        "cf.high_level_commander.go_to",
        "cf.commander.send_notify_setpoint_stop",
    ]
    assert level_setpoints(fake_cflib)[-1] == pytest.approx(TAKE_OFF_AND_LANDING_TUNING.initial_climb_speed)
    assert go_to_calls(fake_cflib) == [
        call(
            0.5,
            -0.25,
            1.0,
            MOVE_YAW_RAD,
            pytest.approx((1.0 - heights[-1]) / TAKE_OFF_AND_LANDING_TUNING.take_off_height_speed),
        )
    ]


def test_after_the_hand_over_nothing_more_is_streamed(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib
) -> None:
    adapter.take_off(1.0)
    heights = climb_until_handed_over(adapter, clock, fake_cflib)
    fake_cflib.mark_calls()

    for tick in range(1, 6):
        climb_tick(adapter, clock, fake_cflib, heights[-1] + tick * CLIMB_STEP)

    assert fake_cflib.call_names_since_mark() == []


def test_the_climb_to_the_take_off_height_holds_the_current_x_and_y_not_the_take_off_point(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib
) -> None:
    adapter.take_off(1.0)
    tick = 0
    while adapter._take_off_and_landing.is_in_initial_climb and tick < GIVE_UP_AFTER_TICKS:
        tick += 1
        climb_tick(adapter, clock, fake_cflib, tick * CLIMB_STEP, x=0.5 + 0.01 * tick)  # the estimate shifts

    x, y, _, _, _ = fake_cflib.link.cf.high_level_commander.go_to.call_args.args
    assert (x, y) == (pytest.approx(0.5 + 0.01 * tick), -0.25)


@pytest.mark.parametrize(
    ("down", "hands_over"),
    [
        (TAKE_OFF_AND_LANDING_TUNING.final_descent_height, True),
        (TAKE_OFF_AND_LANDING_TUNING.final_descent_height - 0.001, False),
    ],
)
def test_the_climb_hands_over_at_a_down_range_at_or_above_the_final_descent_height(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib, down: float, hands_over: bool
) -> None:
    adapter.take_off(1.0)

    climb_tick(adapter, clock, fake_cflib, down)

    assert adapter._take_off_and_landing.is_in_initial_climb is not hands_over


def test_the_climb_logs_the_down_range_where_it_ended(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture
) -> None:
    adapter.take_off(1.0)

    with caplog.at_level(logging.INFO, logger=adapter_module.__package__):
        heights = climb_until_handed_over(adapter, clock, fake_cflib)

    message = f"Initial climb done at {heights[-1]:.3f} m by the down range"
    assert [record.levelno for record in caplog.records if message in record.getMessage()] == [logging.INFO]


def test_the_initial_climb_logs_its_speed(adapter: CrazyflieAdapter, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.INFO, logger=adapter_module.__package__):
        adapter.take_off(1.0)

    assert f"Initial climb at {TAKE_OFF_AND_LANDING_TUNING.initial_climb_speed:g} m/s." in caplog.text


def test_a_climb_that_never_reaches_the_final_descent_height_lands_level_at_its_time_limit(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture
) -> None:
    adapter.take_off(1.0)
    take_off_sent_at = clock.now()

    with caplog.at_level(logging.WARNING, logger=adapter_module.__package__):
        climb_until_it_lands(fake_cflib, lambda _: climb_tick(adapter, clock, fake_cflib, 0.08))

    assert clock.now() - take_off_sent_at == pytest.approx(TAKE_OFF_AND_LANDING_TUNING.initial_climb_time_limit)
    assert level_setpoints(fake_cflib)[-1] == pytest.approx(
        -TAKE_OFF_AND_LANDING_TUNING.final_descent_speed
    )  # the final descent
    assert any("initial climb hasn't ended" in record.getMessage() for record in caplog.records)


def test_a_climb_without_a_fresh_down_range_distance_lands_at_its_time_limit(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib
) -> None:
    adapter.take_off(1.0)
    take_off_sent_at = clock.now()

    for tick in range(1, GIVE_UP_AFTER_TICKS):
        climb_tick(adapter, clock, fake_cflib, tick * CLIMB_STEP, down=OUT_OF_RANGE)
        if not adapter._take_off_and_landing.is_in_initial_climb:
            break

    assert clock.now() - take_off_sent_at == pytest.approx(TAKE_OFF_AND_LANDING_TUNING.initial_climb_time_limit)
    # The high-level final descent, since there's no fresh down range distance (ADR-0019).
    assert fake_cflib.link.cf.high_level_commander.go_to.call_args.kwargs == {"relative": True, "linear": True}


def test_a_climb_lands_at_exactly_its_time_limit(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib
) -> None:
    skip_to_a_whole_second(adapter, clock)
    adapter.take_off(1.0)
    sent_at = clock.now()

    climb_tick(adapter, clock, fake_cflib, 0.08, at=sent_at + TAKE_OFF_AND_LANDING_TUNING.initial_climb_time_limit)

    assert level_setpoints(fake_cflib)[-1] == pytest.approx(
        -TAKE_OFF_AND_LANDING_TUNING.final_descent_speed
    )  # the final descent


def test_a_climb_keeps_climbing_one_tick_before_its_time_limit(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib
) -> None:
    skip_to_a_whole_second(adapter, clock)
    adapter.take_off(1.0)
    sent_at = clock.now()

    climb_tick(
        adapter, clock, fake_cflib, 0.08, at=sent_at + TAKE_OFF_AND_LANDING_TUNING.initial_climb_time_limit - TICK
    )

    assert level_setpoints(fake_cflib)[-1] == pytest.approx(TAKE_OFF_AND_LANDING_TUNING.initial_climb_speed)


def test_a_fast_speed_estimate_at_the_final_descent_height_hands_over(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib
) -> None:
    # Only the velocity uncertainty is checked there, not the speed (ADR-0077, option A).
    adapter.take_off(1.0)

    climb_tick(adapter, clock, fake_cflib, TAKE_OFF_AND_LANDING_TUNING.final_descent_height, horizontal_speed=1.0)

    assert len(go_to_calls(fake_cflib)) == 1


# --- Landing during the initial climb (ADR-0049) --------------------------------------


def test_land_during_the_initial_climb_starts_the_level_final_descent_from_there(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib
) -> None:
    adapter.take_off(1.0)
    for tick in range(1, 4):
        climb_tick(adapter, clock, fake_cflib, tick * CLIMB_STEP)

    adapter.land()
    climb_tick(adapter, clock, fake_cflib, 2 * CLIMB_STEP)

    assert level_setpoints(fake_cflib)[-2:] == [pytest.approx(-TAKE_OFF_AND_LANDING_TUNING.final_descent_speed)] * 2
    assert go_to_calls(fake_cflib) == []  # no landing approach


def test_land_during_the_initial_climb_without_a_fresh_down_range_distance_hands_over_to_the_high_level_descent(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib
) -> None:
    adapter.take_off(1.0)
    climb_tick(adapter, clock, fake_cflib, CLIMB_STEP, down=OUT_OF_RANGE)

    adapter.land()

    assert fake_cflib.call_names_since_mark()[-3:] == [
        "cf.send_packet",
        "cf.high_level_commander.go_to",
        "cf.commander.send_notify_setpoint_stop",
    ]
    # The take-off's, the tick's, then the hand-over's last one.
    assert level_setpoints(fake_cflib) == [pytest.approx(TAKE_OFF_AND_LANDING_TUNING.initial_climb_speed)] * 3
    assert fake_cflib.link.cf.high_level_commander.go_to.call_args.kwargs == {"relative": True, "linear": True}


def test_land_right_after_a_take_off_lands_before_the_status_shows_flying(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib
) -> None:
    adapter.take_off(1.0)
    send_down_range(fake_cflib, 0.02)
    send_state(fake_cflib, status=ON_THE_FLOOR)  # the status lags a few ticks behind
    update_from_a_new_snapshot(adapter)

    adapter.land()

    assert level_setpoints(fake_cflib)[-1] == pytest.approx(-TAKE_OFF_AND_LANDING_TUNING.final_descent_speed)
    assert motor_stops(fake_cflib) == 0


def test_land_during_a_climb_that_never_left_the_floor_just_stops_the_motors(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib
) -> None:
    adapter.take_off(1.0)
    clock.advance(TAKE_OFF_AND_LANDING_TUNING.take_off_status_grace + TICK)
    send_state(fake_cflib, status=ON_THE_FLOOR)  # fresh, and says on the floor
    update_from_a_new_snapshot(adapter)

    adapter.land()

    # The take-off's and the update's: no final descent.
    assert level_setpoints(fake_cflib) == [pytest.approx(TAKE_OFF_AND_LANDING_TUNING.initial_climb_speed)] * 2
    assert motor_stops(fake_cflib) == 1


def test_land_at_exactly_the_end_of_the_take_off_grace_on_a_status_that_says_on_the_floor_just_stops_the_motors(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib
) -> None:
    skip_to_a_whole_second(adapter, clock)
    adapter.take_off(1.0)
    clock.sleep_until(clock.now() + TAKE_OFF_AND_LANDING_TUNING.take_off_status_grace)
    send_state(fake_cflib, status=ON_THE_FLOOR)
    update_from_a_new_snapshot(adapter)

    adapter.land()

    # The take-off's and the update's: no final descent.
    assert level_setpoints(fake_cflib) == [pytest.approx(TAKE_OFF_AND_LANDING_TUNING.initial_climb_speed)] * 2
    assert motor_stops(fake_cflib) == 1


def test_land_one_tick_before_the_end_of_the_take_off_grace_lands(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib
) -> None:
    skip_to_a_whole_second(adapter, clock)
    adapter.take_off(1.0)
    clock.sleep_until(clock.now() + TAKE_OFF_AND_LANDING_TUNING.take_off_status_grace - TICK)
    # Under the final descent height, so the landing skips the landing approach.
    send_down_range(fake_cflib, 0.02)
    send_state(fake_cflib, status=ON_THE_FLOOR)
    update_from_a_new_snapshot(adapter)

    adapter.land()

    assert level_setpoints(fake_cflib)[-1] == pytest.approx(-TAKE_OFF_AND_LANDING_TUNING.final_descent_speed)
    assert motor_stops(fake_cflib) == 0


def test_land_during_a_climb_still_on_the_floor_stops_the_motors_a_touchdown_hold_later(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture
) -> None:
    # The motors spin, the status says flying, but the drone hasn't left the floor. Its low readings from before the
    # landing don't count.
    ticks_in_the_hold = round(TAKE_OFF_AND_LANDING_TUNING.touchdown_hold / TICK)
    adapter.take_off(1.0)
    for _ in range(ticks_in_the_hold + 1):
        climb_tick(adapter, clock, fake_cflib, 0.02)

    with caplog.at_level(logging.INFO, logger=adapter_module.__package__):
        adapter.land()
        for _ in range(ticks_in_the_hold - 1):
            climb_tick(adapter, clock, fake_cflib, 0.02)
        assert motor_stops(fake_cflib) == 0
        for _ in range(2):  # the hold, and a tick for rounding
            climb_tick(adapter, clock, fake_cflib, 0.02)

    assert motor_stops(fake_cflib) == 1
    assert any("Touchdown confirmed" in record.getMessage() for record in caplog.records)


def test_shutdown_during_the_initial_climb_keeps_the_level_stream_going_every_poll(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib
) -> None:
    adapter.take_off(1.0)
    for tick in range(1, 7):  # up to 0.12 m, below the final descent height
        climb_tick(adapter, clock, fake_cflib, tick * CLIMB_STEP)
    sent_at: list[float] = []
    fake_cflib.link.cf.send_packet.side_effect = lambda packet: sent_at.append(clock.now())  # type: ignore[reportUnknownLambdaType]

    adapter.disconnect()

    gaps = [later - earlier for earlier, later in itertools.pairwise(sent_at)]
    assert len(sent_at) > 10
    assert max(gaps) == pytest.approx(LANDING_AT_DISCONNECT_PASS_PERIOD)
    assert motor_stops(fake_cflib) == 1


def test_shutdown_after_a_take_off_that_never_flew_stops_the_motors_without_landing(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib
) -> None:
    adapter.take_off(1.0)
    clock.advance(TAKE_OFF_AND_LANDING_TUNING.take_off_status_grace + TICK)
    send_state(fake_cflib, status=ON_THE_FLOOR)

    adapter.disconnect()

    assert go_to_calls(fake_cflib) == []
    # The take-off's, and the update's on the first pass of the landing at disconnect, which lands after it as a tick
    # would.
    assert level_setpoints(fake_cflib) == [pytest.approx(TAKE_OFF_AND_LANDING_TUNING.initial_climb_speed)] * 2
    assert motor_stops(fake_cflib) == 1
    assert len(fake_cflib.calls_since_mark("close_link")) == 1


# --- Commands during the initial climb (ADR-0056) -------------------------------------


def test_commands_during_the_initial_climb_are_ignored_and_logged_once(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture
) -> None:
    adapter.take_off(1.0)
    climb_tick(adapter, clock, fake_cflib, CLIMB_STEP)
    fake_cflib.mark_calls()

    with caplog.at_level(logging.INFO, logger=adapter_module.__package__):
        adapter.hover()
        adapter.move_to(Vector3(1.0, 0.0, 1.0), duration=2.0)
        adapter.set_velocity(Vector3(0.2, 0.0, 0.0))
        adapter.take_off(1.5)

    assert fake_cflib.call_names_since_mark() == []
    ignored = [record for record in caplog.records if "ignored during the initial climb" in record.getMessage()]
    assert [record.levelno for record in ignored] == [logging.INFO]
    assert adapter._take_off_and_landing.is_in_initial_climb


def fly_at_1_m_after_the_hand_over(adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib) -> None:
    """Take off to 1.0 m, climb until the hand-over, then the drone reports 1.0 m. The calls a test checks start
    here."""
    adapter.take_off(1.0)
    climb_until_handed_over(adapter, clock, fake_cflib)
    send_state(fake_cflib, status=FLYING, position=Vector3(0.5, -0.25, 1.0), velocity=Vector3.ZERO)
    update_from_a_new_snapshot(adapter)
    fake_cflib.mark_calls()


def test_a_take_off_while_flying_above_the_bad_flow_zone_is_a_high_level_climb(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib
) -> None:
    fly_at_1_m_after_the_hand_over(adapter, clock, fake_cflib)

    adapter.take_off(1.5)

    assert fake_cflib.call_names_since_mark() == ["cf.high_level_commander.go_to"]
    assert go_to_calls(fake_cflib) == [
        call(0.5, -0.25, 1.5, MOVE_YAW_RAD, pytest.approx(0.5 / TAKE_OFF_AND_LANDING_TUNING.take_off_height_speed))
    ]


SLOW_TAKE_OFF_HEIGHT_SPEED = (
    min(TAKE_OFF_AND_LANDING_TUNING.landing_approach_speed, TAKE_OFF_AND_LANDING_TUNING.final_descent_speed) / 2
)
"""Meters per second, unlike every other speed: a move at it reads the take-off height's own value (ADR-0099)."""


@pytest.mark.parametrize(
    "take_off_and_landing_tuning",
    [replace(TAKE_OFF_AND_LANDING_TUNING, take_off_height_speed=SLOW_TAKE_OFF_HEIGHT_SPEED)],
)
def test_a_take_off_while_flying_moves_at_its_own_speed(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib
) -> None:
    speed = SLOW_TAKE_OFF_HEIGHT_SPEED
    fly_at_1_m_after_the_hand_over(adapter, clock, fake_cflib)

    adapter.take_off(1.5)

    assert go_to_calls(fake_cflib) == [call(0.5, -0.25, 1.5, MOVE_YAW_RAD, pytest.approx(0.5 / speed))]


# --- The flow and the estimate reset (ADR-0054) ---------------------------------------

NO_FLOW = 0.1
"""Meters per second: a velocity uncertainty without flow."""


@pytest.mark.parametrize("velocity_uncertainty", [NO_FLOW, math.nan], ids=["high", "NaN"])
def test_a_climb_without_flow_at_the_final_descent_height_lands_there(
    adapter: CrazyflieAdapter,
    clock: BoundedSimClock,
    fake_cflib: FakeCflib,
    caplog: pytest.LogCaptureFixture,
    velocity_uncertainty: float,
) -> None:
    adapter.take_off(1.0)

    with caplog.at_level(logging.WARNING, logger=adapter_module.__package__):
        tick = climb_until_it_lands(
            fake_cflib,
            lambda tick: climb_tick(
                adapter, clock, fake_cflib, tick * CLIMB_STEP, velocity_uncertainty=velocity_uncertainty
            ),
        )

    assert (
        tick * CLIMB_STEP >= TAKE_OFF_AND_LANDING_TUNING.final_descent_height > (tick - 1) * CLIMB_STEP
    )  # the first tick at or above it
    assert go_to_calls(fake_cflib) == []
    assert any("No flow at the end of the initial climb" in record.getMessage() for record in caplog.records)


def test_a_velocity_uncertainty_at_its_age_limit_without_flow_logs_no_flow_not_its_age(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture
) -> None:
    # Still fresh at exactly its age limit (ADR-0081), so the warning is about the missing flow.
    adapter.take_off(1.0)
    skip_to_a_whole_second(adapter, clock)
    send_down_range(fake_cflib, TAKE_OFF_AND_LANDING_TUNING.final_descent_height, velocity_uncertainty=NO_FLOW)
    clock.advance(READING_LIMITS.stale_after)

    with caplog.at_level(logging.WARNING, logger=adapter_module.__package__):
        adapter.update_take_off_and_landing(adapter.take_snapshot(READING_LIMITS.stale_after))

    assert "No flow at the end of the initial climb" in caplog.text
    assert "s old at the end of the initial climb" not in caplog.text


def test_no_flow_below_the_final_descent_height_doesnt_stop_the_climb(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib
) -> None:
    # A dark floor: flow arrives only at the final descent height (ADR-0054).
    adapter.take_off(1.0)

    for tick in range(1, GIVE_UP_AFTER_TICKS):
        height = tick * CLIMB_STEP
        climb_tick(
            adapter,
            clock,
            fake_cflib,
            height,
            velocity_uncertainty=NO_FLOW if height < TAKE_OFF_AND_LANDING_TUNING.final_descent_height else 0.01,
        )
        if not adapter._take_off_and_landing.is_in_initial_climb:
            break

    assert len(go_to_calls(fake_cflib)) == 1


def test_the_flight_state_says_whether_the_initial_climb_is_running(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib
) -> None:
    assert not is_in_initial_climb(tick_context_with_defaults(adapter, TICK).flight_state)
    adapter.take_off(1.0)
    assert is_in_initial_climb(tick_context_with_defaults(adapter, TICK).flight_state)
    climb_until_handed_over(adapter, clock, fake_cflib)
    assert not is_in_initial_climb(tick_context_with_defaults(adapter, TICK).flight_state)


def low_light_warnings(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [record.getMessage() for record in caplog.records if "image quality" in record.getMessage()]


def send_image_quality(fake_cflib: FakeCflib, quality: int) -> None:
    """One diagnostic packet with the flow sensor's image quality."""
    fake_cflib.send("diagnostic", {**fake_cflib.samples["diagnostic"], "motion.squal": float(quality)})


@pytest.mark.parametrize(
    ("quality", "warns"),
    [
        (DRONE_PROFILE.low_light_image_quality - 1, True),
        (DRONE_PROFILE.low_light_image_quality, False),
    ],
)
def test_a_take_off_warns_of_low_light_under_the_image_quality_limit(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture, quality: int, warns: bool
) -> None:
    send_image_quality(fake_cflib, quality)

    with caplog.at_level(logging.WARNING, logger=adapter_module.__package__):
        adapter.take_off(1.0)

    assert adapter._take_off_and_landing.is_in_initial_climb  # only a log line: it never refuses
    assert bool(low_light_warnings(caplog)) == warns


def test_a_take_off_with_no_recent_image_quality_warns_it_is_unknown(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture
) -> None:
    send_image_quality(fake_cflib, 100)
    clock.advance(READING_LIMITS.stale_after + TICK)  # one tick past its age limit (ADR-0081)
    update_from_a_new_snapshot(adapter)

    with caplog.at_level(logging.WARNING, logger=adapter_module.__package__):
        adapter.take_off(1.0)

    assert any("unknown" in message for message in low_light_warnings(caplog))


def test_a_take_off_with_an_image_quality_at_its_age_limit_gives_no_warning(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture
) -> None:
    # Still fresh at exactly its age limit (ADR-0081).
    skip_to_a_whole_second(adapter, clock)
    send_image_quality(fake_cflib, DRONE_PROFILE.low_light_image_quality)
    clock.advance(READING_LIMITS.stale_after)
    update_from_a_new_snapshot(adapter)
    clock.advance(WORK_TIME)  # the tick's work time: the age is still taken at the snapshot's time (ADR-0104)

    with caplog.at_level(logging.WARNING, logger=adapter_module.__package__):
        adapter.take_off(1.0)

    assert low_light_warnings(caplog) == []


def reset_writes(fake_cflib: FakeCflib) -> int:
    return fake_cflib.calls_since_mark("cf.param.set_value").count(call("kalman.resetEstimation", 1))


def test_an_estimate_reset_on_the_floor_writes_the_reset_parameter(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib
) -> None:
    adapter.reset_estimate()

    assert reset_writes(fake_cflib) == 1


def test_an_estimate_reset_with_the_link_closed_logs_only_that_it_wasnt_sent(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture
) -> None:
    fake_cflib.link.cf.link = None

    with caplog.at_level(logging.INFO, logger=adapter_module.__package__):
        adapter.reset_estimate()

    assert reset_writes(fake_cflib) == 0
    assert [record.getMessage() for record in caplog.records if "Estimate reset" in record.getMessage()] == [
        "Estimate reset not sent: the link is closed."
    ]


@pytest.mark.parametrize("error", [KeyError, AttributeError])
@pytest.mark.parametrize(
    ("loses_the_link", "cause"),
    [(True, "the link is closed"), (False, "the firmware can't write it")],
    ids=["link lost", "firmware"],
)
def test_an_estimate_reset_whose_write_fails_logs_only_that_it_wasnt_sent_and_why(
    adapter: CrazyflieAdapter,
    fake_cflib: FakeCflib,
    caplog: pytest.LogCaptureFixture,
    error: type[Exception],
    loses_the_link: bool,
    cause: str,
) -> None:
    def fail(*_: object) -> None:
        if loses_the_link:
            fake_cflib.link.cf.link = None  # cflib closes the link, then forgets the parameter list
        raise error

    fake_cflib.link.cf.param.set_value.side_effect = fail

    with caplog.at_level(logging.INFO, logger=adapter_module.__package__):
        adapter.reset_estimate()

    assert caplog.messages == [f"Estimate reset not sent: {cause}."]


def test_an_estimate_reset_while_the_drone_is_possibly_flying_is_ignored_and_warned_once_per_streak(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture
) -> None:
    send_state(fake_cflib, status=ON_THE_FLOOR)  # the status still says not flying
    update_from_a_new_snapshot(adapter)  # its snapshot says not flying: the reset re-judges it (ADR-0104)
    adapter.take_off(1.0)

    with caplog.at_level(logging.WARNING, logger=adapter_module.__package__):
        adapter.reset_estimate()
        adapter.reset_estimate()

    assert reset_writes(fake_cflib) == 0
    assert sum("Estimate reset ignored" in record.getMessage() for record in caplog.records) == 1


def test_a_take_off_ends_the_streak_of_ignored_estimate_resets(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture
) -> None:
    # A reset ignored after a later take-off is warned again, though none went through between (ADR-0111).
    send_state(fake_cflib, status=ON_THE_FLOOR)
    update_from_a_new_snapshot(adapter)

    with caplog.at_level(logging.WARNING, logger=adapter_module.__package__):
        adapter.take_off(1.0)
        adapter.reset_estimate()  # ignored: warned
        adapter.emergency_stop()
        adapter.take_off(1.0)  # a new flight
        adapter.reset_estimate()  # ignored: warned again

    assert reset_writes(fake_cflib) == 0
    assert sum("Estimate reset ignored" in record.getMessage() for record in caplog.records) == 2


def test_a_take_off_while_flying_doesnt_end_the_streak_of_ignored_estimate_resets(
    adapter: CrazyflieAdapter, clock: BoundedSimClock, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture
) -> None:
    # Same flight, same streak: only a take-off from the floor starts a new one (ADR-0111).
    fly_at_1_m_after_the_hand_over(adapter, clock, fake_cflib)

    with caplog.at_level(logging.WARNING, logger=adapter_module.__package__):
        adapter.reset_estimate()  # ignored: warned
        adapter.take_off(1.5)  # already flying: a high-level climb
        adapter.reset_estimate()  # ignored: same streak, no warning

    assert reset_writes(fake_cflib) == 0
    assert sum("Estimate reset ignored" in record.getMessage() for record in caplog.records) == 1
