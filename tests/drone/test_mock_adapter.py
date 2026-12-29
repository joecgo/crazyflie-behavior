import itertools
import math
from collections.abc import Callable
from dataclasses import replace

import pytest
from tests.default_tuning import (
    READING_LIMITS,
    TAKE_OFF_AND_LANDING_TUNING,
    MockAdapterWithDefaults,
    tick_context_with_defaults,
)

from crazyflie_behavior.drone.fake_drone import FLOOR_HEIGHT, SETPOINT_CUT_MOTORS_AFTER, SETPOINT_LEVEL_OUT_AFTER
from crazyflie_behavior.drone.mock_adapter import FLOOR_DOWN_RANGE, TAKEN_OVER_HEIGHT, MockAdapter
from crazyflie_behavior.flight_state import is_in_initial_climb, is_taking_off
from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.safety.safety_layer import SafetyLayer
from crazyflie_behavior.safety.tick_context import is_possibly_flying_this_tick
from crazyflie_behavior.snapshot import (
    DroneStatus,
    RangeDirection,
    RangeReading,
    RangeStatus,
    Snapshot,
)
from crazyflie_behavior.take_off_and_landing_tuning import TakeOffAndLandingTuning
from crazyflie_behavior.timing.clock import SimClock

TICK = 0.05
CLIMB_STEP = TAKE_OFF_AND_LANDING_TUNING.initial_climb_speed * TICK
"""Meters climbed per tick in the initial climb."""
DESCENT_STEP = TAKE_OFF_AND_LANDING_TUNING.final_descent_speed * TICK
"""Meters descended per tick in the final descent."""
CLIMB_MOVE_STEP = TAKE_OFF_AND_LANDING_TUNING.take_off_height_speed * TICK
"""Meters climbed per tick in the high-level climb to the take-off height, at most."""
APPROACH_STEP = TAKE_OFF_AND_LANDING_TUNING.landing_approach_speed * TICK
"""Meters descended per tick in the landing approach, about: the snapshot it's planned from is a tick old."""
FASTER_APPROACH = replace(
    TAKE_OFF_AND_LANDING_TUNING, landing_approach_speed=2.0 * TAKE_OFF_AND_LANDING_TUNING.final_descent_speed
)
"""Take-off and landing with a landing approach faster than the final descent, so a test can tell the two apart by
their speed: by default both are 0.3 m/s."""
FASTER_APPROACH_STEP = FASTER_APPROACH.landing_approach_speed * TICK
"""Meters descended per tick in `FASTER_APPROACH`'s landing approach, about."""


def tick(drone: MockAdapter, clock: SimClock, dt: float = TICK) -> None:
    """`dt` seconds pass, then one tick as the tick step runs it: the snapshot, then the update (ADR-0055)."""
    clock.advance(dt)
    drone.update_take_off_and_landing(drone.take_snapshot(dt))


def update_from_a_new_snapshot(drone: MockAdapter) -> None:
    """The update a tick runs, from a snapshot taken now, with no time passing: commands need one after
    `connect()` (ADR-0104)."""
    drone.update_take_off_and_landing(drone.take_snapshot(0.0))


def snapshot_now(drone: MockAdapter) -> Snapshot:
    """A snapshot of what the drone streamed last: its state at the end of the latest update."""
    return drone.take_snapshot(0.0)


def position_of(snapshot: Snapshot) -> Vector3:
    assert snapshot.position_estimate is not None
    return snapshot.position_estimate.value


def xyz(position: Vector3) -> tuple[float, float, float]:
    """For comparing with pytest.approx."""
    return (position.x, position.y, position.z)


def height_now(drone: MockAdapter) -> float:
    return position_of(snapshot_now(drone)).z


def status_of(snapshot: Snapshot) -> DroneStatus:
    assert snapshot.drone_status is not None
    return snapshot.drone_status.value


def skip_to_a_whole_second(clock: SimClock) -> None:
    """Move the clock to the next whole second, so a time limit counted from there adds up exactly."""
    clock.sleep_until(math.floor(clock.now()) + 1.0)


def flying_drone(
    clock: SimClock, height: float = 0.5, tuning: TakeOffAndLandingTuning = TAKE_OFF_AND_LANDING_TUNING
) -> MockAdapter:
    """A drone that took off and has reached `height`."""
    drone = MockAdapter(clock, reading_limits=READING_LIMITS, take_off_and_landing_tuning=tuning)
    drone.connect()
    update_from_a_new_snapshot(drone)
    drone.arm()
    drone.take_off(height)
    for _ in range(100):
        tick(drone, clock)
        if height_now(drone) == height:
            return drone
    pytest.fail(f"the take-off never reached {height} m")


def steps_between(start_height: float, heights: list[float]) -> list[float]:
    """How far the height changed in each tick, from `start_height`."""
    return [after - before for before, after in itertools.pairwise([start_height, *heights])]


def tick_into_the_final_descent(drone: MockAdapter, clock: SimClock) -> None:
    """Tick until the drone descends at the final descent speed. The drone needs `FASTER_APPROACH`: with the
    default tuning, the landing approach can fly at that speed too."""
    for _ in range(100):
        tick(drone, clock)
        velocity = snapshot_now(drone).velocity_estimate
        assert velocity is not None
        if velocity.value.z == pytest.approx(-TAKE_OFF_AND_LANDING_TUNING.final_descent_speed, abs=1e-9):
            return
    pytest.fail("the final descent never started")


def tick_until_landed(drone: MockAdapter, clock: SimClock) -> list[float]:
    """Tick until the status says on the floor. Returns the height after each tick."""
    heights: list[float] = []
    for _ in range(100):
        tick(drone, clock)
        heights.append(height_now(drone))
        if not status_of(snapshot_now(drone)).is_flying:
            return heights
    pytest.fail("the drone never landed")


# --- Take-off: the initial climb (ADR-0048) ----------------------------------------


