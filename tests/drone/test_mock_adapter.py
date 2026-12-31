"""The mock adapter: its fake drone, its telemetry, its buzzer and its link, all as close to the real drone as a test
needs."""

import re
from collections.abc import Callable

import pytest
from tests.default_tuning import READING_LIMITS
from tests.limit_test_helpers import TIME_LIMIT_STEP, limit_cases_in_seconds

from crazyflie_behavior.drone.connection_helpers import LinkClosure
from crazyflie_behavior.drone.fake_drone import FLOOR_HEIGHT, SETPOINT_CUT_MOTORS_AFTER, SETPOINT_LEVEL_OUT_AFTER
from crazyflie_behavior.drone.mock_adapter import FLOOR_DOWN_RANGE, TAKEN_OVER_HEIGHT, MockAdapter
from crazyflie_behavior.drone_commands import (
    Arm,
    Chirp,
    DroneCommand,
    HighLevelMove,
    LevelSetpoint,
    RelativeHighLevelMove,
    ResetEstimate,
    Silence,
    StopMotors,
    Tone,
    VelocitySetpoint,
)
from crazyflie_behavior.flight_state import FlightState, start_flight
from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.snapshot import DroneStatus, RangeDirection, RangeReading, RangeStatus, Snapshot, Stamped
from crazyflie_behavior.timing.clock import SimClock

TICK = 0.05


def tick(drone: MockAdapter, clock: SimClock, dt: float = TICK) -> Snapshot:
    """`dt` seconds pass, then a tick takes its snapshot. Returns what the drone streams after it."""
    clock.advance(dt)
    drone.take_snapshot(dt)
    return drone.take_snapshot(0.0)


def drone_on_the_floor(clock: SimClock) -> MockAdapter:
    drone = MockAdapter(clock)
    drone.connect()
    drone.take_snapshot(0.0)
    return drone


def flying_drone(clock: SimClock, height: float = 0.5) -> MockAdapter:
    drone = drone_on_the_floor(clock)
    drone.send(Arm())
    drone.send(HighLevelMove(Vector3(0.0, 0.0, height), 1.0))
    tick(drone, clock, 1.0)
    return drone


def value_of[T](stamped: Stamped[T] | None) -> T:
    assert stamped is not None
    return stamped.value


def status_of(snapshot: Snapshot) -> DroneStatus:
    return value_of(snapshot.drone_status)


def xyz(position: Vector3) -> tuple[float, float, float]:
    """For comparing with pytest.approx."""
    return (position.x, position.y, position.z)


# --- The fake drone --------------------------------------------------------------------


def test_a_velocity_setpoint_moves_the_drone_by_velocity_times_dt(sim_clock: SimClock) -> None:
    drone = flying_drone(sim_clock)

    drone.send(VelocitySetpoint(Vector3(0.2, -0.1, 0.0), 0.0))
    after = tick(drone, sim_clock, 0.4)

    assert xyz(value_of(after.position_estimate)) == pytest.approx((0.08, -0.04, 0.5))


@pytest.mark.parametrize(
    ("seconds_without_one", "velocity"),
    [
        (SETPOINT_LEVEL_OUT_AFTER, Vector3(0.2, 0.0, 0.1)),
        (SETPOINT_LEVEL_OUT_AFTER + TIME_LIMIT_STEP, Vector3(0.0, 0.0, 0.1)),
        (SETPOINT_CUT_MOTORS_AFTER, Vector3(0.0, 0.0, 0.1)),
        (SETPOINT_CUT_MOTORS_AFTER + TIME_LIMIT_STEP, Vector3.ZERO),
    ],
    ids=["follows it", "levels out, still climbing", "just before the cut", "dropped"],
)
def test_the_drone_levels_out_then_drops_once_velocity_setpoints_stop(
    seconds_without_one: float, velocity: Vector3, sim_clock: SimClock
) -> None:
    """So a stream someone forgot to send every tick fails in tests as it would in the air."""
    drone = flying_drone(sim_clock)

    drone.send(VelocitySetpoint(Vector3(0.2, 0.0, 0.1), 0.0))
    after = tick(drone, sim_clock, seconds_without_one)

    assert value_of(after.velocity_estimate) == velocity
    assert status_of(after).is_flying == (velocity != Vector3.ZERO)


@pytest.mark.parametrize(("seconds_without_one", "is_dropped"), limit_cases_in_seconds(SETPOINT_CUT_MOTORS_AFTER))
def test_the_drone_drops_once_level_setpoints_stop_and_a_late_one_cant_start_it_again(
    seconds_without_one: float, is_dropped: bool, sim_clock: SimClock
) -> None:
    drone = flying_drone(sim_clock)

    drone.send(LevelSetpoint(0.0))
    after = tick(drone, sim_clock, seconds_without_one)
    drone.send(LevelSetpoint(0.0))
    after_a_late_one = tick(drone, sim_clock)

    assert status_of(after).is_flying == status_of(after_a_late_one).is_flying == (not is_dropped)