def test_take_off_climbs_level_to_the_final_descent_height_then_moves_up_to_its_height() -> None:
    clock = SimClock()
    drone = MockAdapterWithDefaults(clock)
    drone.connect()
    update_from_a_new_snapshot(drone)
    drone.arm()

    drone.take_off(0.8)
    heights: list[float] = []
    while not heights or heights[-1] != 0.8:
        if len(heights) > 200:
            pytest.fail("the take-off never reached its height")
        tick(drone, clock)
        heights.append(height_now(drone))
        assert status_of(snapshot_now(drone)).is_flying

    steps = steps_between(FLOOR_HEIGHT, heights)
    level_steps = list(itertools.takewhile(lambda step: step == pytest.approx(CLIMB_STEP), steps))
    # The initial climb hands over at the final descent height, then the high-level climb moves at its speed or less.
    assert heights[len(level_steps) - 1] >= TAKE_OFF_AND_LANDING_TUNING.final_descent_height
    assert all(0.0 < step <= CLIMB_MOVE_STEP + 1e-9 for step in steps[len(level_steps) :])
    assert position_of(snapshot_now(drone)).x == 0.0


def test_a_take_off_while_flying_climbs_to_the_new_height() -> None:
    # As on the Crazyflie: a high-level climb from where the drone is (backlog #64, ADR-0118).
    clock = SimClock()
    drone = flying_drone(clock, height=0.5)

    drone.take_off(0.8)
    for _ in range(60):
        tick(drone, clock)

    assert height_now(drone) == 0.8


def test_a_take_off_without_a_down_range_climbs_until_the_time_limit_then_lands() -> None:
    # The initial climb ends by the down range, so without it the climb's time limit lands the drone (backlog #122,
    # ADR-0077, ADR-0118).
    clock = SimClock()
    drone = armed_drone(clock)
    drone.set_range_reading(RangeDirection.DOWN, RangeReading.invalid())

    drone.take_off(0.8)
    heights: list[float] = []
    for _ in range(400):
        tick(drone, clock)
        heights.append(height_now(drone))
        if not status_of(snapshot_now(drone)).is_flying:
            break
    else:
        pytest.fail("the drone never landed")

    climbed = TAKE_OFF_AND_LANDING_TUNING.initial_climb_speed * TAKE_OFF_AND_LANDING_TUNING.initial_climb_time_limit
    assert max(heights) == pytest.approx(FLOOR_HEIGHT + climbed, abs=CLIMB_STEP)
    assert heights[-1] == FLOOR_HEIGHT


@pytest.mark.parametrize("height", [0.0, 0.1, TAKE_OFF_AND_LANDING_TUNING.final_descent_height])
def test_take_off_to_the_final_descent_height_or_below_is_a_bug(height: float) -> None:
    drone = MockAdapterWithDefaults(SimClock())
    drone.connect()
    update_from_a_new_snapshot(drone)
    drone.arm()

    with pytest.raises(ValueError, match="final descent height"):
        drone.take_off(height)


def test_take_off_is_ignored_while_disarmed_like_real_hardware() -> None:
    clock = SimClock()
    drone = MockAdapterWithDefaults(clock)
    drone.connect()
    update_from_a_new_snapshot(drone)

    drone.take_off(0.5)
    tick(drone, clock)

    assert not status_of(snapshot_now(drone)).is_flying


def test_commands_during_the_initial_climb_are_ignored() -> None:
    clock = SimClock()
    drone = MockAdapterWithDefaults(clock)
    drone.connect()
    update_from_a_new_snapshot(drone)
    drone.arm()
    drone.take_off(0.5)
    tick(drone, clock)

    drone.move_to(Vector3(1.0, 0.0, 1.0), duration=2.0)
    drone.set_velocity(Vector3(0.5, 0.0, 0.0))
    drone.hover()
    tick(drone, clock)

    assert xyz(position_of(snapshot_now(drone))) == pytest.approx((0.0, 0.0, FLOOR_HEIGHT + 2 * CLIMB_STEP))


def test_an_initial_climb_without_updates_for_too_long_drops_the_drone() -> None:
    # The level setpoints stopped: the firmware cuts the motors (ADR-0048).
    clock = SimClock(start=0.0)
    drone = MockAdapterWithDefaults(clock)
    drone.connect()
    update_from_a_new_snapshot(drone)
    drone.arm()
    drone.take_off(0.5)  # the level part's first setpoint, at 0.0

    tick(drone, clock, SETPOINT_CUT_MOTORS_AFTER + 0.01)

    assert not status_of(snapshot_now(drone)).is_flying
    assert height_now(drone) == FLOOR_HEIGHT


def test_an_initial_climb_without_updates_for_exactly_the_wait_before_the_motors_cut_still_flies() -> None:
    clock = SimClock(start=0.0)
    drone = MockAdapterWithDefaults(clock)
    drone.connect()
    update_from_a_new_snapshot(drone)
    drone.arm()
    drone.take_off(0.5)  # the level part's first setpoint, at 0.0

    tick(drone, clock, SETPOINT_CUT_MOTORS_AFTER)

    assert status_of(snapshot_now(drone)).is_flying


# --- Landing: the landing approach, then the level final descent (ADR-0048) -------


@pytest.mark.parametrize("is_taken_over", [False, True], ids=["after a take-off", "after a take-over"])
def test_land_moves_down_to_the_final_descent_height_then_descends_level_to_the_floor(is_taken_over: bool) -> None:
    # A taken-over flight lands the same way as every other flight (ADR-0077).
    clock = SimClock()
    if is_taken_over:
        drone = MockAdapterWithDefaults(clock, take_over_flight=True)
        drone.connect()
        update_from_a_new_snapshot(drone)
    else:
        drone = flying_drone(clock, height=TAKEN_OVER_HEIGHT)

    drone.land()
    heights = tick_until_landed(drone, clock)

    # The landing approach and the final descent move a little each tick: the drone never jumps.
    assert all(-(APPROACH_STEP * 1.05) <= step <= 0.0 for step in steps_between(TAKEN_OVER_HEIGHT, heights))
    assert heights[-1] == FLOOR_HEIGHT


def test_the_landing_approach_ends_when_the_down_range_reaches_the_final_descent_height() -> None:
    # The fake drone moves down on the approach's line, so the down range, not the move's end, starts the final
    # descent, as on the Crazyflie (ADR-0068, ADR-0118).
    clock = SimClock()
    drone = flying_drone(clock, tuning=FASTER_APPROACH)

    drone.land()
    tick_into_the_final_descent(drone, clock)

    down_range = down_range_of(snapshot_now(drone))
    assert down_range is not None
    final_descent_height = TAKE_OFF_AND_LANDING_TUNING.final_descent_height
    # Take-off and landing decides from the tick's snapshot, which shows the drone a tick back, and the drone flies
    # one more approach step in that tick: so two steps below at most. The approach is planned from a snapshot a tick
    # old too, so it flies a little faster than its speed (about 1%): the 1.05 covers that.
    assert final_descent_height - 2 * FASTER_APPROACH_STEP * 1.05 < down_range <= final_descent_height


def test_a_final_descent_without_a_down_range_moves_down_from_where_the_landing_approach_ended() -> None:
    # Without a down range, the landing approach ends at its time limit and the final descent is one relative
    # high-level move down: it starts from where the drone holds the approach's target (ADR-0118).
    clock = SimClock()
    drone = flying_drone(clock, tuning=FASTER_APPROACH)
    drone.set_range_reading(RangeDirection.DOWN, RangeReading.invalid())

    drone.land()
    tick_into_the_final_descent(drone, clock)
    height_at_the_start = height_now(drone)
    tick(drone, clock)

    tuning = TAKE_OFF_AND_LANDING_TUNING
    assert height_at_the_start == pytest.approx(tuning.final_descent_height - tuning.landing_approach_aim_below)
    assert height_now(drone) == pytest.approx(height_at_the_start - DESCENT_STEP)


def test_land_during_the_initial_climb_descends_level_from_where_it_is() -> None:
    clock = SimClock()
    drone = MockAdapterWithDefaults(clock)
    drone.connect()
    update_from_a_new_snapshot(drone)
    drone.arm()
    drone.take_off(0.5)
    for _ in range(5):
        tick(drone, clock)

    drone.land()
    heights = tick_until_landed(drone, clock)

    assert heights[0] == pytest.approx(FLOOR_HEIGHT + 5 * CLIMB_STEP - DESCENT_STEP)
    assert heights[-1] == FLOOR_HEIGHT


def test_commands_during_the_final_descent_are_ignored() -> None:
    clock = SimClock()
    drone = flying_drone(clock, tuning=FASTER_APPROACH)
    drone.land()
    tick_into_the_final_descent(drone, clock)
    height_before = height_now(drone)

    drone.move_to(Vector3(1.0, 0.0, 1.0), duration=2.0)
    drone.set_velocity(Vector3(0.5, 0.0, 0.0))
    drone.hover()
    drone.take_off(0.5)
    drone.land()
    tick(drone, clock)

    assert xyz(position_of(snapshot_now(drone))) == pytest.approx((0.0, 0.0, height_before - DESCENT_STEP))


def test_disconnecting_finishes_a_landing_at_once() -> None:
    # The Crazyflie adapter blocks until touchdown; the mock just puts the drone down.
    clock = SimClock()
    drone = flying_drone(clock)
    drone.land()
    tick(drone, clock)

    drone.disconnect()

    assert height_now(drone) == FLOOR_HEIGHT
    assert not status_of(snapshot_now(drone)).is_flying


def test_disconnecting_lands_a_drone_take_off_and_landing_counts_as_airborne_even_if_it_never_flew() -> None:
    # Decided as the Crazyflie adapter decides it, by take-off and landing: a take-off sent to a disarmed drone
    # leaves it on the floor, and the landing at disconnect still goes out.
    clock = SimClock()
    drone = MockAdapterWithDefaults(clock)
    drone.connect()
    update_from_a_new_snapshot(drone)
    drone.take_off(0.5)
    tick(drone, clock)

    drone.disconnect()

    assert drone.command_log == ["connect", "take_off", "disconnect", "land"]


def test_connecting_again_to_a_drone_still_in_the_air_raises_as_the_crazyflie_adapter_does() -> None:
    # After a lost link in flight, the drone is still flying (ADR-0038).
    clock = SimClock()
    drone = flying_drone(clock)
    drone.lose_link()
    with pytest.raises(ConnectionError):
        drone.take_snapshot(TICK)
    drone.disconnect()

    with pytest.raises(RuntimeError, match="still flying"):
        drone.connect()


# --- Steering mode, move-to mode, hover --------------------------------------------


def test_set_velocity_moves_the_drone_by_velocity_times_dt() -> None:
    clock = SimClock()
    drone = flying_drone(clock, height=0.5)

    drone.set_velocity(Vector3(0.2, -0.1, 0.0))
    tick(drone, clock, 0.4)

    assert xyz(position_of(snapshot_now(drone))) == pytest.approx((0.08, -0.04, 0.5))


def test_streaming_a_velocity_every_tick_keeps_the_drone_moving() -> None:
    clock = SimClock()
    drone = flying_drone(clock)

    for _ in range(30):  # 3 seconds of 10 Hz ticks
        drone.set_velocity(Vector3(0.1, 0.0, 0.0))
        tick(drone, clock, 0.1)

    assert status_of(snapshot_now(drone)).is_flying
    assert position_of(snapshot_now(drone)).x == pytest.approx(0.3)


def test_the_drone_stops_following_a_velocity_that_stops_arriving() -> None:
    clock = SimClock()
    drone = flying_drone(clock)
    skip_to_a_whole_second(clock)
    update_from_a_new_snapshot(drone)  # the command's tick: commands take its snapshot's time (ADR-0104)

    drone.set_velocity(Vector3(0.2, 0.0, 0.0))
    tick(drone, clock, SETPOINT_LEVEL_OUT_AFTER + 0.01)  # no new set_velocity for longer than the drone waits

    snapshot = snapshot_now(drone)
    assert snapshot.velocity_estimate is not None
    assert snapshot.velocity_estimate.value == Vector3.ZERO
    assert status_of(snapshot).is_flying