def test_a_high_level_move_reaches_its_target_at_its_end_and_holds_it(sim_clock: SimClock) -> None:
    """A straight line at a steady speed: the firmware's move is a smooth curve, but it also ends on time (ADR-0118).
    The setpoint stream before it is over, so nothing cuts the motors."""
    drone = flying_drone(sim_clock)
    drone.send(VelocitySetpoint(Vector3(0.3, 0.0, 0.0), 0.0))

    drone.send(HighLevelMove(Vector3(1.0, 0.0, 0.5), 2.0))
    snapshots = [tick(drone, sim_clock, seconds) for seconds in (1.0, 1.0, 3.0)]

    assert [value_of(snapshot.velocity_estimate).x for snapshot in snapshots] == [0.5, 0.0, 0.0]
    positions = [xyz(value_of(snapshot.position_estimate)) for snapshot in snapshots]
    assert positions == [pytest.approx(expected) for expected in ((0.5, 0.0, 0.5), (1.0, 0.0, 0.5), (1.0, 0.0, 0.5))]
    assert status_of(snapshots[-1]).is_flying


def test_a_relative_move_starts_from_where_the_drone_is(sim_clock: SimClock) -> None:
    drone = flying_drone(sim_clock)
    drone.send(HighLevelMove(Vector3(1.0, 0.0, 0.5), 2.0))
    tick(drone, sim_clock, 1.0)

    drone.send(RelativeHighLevelMove(Vector3(0.0, 0.0, -0.25), 1.0))
    after = tick(drone, sim_clock, 1.0)

    assert xyz(value_of(after.position_estimate)) == pytest.approx((0.5, 0.0, 0.25))


@pytest.mark.parametrize(
    ("command", "starts_the_motors"),
    [
        (LevelSetpoint(0.5), True),
        (HighLevelMove(Vector3(0.0, 0.0, 0.5), 1.0), True),
        (VelocitySetpoint(Vector3(0.0, 0.0, 0.5), 0.0), False),
    ],
)
def test_only_a_level_setpoint_or_a_high_level_move_starts_an_armed_drones_motors(
    command: DroneCommand, starts_the_motors: bool, sim_clock: SimClock
) -> None:
    """As on the drone (ADR-0039). A disarmed drone ignores every one."""
    disarmed, armed = drone_on_the_floor(sim_clock), drone_on_the_floor(sim_clock)
    armed.send(Arm())

    for drone in (disarmed, armed):
        drone.send(command)
        tick(drone, sim_clock)

    assert not disarmed.fake_drone.is_flying
    assert armed.fake_drone.is_flying == starts_the_motors


def test_a_descent_stops_at_the_floor_with_the_motors_running(sim_clock: SimClock) -> None:
    drone = flying_drone(sim_clock)

    drone.send(VelocitySetpoint(Vector3(0.0, 0.0, -1.5), 0.0))
    after = tick(drone, sim_clock, 0.4)  # 0.6 m down from 0.5 m

    assert value_of(after.position_estimate).z == FLOOR_HEIGHT
    assert value_of(after.velocity_estimate).z == 0.0
    assert value_of(after.range_readings.down).distance == FLOOR_DOWN_RANGE  # it never reads less
    assert status_of(after).is_flying


def test_the_mock_can_arm_only_on_the_floor_while_disarmed_and_never_locks(sim_clock: SimClock) -> None:
    drone = drone_on_the_floor(sim_clock)
    on_the_floor = status_of(tick(drone, sim_clock))
    drone.send(Arm())
    armed = status_of(tick(drone, sim_clock))
    drone.send(LevelSetpoint(0.5))
    flying = status_of(tick(drone, sim_clock))
    drone.emergency_stop()  # it drops, and locks a real Crazyflie
    dropped = status_of(tick(drone, sim_clock))

    statuses = [on_the_floor, armed, flying, dropped]
    assert [status.can_arm for status in statuses] == [True, False, False, True]
    assert [status.is_armed for status in statuses] == [False, True, True, False]
    assert [status.is_flying for status in statuses] == [False, False, True, False]
    assert not any(status.is_locked for status in statuses)


def test_an_estimate_reset_puts_the_estimate_at_the_reset_point(sim_clock: SimClock) -> None:
    drone = flying_drone(sim_clock)
    drone.send(HighLevelMove(Vector3(1.0, -2.0, 0.5), 1.0))
    tick(drone, sim_clock, 1.0)
    drone.send(StopMotors())

    drone.send(ResetEstimate())
    after = tick(drone, sim_clock)

    assert value_of(after.position_estimate) == Vector3(0.0, 0.0, FLOOR_HEIGHT)