def test_the_level_out_keeps_the_vertical_speed() -> None:
    clock = SimClock()
    drone = flying_drone(clock)
    skip_to_a_whole_second(clock)
    update_from_a_new_snapshot(drone)  # the command's tick: commands take its snapshot's time (ADR-0104)

    drone.set_velocity(Vector3(0.2, 0.0, 0.1))
    tick(drone, clock, SETPOINT_LEVEL_OUT_AFTER + 0.01)

    snapshot = snapshot_now(drone)
    assert snapshot.velocity_estimate is not None
    assert snapshot.velocity_estimate.value == Vector3(0.0, 0.0, 0.1)
    assert status_of(snapshot).is_flying


def test_the_drone_still_follows_a_velocity_for_exactly_its_wait_before_it_stops_following() -> None:
    clock = SimClock()
    drone = flying_drone(clock)
    skip_to_a_whole_second(clock)
    update_from_a_new_snapshot(drone)  # the command's tick: commands take its snapshot's time (ADR-0104)

    drone.set_velocity(Vector3(0.2, 0.0, 0.0))
    tick(drone, clock, SETPOINT_LEVEL_OUT_AFTER)

    snapshot = snapshot_now(drone)
    assert snapshot.velocity_estimate is not None
    assert snapshot.velocity_estimate.value == Vector3(0.2, 0.0, 0.0)


def test_the_drone_still_flies_when_velocities_stop_arriving_for_exactly_the_wait_before_the_motors_cut() -> None:
    clock = SimClock()
    drone = flying_drone(clock)
    skip_to_a_whole_second(clock)
    update_from_a_new_snapshot(drone)  # the command's tick: commands take its snapshot's time (ADR-0104)

    drone.set_velocity(Vector3(0.2, 0.0, 0.0))
    tick(drone, clock, SETPOINT_CUT_MOTORS_AFTER)

    assert status_of(snapshot_now(drone)).is_flying


def test_the_drone_drops_when_velocities_stop_arriving_for_too_long() -> None:
    clock = SimClock()
    drone = flying_drone(clock)
    skip_to_a_whole_second(clock)
    update_from_a_new_snapshot(drone)  # the command's tick: commands take its snapshot's time (ADR-0104)

    drone.set_velocity(Vector3(0.2, 0.0, 0.0))
    tick(drone, clock, SETPOINT_CUT_MOTORS_AFTER + 0.01)

    assert not status_of(snapshot_now(drone)).is_flying
    assert height_now(drone) == FLOOR_HEIGHT


def test_a_descent_stops_at_the_floor() -> None:
    clock = SimClock()
    drone = flying_drone(clock, height=0.5)

    drone.set_velocity(Vector3(0.0, 0.0, -1.5))
    tick(drone, clock, 0.4)  # 0.6 m down from 0.5 m

    snapshot = snapshot_now(drone)
    assert position_of(snapshot).z == FLOOR_HEIGHT
    assert snapshot.velocity_estimate is not None
    assert snapshot.velocity_estimate.value.z == 0.0
    assert status_of(snapshot).is_flying


WORK_TIME = 0.02
"""Seconds of a tick's work time between its snapshot and its update: a time read from the clock in the update would
be this much late."""


def update_after_the_work_time(drone: MockAdapter, clock: SimClock, dt: float = TICK) -> Snapshot:
    """`dt` seconds pass, then a tick whose update starts WORK_TIME after its snapshot. Returns the snapshot."""
    clock.advance(dt)
    snapshot = drone.take_snapshot(dt)
    clock.advance(WORK_TIME)
    drone.update_take_off_and_landing(snapshot)
    return snapshot


def test_the_update_judges_a_velocitys_wait_at_its_snapshots_time() -> None:
    """Every time in the update comes from the snapshot, not the clock (ADR-0104)."""
    clock = SimClock()
    drone = flying_drone(clock)
    skip_to_a_whole_second(clock)
    update_from_a_new_snapshot(drone)  # the command's tick: commands take its snapshot's time (ADR-0104)

    drone.set_velocity(Vector3(0.2, 0.0, 0.0))
    update_after_the_work_time(drone, clock, SETPOINT_LEVEL_OUT_AFTER)  # its snapshot: exactly the wait

    snapshot = snapshot_now(drone)
    assert snapshot.velocity_estimate is not None
    assert snapshot.velocity_estimate.value == Vector3(0.2, 0.0, 0.0)


@pytest.mark.parametrize("is_flow_cut", [False, True], ids=["initial climb", "final descent without flow"])
def test_a_level_setpoint_is_stamped_with_its_ticks_snapshot_time(is_flow_cut: bool) -> None:
    """So the wait before the motors cut counts from the snapshot, not the clock (ADR-0104)."""
    clock = SimClock()
    drone = armed_drone(clock)
    if is_flow_cut:
        drone.cut_flow()
    drone.take_off(0.8)
    while is_flow_cut and height_now(drone) + CLIMB_STEP < TAKE_OFF_AND_LANDING_TUNING.final_descent_height:
        tick(drone, clock)
    # The climb's level setpoint for this tick, or without flow the final descent's first.
    stamped_at = update_after_the_work_time(drone, clock).time

    clock.sleep_until(stamped_at + SETPOINT_CUT_MOTORS_AFTER + WORK_TIME / 2)
    drone.update_take_off_and_landing(drone.take_snapshot(0.0))  # dt 0: it stays put, so only the wait can stop it

    assert not status_of(snapshot_now(drone)).is_flying


def test_the_setpoint_timeout_only_applies_while_streaming() -> None:
    clock = SimClock()
    drone = flying_drone(clock)
    drone.set_velocity(Vector3(0.2, 0.0, 0.0))

    drone.hover()  # hands control back to the drone, ending the stream
    tick(drone, clock, 5.0)

    assert status_of(snapshot_now(drone)).is_flying


def test_hover_stops_the_drone_where_it_is() -> None:
    clock = SimClock()
    drone = flying_drone(clock)
    drone.set_velocity(Vector3(0.3, 0.0, 0.0))

    drone.hover()
    tick(drone, clock, 1.0)

    assert position_of(snapshot_now(drone)) == Vector3(0.0, 0.0, 0.5)


def test_a_high_level_move_reaches_its_target_at_the_end_of_its_duration_and_holds_it() -> None:
    # A straight line at a steady speed: the firmware's move is a smooth curve, but it also ends on time (ADR-0118).
    clock = SimClock()
    drone = flying_drone(clock)

    drone.move_to(Vector3(1.0, 0.0, 0.5), duration=2.0)
    tick(drone, clock, 1.0)
    halfway = position_of(snapshot_now(drone))
    tick(drone, clock, 1.0)
    at_the_end = position_of(snapshot_now(drone))
    tick(drone, clock, 3.0)

    assert xyz(halfway) == pytest.approx((0.5, 0.0, 0.5))
    assert xyz(at_the_end) == pytest.approx((1.0, 0.0, 0.5))
    assert xyz(position_of(snapshot_now(drone))) == pytest.approx((1.0, 0.0, 0.5))


def test_a_move_on_the_floor_is_ignored_even_by_an_armed_drone() -> None:
    clock = SimClock()
    drone = armed_drone(clock)

    drone.move_to(Vector3(0.0, 0.0, 0.5), duration=1.0)
    tick(drone, clock, 2.0)

    snapshot = snapshot_now(drone)
    assert not status_of(snapshot).is_flying
    assert position_of(snapshot).z == FLOOR_HEIGHT


def hover(drone: MockAdapter) -> None:
    drone.hover()


def steer(drone: MockAdapter) -> None:
    drone.set_velocity(Vector3(0.2, 0.0, 0.0))


def move(drone: MockAdapter) -> None:
    drone.move_to(Vector3(1.0, 0.0, 0.5), duration=2.0)


@pytest.mark.parametrize("command", [hover, steer, move])
def test_a_new_movement_command_during_the_high_level_climb_ends_the_take_off(
    command: Callable[[MockAdapter], None],
) -> None:
    """It replaces the climb's move, so waiting out that move's time would refuse moves for no reason."""
    clock = SimClock()
    drone = armed_drone(clock)
    drone.take_off(1.0)
    climb(drone, clock)  # to the hand-over
    is_taking_off_before = is_taking_off(drone.get_flight_state())

    command(drone)

    assert is_taking_off_before
    assert not is_taking_off(drone.get_flight_state())


def test_move_to_rejects_a_non_positive_duration_as_a_bug() -> None:
    drone = flying_drone(SimClock())

    with pytest.raises(ValueError, match="duration"):
        drone.move_to(Vector3(1.0, 0.0, 0.5), duration=0.0)


def test_the_mock_can_arm_only_on_the_floor_while_disarmed_and_never_locks() -> None:
    clock = SimClock()
    drone = MockAdapterWithDefaults(clock)
    drone.connect()
    update_from_a_new_snapshot(drone)
    on_the_floor = status_of(snapshot_now(drone))
    drone.arm()
    tick(drone, clock)
    armed = status_of(snapshot_now(drone))
    drone.emergency_stop()  # locks a real Crazyflie
    tick(drone, clock)
    after_the_emergency_stop = status_of(snapshot_now(drone))

    assert [on_the_floor.can_arm, armed.can_arm, after_the_emergency_stop.can_arm] == [True, False, True]
    assert not any(status.is_locked for status in (on_the_floor, armed, after_the_emergency_stop))


def test_emergency_stop_drops_and_disarms() -> None:
    clock = SimClock()
    drone = flying_drone(clock)

    drone.emergency_stop()
    tick(drone, clock)
    status = status_of(snapshot_now(drone))

    assert not status.is_flying
    assert not status.is_armed


# --- Telemetry ---------------------------------------------------------------------


def test_take_snapshot_neither_moves_the_drone_nor_streams() -> None:
    # The update does both (ADR-0055), so a snapshot shows the end of the previous tick.
    clock = SimClock()
    drone = flying_drone(clock)
    drone.set_velocity(Vector3(0.2, 0.0, 0.0))
    clock.advance(0.4)

    first = drone.take_snapshot(0.4)
    second = drone.take_snapshot(0.4)

    assert position_of(first) == position_of(second) == Vector3(0.0, 0.0, 0.5)
    assert first.position_estimate is not None
    assert first.position_estimate.compute_age(clock.now()) == pytest.approx(0.4)


def test_the_room_is_empty_unless_a_test_says_otherwise() -> None:
    clock = SimClock()
    drone = flying_drone(clock)
    drone.set_range_reading(RangeDirection.FRONT, RangeReading.at_distance(0.3))

    readings = snapshot_now(drone).range_readings

    assert readings.front is not None
    assert readings.front.value == RangeReading.at_distance(0.3)
    assert readings.back is not None
    assert readings.back.value.status is RangeStatus.OUT_OF_RANGE


def test_every_value_streams_again_each_tick_like_a_real_drone() -> None:
    clock = SimClock()
    drone = flying_drone(clock)
    drone.set_battery_voltage(3.7)

    tick(drone, clock, 5.0)
    snapshot = snapshot_now(drone)

    assert snapshot.battery_voltage is not None
    assert snapshot.battery_voltage.value == 3.7
    assert snapshot.battery_voltage.compute_age(clock.now()) == 0.0
    assert snapshot.range_readings.down is not None
    assert snapshot.range_readings.down.compute_age(clock.now()) == 0.0