# --- Telemetry ---------------------------------------------------------------------


def test_what_a_command_does_shows_two_snapshots_later(sim_clock: SimClock) -> None:
    """Never in the same tick, nor in the next one, as on the real drone (ADR-0055)."""
    drone = drone_on_the_floor(sim_clock)

    drone.send(Arm())
    armed: list[bool] = []
    for _ in range(2):
        sim_clock.advance(TICK)
        armed.append(status_of(drone.take_snapshot(TICK)).is_armed)

    assert armed == [False, True]


def test_every_value_has_arrived_after_connect_and_streams_again_each_tick(sim_clock: SimClock) -> None:
    """The drone interface's promise (ADR-0031): the first snapshot has nothing missing."""
    drone = MockAdapter(sim_clock)
    drone.connect()
    drone.set_battery_voltage(3.7)

    first = drone.take_snapshot(0.0)
    later = tick(drone, sim_clock, 5.0)

    for snapshot in (first, later):
        ranges = snapshot.range_readings
        stamped = [
            snapshot.position_estimate,
            snapshot.velocity_estimate,
            snapshot.velocity_uncertainty,
            snapshot.battery_voltage,
            snapshot.drone_status,
            *(ranges.front, ranges.back, ranges.left, ranges.right, ranges.up, ranges.down),
        ]
        assert [value is not None and value.compute_age(snapshot.time) == 0.0 for value in stamped] == [True] * 11
        assert value_of(snapshot.battery_voltage) == 3.7


def test_after_stop_telemetry_nothing_arrives_and_every_value_goes_stale(sim_clock: SimClock) -> None:
    drone = flying_drone(sim_clock)

    drone.stop_telemetry()
    drone.set_battery_voltage(3.0)
    drone.set_range_reading(RangeDirection.DOWN, RangeReading.invalid())
    after = tick(drone, sim_clock, 1.0)

    assert value_of(after.battery_voltage) == 4.0
    assert value_of(after.range_readings.down).distance == 0.5
    for stamped in [after.position_estimate, after.battery_voltage, after.drone_status, after.range_readings.down]:
        assert stamped is not None
        assert stamped.compute_age(sim_clock.now()) == pytest.approx(1.0)


def test_taking_over_a_flight_finds_the_drone_armed_and_hovering(sim_clock: SimClock) -> None:
    drone = MockAdapter(sim_clock, take_over_flight=True)

    flight_state = drone.connect()
    snapshot = drone.take_snapshot(0.0)

    assert flight_state.was_taken_over
    assert status_of(snapshot).is_armed
    assert status_of(snapshot).is_flying
    assert value_of(snapshot.position_estimate) == Vector3(0.0, 0.0, TAKEN_OVER_HEIGHT)
    assert value_of(snapshot.range_readings.down).distance == TAKEN_OVER_HEIGHT


def test_the_down_range_reads_the_height_until_a_test_sets_it(sim_clock: SimClock) -> None:
    """The other directions read nothing in the empty room, and setting one leaves the down range alone (ADR-0052)."""
    drone = drone_on_the_floor(sim_clock)
    down: list[float | None] = [value_of(tick(drone, sim_clock).range_readings.down).distance]
    drone.set_range_reading(RangeDirection.FRONT, RangeReading.at_distance(0.3))
    drone.send(Arm())
    drone.send(HighLevelMove(Vector3(0.0, 0.0, 0.8), 1.0))
    ranges = tick(drone, sim_clock, 1.0).range_readings
    down.append(value_of(ranges.down).distance)

    drone.set_range_reading(RangeDirection.DOWN, RangeReading.invalid())
    after = tick(drone, sim_clock).range_readings

    assert down == [FLOOR_DOWN_RANGE, 0.8]
    assert value_of(ranges.front) == value_of(after.front) == RangeReading.at_distance(0.3)
    assert value_of(ranges.back).status is RangeStatus.OUT_OF_RANGE
    assert value_of(after.down) == RangeReading.invalid()


def darken_the_floor(drone: MockAdapter) -> None:
    drone.set_dark_floor(0.2)


def cut_the_flow(drone: MockAdapter) -> None:
    drone.cut_flow()


@pytest.mark.parametrize(
    ("lose_flow", "has_flow_high_up"), [(darken_the_floor, True), (cut_the_flow, False)], ids=["dark floor", "flow cut"]
)
def test_the_velocity_uncertainty_is_high_without_flow(
    lose_flow: Callable[[MockAdapter], None], has_flow_high_up: bool, sim_clock: SimClock
) -> None:
    """A dark floor gives none below a height, and a cut gives none at all (ADR-0054)."""

    def has_flow(drone: MockAdapter) -> bool:
        return value_of(drone.take_snapshot(0.0).velocity_uncertainty) <= READING_LIMITS.flow_velocity_uncertainty

    low, high = drone_on_the_floor(sim_clock), flying_drone(sim_clock)
    had_flow = has_flow(low) and has_flow(high)
    lose_flow(low)
    lose_flow(high)

    assert had_flow
    assert not has_flow(low)
    assert has_flow(high) == has_flow_high_up