def test_after_stop_telemetry_nothing_arrives_and_every_value_goes_stale() -> None:
    clock = SimClock()
    drone = flying_drone(clock)

    drone.stop_telemetry()
    drone.set_battery_voltage(3.0)
    tick(drone, clock, 1.0)
    snapshot = snapshot_now(drone)

    assert snapshot.battery_voltage is not None
    assert snapshot.battery_voltage.value == 4.0
    for stamped in [
        snapshot.position_estimate,
        snapshot.velocity_estimate,
        snapshot.battery_voltage,
        snapshot.drone_status,
        snapshot.range_readings.down,
    ]:
        assert stamped is not None
        assert stamped.compute_age(clock.now()) == pytest.approx(1.0)


def fly_then_fail(drone: MockAdapter) -> None:
    with drone:
        update_from_a_new_snapshot(drone)
        drone.arm()
        drone.take_off(0.5)
        raise RuntimeError("behavior bug")


def test_leaving_the_with_block_lands_even_when_code_raises() -> None:
    clock = SimClock()
    drone = MockAdapterWithDefaults(clock)

    with pytest.raises(RuntimeError, match="behavior bug"):
        fly_then_fail(drone)

    assert drone.command_log[-2:] == ["disconnect", "land"]
    assert not status_of(snapshot_now(drone)).is_flying


def test_after_connect_every_telemetry_value_has_arrived() -> None:
    # The drone interface's promise (ADR-0031): the first snapshot has nothing missing.
    clock = SimClock()
    drone = MockAdapterWithDefaults(clock)

    drone.connect()
    snapshot = snapshot_now(drone)

    ranges = snapshot.range_readings
    values = [
        snapshot.position_estimate,
        snapshot.velocity_estimate,
        snapshot.battery_voltage,
        snapshot.drone_status,
        ranges.front,
        ranges.back,
        ranges.left,
        ranges.right,
        ranges.up,
        ranges.down,
    ]
    assert None not in values


def test_taking_over_a_flight_finds_the_drone_armed_and_hovering() -> None:
    clock = SimClock()
    drone = MockAdapterWithDefaults(clock, take_over_flight=True)

    drone.connect()
    snapshot = snapshot_now(drone)

    assert status_of(snapshot).is_armed
    assert status_of(snapshot).is_flying
    assert position_of(snapshot) == Vector3(0.0, 0.0, TAKEN_OVER_HEIGHT)


def test_a_taken_over_drone_can_be_landed() -> None:
    clock = SimClock()
    drone = MockAdapterWithDefaults(clock, take_over_flight=True)
    drone.connect()
    update_from_a_new_snapshot(drone)

    drone.land()

    assert tick_until_landed(drone, clock)[-1] == FLOOR_HEIGHT


def test_without_the_take_over_setting_a_connected_drone_is_on_the_floor() -> None:
    clock = SimClock()
    drone = MockAdapterWithDefaults(clock)

    drone.connect()

    assert not status_of(snapshot_now(drone)).is_flying


# --- The down range follows the height (ADR-0052) ----------------------------------


def down_range_of(snapshot: Snapshot) -> float | None:
    assert snapshot.range_readings.down is not None
    return snapshot.range_readings.down.value.distance


def test_on_the_floor_the_down_range_reads_the_floor_reading() -> None:
    clock = SimClock()
    drone = MockAdapterWithDefaults(clock)
    drone.connect()

    assert down_range_of(snapshot_now(drone)) == FLOOR_DOWN_RANGE


def test_after_a_take_off_the_down_range_reads_the_height() -> None:
    clock = SimClock()

    drone = flying_drone(clock, height=0.8)

    assert down_range_of(snapshot_now(drone)) == 0.8


def test_the_down_range_follows_a_move_and_a_velocity() -> None:
    clock = SimClock()
    drone = flying_drone(clock, height=0.5)

    drone.move_to(Vector3(0.0, 0.0, 1.2), duration=2.0)
    tick(drone, clock, 2.0)
    after_move = down_range_of(snapshot_now(drone))
    drone.set_velocity(Vector3(0.0, 0.0, -0.5))
    tick(drone, clock, 0.4)
    after_velocity = down_range_of(snapshot_now(drone))

    assert after_move == pytest.approx(1.2)
    assert after_velocity == pytest.approx(1.0)


def test_after_landing_the_down_range_reads_the_floor_again() -> None:
    clock = SimClock()
    drone = flying_drone(clock)

    drone.land()
    tick_until_landed(drone, clock)

    assert down_range_of(snapshot_now(drone)) == FLOOR_DOWN_RANGE


def test_the_down_range_never_reads_less_than_the_floor_reading() -> None:
    """Stopped by the floor, the height is below the floor reading, but the down range reads the floor reading."""
    clock = SimClock()
    drone = flying_drone(clock, height=0.5)

    drone.set_velocity(Vector3(0.0, 0.0, -1.5))
    tick(drone, clock, 0.4)  # 0.6 m down from 0.5 m: it stops at the floor

    assert height_now(drone) < FLOOR_DOWN_RANGE
    assert down_range_of(snapshot_now(drone)) == FLOOR_DOWN_RANGE


def test_a_down_range_a_test_sets_stays_as_set_whatever_the_height() -> None:
    clock = SimClock()
    drone = MockAdapterWithDefaults(clock)
    drone.connect()
    update_from_a_new_snapshot(drone)
    drone.set_range_reading(RangeDirection.DOWN, RangeReading.invalid())
    drone.arm()

    drone.take_off(0.5)
    tick(drone, clock)
    snapshot = snapshot_now(drone)

    assert snapshot.range_readings.down is not None
    assert snapshot.range_readings.down.value == RangeReading.invalid()


def test_setting_another_direction_leaves_the_down_range_following_the_height() -> None:
    clock = SimClock()
    drone = flying_drone(clock, height=0.6)

    drone.set_range_reading(RangeDirection.FRONT, RangeReading.at_distance(0.3))

    assert down_range_of(snapshot_now(drone)) == 0.6