# --- Buzzer ------------------------------------------------------------------------


def test_a_buzzer_command_reaches_the_fake_buzzer_on_the_next_tick(sim_clock: SimClock) -> None:
    """A parameter write takes a while to reach the drone (ADR-0083)."""
    drone = drone_on_the_floor(sim_clock)

    drone.send(Tone(440.0))
    playing_before_the_tick = drone.playing_tone
    tick(drone, sim_clock)

    assert playing_before_the_tick is None
    assert drone.playing_tone == 440.0


@pytest.mark.parametrize("command", [Chirp(), Silence()])
def test_a_chirp_or_a_silence_leaves_no_tone_playing(command: DroneCommand, sim_clock: SimClock) -> None:
    """A chirp stops by itself (ADR-0053)."""
    drone = drone_on_the_floor(sim_clock)
    drone.send(Tone(440.0))
    tick(drone, sim_clock)

    drone.send(command)
    tick(drone, sim_clock)

    assert drone.playing_tone is None


def test_disconnect_silences_a_tone_left_on_even_one_sent_just_before(sim_clock: SimClock) -> None:
    """The Crazyflie adapter's silence at shutdown, with its wait (ADR-0083, ADR-0085)."""
    drone = drone_on_the_floor(sim_clock)
    drone.send(Tone(440.0))
    tick(drone, sim_clock)

    drone.send(Tone(523.25))  # still on its way
    drone.disconnect(FlightState())

    assert drone.playing_tone is None


# --- Connecting and closing ----------------------------------------------------------


@pytest.mark.parametrize("is_link_lost", [False, True], ids=["link open", "link lost"])
def test_connecting_while_connected_raises_as_the_crazyflie_adapter_does(
    is_link_lost: bool, sim_clock: SimClock
) -> None:
    """So a program's tests on the mock catch a second connect (ADR-0102)."""
    drone = flying_drone(sim_clock)
    if is_link_lost:
        drone.lose_link()

    with pytest.raises(RuntimeError, match=re.escape("call disconnect() first")):
        drone.connect()


def test_the_last_resort_landing_puts_the_drone_down_at_once(
    sim_clock: SimClock, caplog: pytest.LogCaptureFixture
) -> None:
    drone = flying_drone(sim_clock)

    drone.disconnect(start_flight(FlightState(), sim_clock.now()))

    assert drone.link_closure is LinkClosure.LAST_RESORT_LANDING
    assert not status_of(drone.take_snapshot(0.0)).is_flying
    assert "as a last resort" in caplog.text


def test_connecting_to_a_drone_still_in_the_air_raises_as_the_crazyflie_adapter_does(sim_clock: SimClock) -> None:
    """A program that closed without landing left it there (ADR-0038)."""
    drone = flying_drone(sim_clock)
    drone.disconnect(None)

    with pytest.raises(RuntimeError, match="still flying: run the rescue landing"):
        drone.connect()


# --- A lost link (ADR-0084, ADR-0086) -------------------------------------------------


def test_after_a_lost_link_the_next_snapshot_raises_and_disconnect_says_the_drone_may_still_fly(
    sim_clock: SimClock, caplog: pytest.LogCaptureFixture
) -> None:
    drone = flying_drone(sim_clock)
    drone.lose_link()
    drone.send(Chirp())  # the rest of the tick's commands never raise

    with pytest.raises(ConnectionError, match="The radio link to the drone was lost"):
        drone.take_snapshot(TICK)
    drone.disconnect(start_flight(FlightState(), sim_clock.now()))  # the tick's error is on its way: no second one

    assert drone.fake_drone.is_flying
    assert drone.link_closure is None
    assert "the link is lost and the drone is possibly still flying" in caplog.messages[-1]


def test_a_link_lost_since_the_last_snapshot_makes_disconnect_raise_and_drops_a_tone_on_its_way(
    sim_clock: SimClock, caplog: pytest.LogCaptureFixture
) -> None:
    drone = drone_on_the_floor(sim_clock)
    drone.send(Tone(440.0))
    drone.lose_link()

    with pytest.raises(ConnectionError, match="The radio link to the drone was lost"):
        drone.disconnect(FlightState())

    assert drone.playing_tone is None
    assert caplog.messages[-1] == "Closing without landing: the link is lost. The drone wasn't flying."