def test_a_taken_over_flight_reads_its_height_below() -> None:
    clock = SimClock()
    drone = MockAdapterWithDefaults(clock, take_over_flight=True)

    drone.connect()

    assert down_range_of(snapshot_now(drone)) == TAKEN_OVER_HEIGHT


def test_the_floor_reading_is_a_distance_the_real_drone_reads_at_rest() -> None:
    # 0.019-0.024 m at rest on 2026-11-04: above zero, and far below any flying height.
    assert 0.0 < FLOOR_DOWN_RANGE < 0.05


# --- Buzzer ------------------------------------------------------------------------


def test_buzzer_commands_are_recorded_with_each_tones_pitch() -> None:
    drone = MockAdapterWithDefaults(SimClock())
    drone.connect()
    update_from_a_new_snapshot(drone)

    drone.chirp()
    drone.play_tone(392.0)
    drone.play_tone(523.25)
    drone.silence()

    assert drone.command_log == ["connect", "chirp", "play_tone", "play_tone", "silence"]
    assert drone.tone_pitches == [392.0, 523.25]


@pytest.mark.parametrize("pitch", [0.0, -440.0, math.nan, math.inf])
def test_a_tone_pitch_that_isnt_positive_is_a_bug(pitch: float) -> None:
    drone = MockAdapterWithDefaults(SimClock())
    update_from_a_new_snapshot(drone)

    with pytest.raises(ValueError, match="pitch"):
        drone.play_tone(pitch)

    assert drone.tone_pitches == []


def test_a_buzzer_command_reaches_the_fake_buzzer_on_the_next_tick() -> None:
    # A parameter write takes a while to reach the drone (ADR-0083).
    clock = SimClock()
    drone = MockAdapterWithDefaults(clock)
    drone.connect()
    update_from_a_new_snapshot(drone)

    drone.play_tone(440.0)
    playing_before_the_tick = drone.playing_tone
    tick(drone, clock)

    assert playing_before_the_tick is None
    assert drone.playing_tone == 440.0


@pytest.mark.parametrize("command", ["chirp", "silence"])
def test_a_chirp_or_a_silence_leaves_no_tone_playing(command: str) -> None:
    # A chirp stops by itself (ADR-0053).
    clock = SimClock()
    drone = MockAdapterWithDefaults(clock)
    drone.connect()
    update_from_a_new_snapshot(drone)
    drone.play_tone(440.0)
    tick(drone, clock)

    drone.chirp() if command == "chirp" else drone.silence()
    tick(drone, clock)

    assert drone.playing_tone is None


def test_disconnect_silences_a_tone_left_on_even_one_sent_just_before() -> None:
    # The Crazyflie adapter's silence at shutdown, with its wait (ADR-0083, ADR-0085).
    clock = SimClock()
    drone = MockAdapterWithDefaults(clock)
    drone.connect()
    update_from_a_new_snapshot(drone)
    drone.play_tone(440.0)
    tick(drone, clock)

    drone.play_tone(523.25)  # still on its way
    drone.disconnect()

    assert drone.playing_tone is None
    assert drone.command_log == ["connect", "play_tone", "play_tone", "disconnect"]


# --- A lost link (ADR-0084, ADR-0086) -------------------------------------------------


def test_a_link_lost_after_the_ticks_snapshot_raises_at_the_next_snapshot_not_in_the_rest_of_the_tick() -> None:
    drone = flying_drone(SimClock())
    snapshot = drone.take_snapshot(TICK)
    drone.lose_link()

    drone.update_take_off_and_landing(snapshot)
    drone.hover()
    drone.chirp()

    with pytest.raises(ConnectionError, match="The radio link to the drone was lost"):
        drone.take_snapshot(TICK)
    assert drone.command_log == ["connect", "arm", "take_off", "hover", "chirp"]


def test_after_a_lost_link_in_flight_disconnect_leaves_the_drone_flying_and_says_so(
    caplog: pytest.LogCaptureFixture,
) -> None:
    clock = SimClock()
    drone = flying_drone(clock)
    drone.lose_link()
    with pytest.raises(ConnectionError):
        drone.take_snapshot(TICK)  # the tick's call

    drone.disconnect()  # the tick's error is on its way: no second one

    assert drone.command_log == ["connect", "arm", "take_off", "disconnect"]
    assert "the link is lost and the drone is possibly still flying" in caplog.messages[-1]


def test_a_link_lost_on_the_floor_since_the_last_snapshot_makes_disconnect_raise_and_says_the_drone_wasnt_flying(
    caplog: pytest.LogCaptureFixture,
) -> None:
    drone = MockAdapterWithDefaults(SimClock())
    drone.connect()
    drone.lose_link()

    with pytest.raises(ConnectionError):
        drone.disconnect()

    assert caplog.messages[-1] == "Closing without landing: the link is lost. The drone wasn't flying."


def test_connecting_again_drops_the_snapshot_as_the_crazyflie_adapter_does() -> None:
    """Commands raise again until the new connection's first update (ADR-0104)."""
    drone = MockAdapterWithDefaults(SimClock())
    drone.connect()
    update_from_a_new_snapshot(drone)
    drone.disconnect()
    drone.connect()

    with pytest.raises(RuntimeError, match="No snapshot yet"):
        drone.arm()


@pytest.mark.parametrize("is_link_lost", [False, True], ids=["link open", "link lost"])
def test_connecting_while_connected_raises_as_the_crazyflie_adapter_does(is_link_lost: bool) -> None:
    """So a program's tests on the mock catch a second connect (ADR-0102)."""
    drone = flying_drone(SimClock())
    if is_link_lost:
        drone.lose_link()

    with pytest.raises(RuntimeError, match="disconnect"):
        drone.connect()

    assert drone.command_log == ["connect", "arm", "take_off"]


def test_a_lost_link_drops_buzzer_commands_still_on_their_way() -> None:
    drone = MockAdapterWithDefaults(SimClock())
    drone.connect()
    update_from_a_new_snapshot(drone)
    drone.play_tone(440.0)

    drone.lose_link()
    with pytest.raises(ConnectionError):
        drone.disconnect()

    assert drone.playing_tone is None  # the tone never reached the drone, and nor did a silence


def test_a_link_lost_after_the_ticks_snapshot_drops_buzzer_commands_still_on_their_way() -> None:
    # The rest of the tick still runs after such a loss, the update included (ADR-0086).
    drone = MockAdapterWithDefaults(SimClock())
    drone.connect()
    update_from_a_new_snapshot(drone)
    drone.play_tone(440.0)
    snapshot = drone.take_snapshot(TICK)
    drone.lose_link()

    drone.update_take_off_and_landing(snapshot)

    assert drone.playing_tone is None


# --- The flow (ADR-0054) ---------------------------------------------------------------


def uncertainty_now(drone: MockAdapter) -> float:
    uncertainty = snapshot_now(drone).velocity_uncertainty
    assert uncertainty is not None
    return uncertainty.value


def armed_drone(clock: SimClock) -> MockAdapter:
    drone = MockAdapterWithDefaults(clock)
    drone.connect()
    update_from_a_new_snapshot(drone)
    drone.arm()
    return drone


def climb(drone: MockAdapter, clock: SimClock) -> list[float]:
    """Tick until the initial climb is over. Returns each tick's height."""
    heights: list[float] = []
    while is_in_initial_climb(tick_context_with_defaults(drone).flight_state) or not heights:
        if len(heights) > 100:
            pytest.fail("the initial climb never ended")
        tick(drone, clock)
        heights.append(height_now(drone))
    return heights


def test_over_a_dark_floor_the_velocity_uncertainty_is_high_below_its_height() -> None:
    clock = SimClock()
    drone = armed_drone(clock)
    lit = uncertainty_now(drone)

    drone.set_dark_floor(0.2)

    assert lit < READING_LIMITS.flow_velocity_uncertainty < uncertainty_now(drone)


def test_a_climb_whose_flow_arrives_exactly_where_it_ends_hands_over() -> None:
    clock = SimClock()
    drone = armed_drone(clock)
    # The height the climb ends at, summed tick by tick as the mock moves.
    end_height = FLOOR_HEIGHT
    while end_height < TAKE_OFF_AND_LANDING_TUNING.final_descent_height:
        end_height += TAKE_OFF_AND_LANDING_TUNING.initial_climb_speed * TICK
    drone.set_dark_floor(end_height)

    drone.take_off(0.8)
    climb(drone, clock)
    tick(drone, clock, 5.0)

    assert height_now(drone) == pytest.approx(0.8)


@pytest.mark.parametrize(
    "dark_floor_height", [TAKE_OFF_AND_LANDING_TUNING.final_descent_height + 0.05, None], ids=["dark floor", "flow cut"]
)
def test_a_climb_without_flow_at_the_final_descent_height_lands_there(dark_floor_height: float | None) -> None:
    clock = SimClock()
    drone = armed_drone(clock)
    if dark_floor_height is None:
        drone.cut_flow()
    else:
        drone.set_dark_floor(dark_floor_height)

    drone.take_off(0.8)
    heights = climb(drone, clock) + tick_until_landed(drone, clock)

    # The climb decides from a snapshot a tick old, so it may climb one step past where it should end.
    assert max(heights) == pytest.approx(TAKE_OFF_AND_LANDING_TUNING.final_descent_height, abs=2 * CLIMB_STEP)
    assert not status_of(snapshot_now(drone)).is_flying


def test_the_drone_is_possibly_flying_from_the_take_off_to_touchdown() -> None:
    clock = SimClock()
    drone = armed_drone(clock)
    assert not is_possibly_flying_this_tick(tick_context_with_defaults(drone))

    drone.take_off(0.8)
    climb(drone, clock)
    assert is_possibly_flying_this_tick(tick_context_with_defaults(drone))

    drone.land()
    tick_until_landed(drone, clock)
    assert not is_possibly_flying_this_tick(tick_context_with_defaults(drone))


def test_a_flow_cut_in_flight_fails_the_pre_check_so_the_failsafe_lands() -> None:
    clock = SimClock()
    drone = flying_drone(clock)
    safety_layer = SafetyLayer(drone)

    drone.cut_flow()
    tick(drone, clock)

    assert not safety_layer.pre_check(tick_context_with_defaults(drone))
    safety_layer.send(())
    assert drone.command_log[-1] == "land"


def test_an_estimate_reset_on_the_floor_puts_the_estimate_at_the_reset_point() -> None:
    clock = SimClock()
    drone = flying_drone(clock)
    drone.move_to(Vector3(1.0, -2.0, 0.5), 1.0)
    drone.land()
    tick_until_landed(drone, clock)

    drone.reset_estimate()

    assert xyz(position_of(snapshot_now(drone)))[:2] == (0.0, 0.0)


def test_an_estimate_reset_in_flight_is_ignored() -> None:
    clock = SimClock()
    drone = flying_drone(clock)
    drone.move_to(Vector3(1.0, -2.0, 0.5), 1.0)
    tick(drone, clock, 1.0)

    drone.reset_estimate()
    tick(drone, clock)

    assert xyz(position_of(snapshot_now(drone)))[:2] == (1.0, -2.0)


def test_an_estimate_reset_in_the_same_tick_as_a_take_off_is_ignored() -> None:
    # The tick's snapshot says on the floor, so only the flight state knows about the take-off.
    clock = SimClock()
    drone = flying_drone(clock)
    drone.move_to(Vector3(1.0, -2.0, 0.5), 1.0)
    tick(drone, clock, 1.0)
    tick(drone, clock)  # the landing goes straight down from where this snapshot has the drone
    drone.land()
    tick_until_landed(drone, clock)
    tick(drone, clock)

    drone.take_off(0.8)
    drone.reset_estimate()

    assert xyz(position_of(snapshot_now(drone)))[:2] == pytest.approx((1.0, -2.0))
