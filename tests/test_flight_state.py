"""The flight state: what each snapshot and each send adds to it, why a flight phase ends, and what it says about
touchdown and the final descent's time limit."""

import math
from collections.abc import Callable
from dataclasses import replace

import pytest
from tests.command_examples import COMMAND_EXAMPLES
from tests.default_tuning import (
    ALL_DIFFERENT_TAKE_OFF_AND_LANDING_TUNING,
    READING_LIMITS,
    TAKE_OFF_AND_LANDING_TUNING,
)
from tests.limit_test_helpers import limit_cases_in_seconds
from tests.type_alias_helpers import one_case_per_class_in

from crazyflie_behavior.drone_commands import (
    HighLevelDescent,
    HighLevelMove,
    LevelSetpoint,
    MovementCommand,
    RelativeHighLevelMove,
    StartTakeOff,
    VelocitySetpoint,
)
from crazyflie_behavior.flight_state import (
    Cruise,
    FinalDescent,
    FlightPhase,
    FlightState,
    InitialClimb,
    LandingApproach,
    PhaseEndReason,
    SentMovement,
    SteadyClimb,
    add_down_range,
    add_movement,
    compute_final_descent_time_limit,
    end_flight_with_motor_stop,
    get_fresh_down_distance,
    get_highest_down_distance,
    get_or_make_landing_approach,
    get_or_make_steady_climb,
    get_phase_end_reason,
    has_fresh_flow,
    has_touched_down,
    is_final_descent_time_limit_up,
    is_in_initial_climb,
    is_landing,
    is_possibly_flying,
    is_taking_off,
    make_taken_over_flight,
    start_flight,
    start_phase,
)
from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.reading_limits import compute_in_flight_velocity_uncertainty_limit
from crazyflie_behavior.snapshot import DroneStatus, RangeReading, RangeReadings, Snapshot, Stamped

TUNING = TAKE_OFF_AND_LANDING_TUNING
NOW = 100.0
FRESH = NOW - 0.05
STALE = NOW - READING_LIMITS.stale_after - 0.01
FLYING = FlightState(flight_started_at=-10.0)
"""In a flight that started a while ago, with no down range yet."""
WITH_FLOW = READING_LIMITS.flow_velocity_uncertainty / 3
"""Meters per second: a velocity uncertainty with flow arriving."""
LEVEL_DESCENT = LevelSetpoint(-TUNING.final_descent_speed)
HIGH_LEVEL_DESCENT = HighLevelDescent(distance=1.0, duration=1.0 / TUNING.final_descent_speed)
LEVEL = FinalDescent(is_level=True)
BLIND = FinalDescent(is_level=False)


def snapshot_with(
    down: RangeReading | None = None,
    down_arrived: float = FRESH,
    height: float | None = None,
    height_arrived: float = FRESH,
    velocity_uncertainty: float | None = None,
    velocity_uncertainty_arrived: float = FRESH,
    time: float = NOW,
) -> Snapshot:
    return Snapshot(
        time=time,
        dt=0.05,
        position_estimate=(None if height is None else Stamped(Vector3(0.0, 0.0, height), height_arrived, None)),
        velocity_estimate=None,
        velocity_uncertainty=(
            None if velocity_uncertainty is None else Stamped(velocity_uncertainty, velocity_uncertainty_arrived, None)
        ),
        range_readings=RangeReadings(
            front=None,
            back=None,
            left=None,
            right=None,
            up=None,
            down=None if down is None else Stamped(down, down_arrived, None),
        ),
        battery_voltage=None,
        drone_status=None,
    )


def snapshot_at(time: float) -> Snapshot:
    """A snapshot taken at `time`, with no readings."""
    return snapshot_with(time=time)


def down_reading_at(distance: float, time: float) -> Snapshot:
    """A snapshot taken at `time`, with a down range that arrived then."""
    return snapshot_with(down=RangeReading.at_distance(distance), down_arrived=time, time=time)


def low_reading_at(time: float) -> Snapshot:
    """A snapshot taken at `time`, with a low down range that arrived then."""
    return down_reading_at(0.02, time)


def after(flight_state: FlightState, *snapshots: Snapshot) -> FlightState:
    """`flight_state` with each snapshot's down range added, in order."""
    for snapshot in snapshots:
        flight_state = add_down_range(flight_state, snapshot, READING_LIMITS, TUNING)
    return flight_state


def descending_from(time: float) -> FlightState:
    """In a level final descent first sent at `time`, with no down range yet."""
    return replace(add_movement(FLYING, LEVEL_DESCENT, LEVEL, time, TUNING), phase=LEVEL)


# --- The flight -------------------------------------------------------------------------


ON_THE_FLOOR = DroneStatus(
    is_armed=True, is_flying=False, is_crashed=False, is_tumbled=False, can_arm=False, is_locked=False
)
IN_THE_AIR = replace(ON_THE_FLOOR, is_flying=True)


@pytest.mark.parametrize(
    ("flight_state", "drone_status", "is_it"),
    [
        pytest.param(FlightState(), Stamped(IN_THE_AIR, FRESH, None), False, id="after our own motor stop"),
        pytest.param(FLYING, Stamped(IN_THE_AIR, FRESH, None), True, id="the status says flying"),
        pytest.param(FLYING, Stamped(ON_THE_FLOOR, FRESH, None), False, id="the status says on the floor"),
        pytest.param(FLYING, Stamped(ON_THE_FLOOR, STALE, None), True, id="a stale status"),
        pytest.param(FLYING, None, True, id="no status"),
    ],
)
def test_the_drone_is_possibly_flying_in_a_flight_unless_a_fresh_status_says_its_on_the_floor(
    flight_state: FlightState, drone_status: Stamped[DroneStatus] | None, is_it: bool
) -> None:
    """The status goes on saying flying for a while after the motors stop, so it doesn't count without a flight."""
    snapshot = replace(snapshot_at(NOW), drone_status=drone_status)

    assert is_possibly_flying(flight_state, snapshot, READING_LIMITS, TUNING) is is_it


@pytest.mark.parametrize(
    ("time", "is_over"), limit_cases_in_seconds(TUNING.take_off_status_grace, crossed_at_the_limit=True)
)
def test_the_status_may_say_on_the_floor_for_a_while_after_a_take_off_but_not_after_a_take_over(
    time: float, is_over: bool
) -> None:
    snapshot = replace(snapshot_at(time), drone_status=Stamped(ON_THE_FLOOR, time, None))

    after_a_take_off = is_possibly_flying(start_flight(FlightState(), 0.0), snapshot, READING_LIMITS, TUNING)
    after_a_take_over = is_possibly_flying(make_taken_over_flight(0.0), snapshot, READING_LIMITS, TUNING)

    assert after_a_take_off is not is_over
    assert not after_a_take_over


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        (start_flight, FlightState(flight_started_at=NOW, battery_low_since=7.0)),
        (end_flight_with_motor_stop, FlightState(motor_stop_sent_at=NOW, battery_low_since=7.0)),
    ],
    ids=["a take-off", "a motor stop"],
)
def test_a_take_off_and_a_motor_stop_keep_the_batterys_part(
    change: Callable[[FlightState, float], FlightState], expected: FlightState
) -> None:
    """And nothing else: a drone carried to its take-off point has read heights it never flew at."""
    previous = FlightState(
        flight_started_at=1.0,
        was_taken_over=True,
        motor_stop_sent_at=2.0,
        phase=Cruise(),
        latest_movement=SentMovement(LEVEL_DESCENT, LEVEL, 3.0, 3.0, highest_down_distance=1.5),
        down_range_low_since=4.0,
        down_window_started_at=5.0,
        current_highest_down_distance=1.5,
        previous_highest_down_distance=1.4,
        last_down_distance_at=6.0,
        battery_low_since=7.0,
    )

    assert change(previous, NOW) == expected


@pytest.mark.parametrize("command_type", one_case_per_class_in(StartTakeOff | MovementCommand))
def test_a_take_off_and_a_movement_count_before_the_send_and_the_phase_after_it(command_type: type) -> None:
    """A send that raises may have gone out or not, so the flight state always takes the side that still lands."""
    command = COMMAND_EXAMPLES[command_type]
    new_phase = LandingApproach(ends_at=NOW + 1.0, brakes_until=NOW)
    assert isinstance(
        command,
        StartTakeOff | LevelSetpoint | VelocitySetpoint | HighLevelMove | RelativeHighLevelMove | HighLevelDescent,
    )

    before = add_movement(FLYING, command, new_phase, NOW, TUNING)
    after = start_phase(before, new_phase)

    if isinstance(command, StartTakeOff):
        climb = SentMovement(LevelSetpoint(command.vertical_speed), new_phase, NOW, NOW, None)
        assert before == replace(start_flight(FLYING, NOW), latest_movement=climb)
    else:
        assert before == replace(FLYING, latest_movement=SentMovement(command, new_phase, NOW, NOW, None))
    assert after == replace(before, phase=new_phase)


# --- The flight phase -------------------------------------------------------------------

PHASES: dict[type, tuple[FlightPhase, tuple[bool, bool, bool]]] = {
    InitialClimb: (InitialClimb(), (True, True, False)),
    SteadyClimb: (SteadyClimb(height=0.5, ends_at=NOW), (False, True, False)),
    Cruise: (Cruise(), (False, False, False)),
    LandingApproach: (LandingApproach(ends_at=NOW, brakes_until=NOW), (False, False, True)),
    FinalDescent: (FinalDescent(is_level=True), (False, False, True)),
    type(None): (None, (False, False, False)),
}
"""Each phase, and whether it's the initial climb, part of a take-off and part of a landing."""


@pytest.mark.parametrize("phase_type", one_case_per_class_in(FlightPhase))
def test_each_phase_is_part_of_a_take_off_a_landing_or_neither(phase_type: type) -> None:
    phase, answers = PHASES[phase_type]
    in_the_phase = replace(FLYING, phase=phase)

    assert (is_in_initial_climb(in_the_phase), is_taking_off(in_the_phase), is_landing(in_the_phase)) == answers


def test_a_take_over_starts_in_the_cruise() -> None:
    assert make_taken_over_flight(NOW).phase == Cruise()


def flying_at(
    height: float, velocity_uncertainty: float | None, time: float = 1.0, *, height_arrived: float | None = None
) -> Snapshot:
    """A snapshot taken at `time`, at `height` by the down range and the position estimate. `height_arrived`: when both
    did, if not at `time`."""
    arrived = time if height_arrived is None else height_arrived
    return snapshot_with(
        down=RangeReading.at_distance(height),
        down_arrived=arrived,
        height=height,
        height_arrived=arrived,
        velocity_uncertainty=velocity_uncertainty,
        velocity_uncertainty_arrived=time,
        time=time,
    )


def test_a_phase_whose_end_time_is_nan_is_over() -> None:
    """No time is ever at or past NaN, so the climb, the landing or its braking would go on for ever."""
    climbing = replace(FLYING, phase=SteadyClimb(height=1.0, ends_at=math.nan))
    approaching = replace(FLYING, phase=LandingApproach(ends_at=math.nan, brakes_until=0.0))
    braking = replace(FLYING, phase=LandingApproach(ends_at=2.0, brakes_until=math.nan))
    with_flow = flying_at(0.5, WITH_FLOW)
    without_flow = flying_at(0.5, None)

    climb_end = get_phase_end_reason(climbing, with_flow, READING_LIMITS, TUNING)
    approach_end = get_phase_end_reason(approaching, with_flow, READING_LIMITS, TUNING)
    braking_end = get_phase_end_reason(braking, without_flow, READING_LIMITS, TUNING)

    assert climb_end is PhaseEndReason.STEADY_CLIMB_BACKUP_TIME_UP
    assert approach_end is PhaseEndReason.APPROACH_BACKUP_TIME_UP
    assert braking_end is PhaseEndReason.APPROACH_WITHOUT_FLOW


# Timed from 0.0, so each limit comes out exact.
CLIMBING = FlightState(flight_started_at=0.0, phase=InitialClimb())
HEIGHT = TUNING.final_descent_height


def climb_snapshot(height: float, velocity_uncertainty: float | None, uncertainty_arrived: float = 1.0) -> Snapshot:
    """A snapshot 1 s into a climb, at `height` by the down range."""
    return snapshot_with(
        down=RangeReading.at_distance(height),
        down_arrived=1.0,
        velocity_uncertainty=velocity_uncertainty,
        velocity_uncertainty_arrived=uncertainty_arrived,
        time=1.0,
    )


def with_a_stale_distance(distance: float, time: float) -> Snapshot:
    """A snapshot whose down range would end the phase if it weren't too old."""
    return snapshot_with(
        down=RangeReading.at_distance(distance), down_arrived=time - READING_LIMITS.stale_after - 0.1, time=time
    )


def make_phase_ends(reason: PhaseEndReason, past_the_end: float) -> list[tuple[FlightState, Snapshot]]:
    """For each way a phase ends for `reason`: a flight state, and a snapshot just before, at or just after that end.
    `past_the_end`: seconds past a time limit, or meters or meters per second past any other. An approach without a
    down range distance has no limit to be past: below 0 there's a distance, from 0 on there's none."""
    climbing = replace(FLYING, phase=SteadyClimb(height=0.5, ends_at=2.0))
    approaching = replace(FLYING, phase=LandingApproach(ends_at=2.0, brakes_until=0.0))
    braking = replace(FLYING, phase=LandingApproach(ends_at=2.0, brakes_until=1.0))
    match reason:
        case PhaseEndReason.CLIMB_DONE:
            return [(CLIMBING, climb_snapshot(HEIGHT + past_the_end, WITH_FLOW))]
        case PhaseEndReason.CLIMB_WITHOUT_FLOW:
            return [(CLIMBING, climb_snapshot(HEIGHT + past_the_end, None))]
        case PhaseEndReason.CLIMB_STALE_VELOCITY_UNCERTAINTY:
            too_old = 1.0 - READING_LIMITS.stale_after - 0.1
            return [(CLIMBING, climb_snapshot(HEIGHT + past_the_end, WITH_FLOW, too_old))]
        case PhaseEndReason.CLIMB_TIME_LIMIT_UP:
            return [(CLIMBING, with_a_stale_distance(HEIGHT + 0.1, TUNING.initial_climb_time_limit + past_the_end))]
        case PhaseEndReason.STEADY_CLIMB_DONE:
            return [(climbing, flying_at(0.5 - TUNING.climb_braking_distance + past_the_end, WITH_FLOW))]
        case PhaseEndReason.STEADY_CLIMB_BACKUP_TIME_UP:
            # By a height that would end it if it weren't too old.
            return [(climbing, flying_at(0.5, WITH_FLOW, 2.0 + past_the_end, height_arrived=1.0))]
        case PhaseEndReason.APPROACH_DONE:
            return [(approaching, flying_at(HEIGHT - past_the_end, WITH_FLOW))]
        case PhaseEndReason.APPROACH_WITHOUT_DOWN_RANGE_DISTANCE:
            down = RangeReading.at_distance(0.5) if past_the_end < 0.0 else RangeReading.invalid()
            return [(braking, snapshot_with(down=down, down_arrived=0.5, time=0.5))]
        case PhaseEndReason.APPROACH_BACKUP_TIME_UP:
            return [(approaching, flying_at(0.5, WITH_FLOW, 2.0 + past_the_end))]
        case PhaseEndReason.APPROACH_WITHOUT_FLOW:
            limit = compute_in_flight_velocity_uncertainty_limit(0.5, READING_LIMITS)
            return [
                (approaching, flying_at(0.5, limit + past_the_end)),
                (braking, flying_at(0.5, None, 1.0 + past_the_end)),
            ]
        case PhaseEndReason.TOUCHDOWN_CONFIRMED:
            low = low_reading_at(TUNING.touchdown_hold + past_the_end)
            return [(after(descending_from(-1.0), low_reading_at(0.0), low), low)]
        case PhaseEndReason.DESCENT_TIME_LIMIT_UP:
            ends_at = compute_final_descent_time_limit(None, TUNING)
            return [(descending_from(0.0), snapshot_at(ends_at + past_the_end))]


@pytest.mark.parametrize("reason", PhaseEndReason, ids=lambda reason: reason.value)
@pytest.mark.parametrize(("past_the_end", "is_over"), limit_cases_in_seconds(0.0, crossed_at_the_limit=True))
def test_each_phase_ends_for_its_reason(reason: PhaseEndReason, past_the_end: float, is_over: bool) -> None:
    for flight_state, snapshot in make_phase_ends(reason, past_the_end):
        assert get_phase_end_reason(flight_state, snapshot, READING_LIMITS, TUNING) is (reason if is_over else None)


@pytest.mark.parametrize(
    ("flight_state", "snapshot", "first_reason"),
    [
        (
            replace(CLIMBING, flight_started_at=-50.0),
            climb_snapshot(HEIGHT, WITH_FLOW),
            PhaseEndReason.CLIMB_TIME_LIMIT_UP,
        ),
        (
            replace(FLYING, phase=SteadyClimb(height=0.5, ends_at=0.0)),
            flying_at(0.5, WITH_FLOW),
            PhaseEndReason.STEADY_CLIMB_DONE,
        ),
        (
            replace(FLYING, phase=LandingApproach(ends_at=0.0, brakes_until=0.0)),
            flying_at(HEIGHT, None),
            PhaseEndReason.APPROACH_DONE,
        ),
        (
            after(descending_from(-50.0), low_reading_at(0.0), low_reading_at(1.0)),
            low_reading_at(1.0),
            PhaseEndReason.TOUCHDOWN_CONFIRMED,
        ),
    ],
    ids=["an initial climb", "a steady climb", "a landing approach", "a final descent"],
)
def test_when_two_reasons_hold_on_one_tick_the_first_one_wins(
    flight_state: FlightState, snapshot: Snapshot, first_reason: PhaseEndReason
) -> None:
    """Every phase here is also long out of time. An initial climb then lands, even once it's high enough. A steady
    climb that got near its height goes on. A landing that did get down says so."""
    assert get_phase_end_reason(flight_state, snapshot, READING_LIMITS, TUNING) is first_reason


def test_a_steady_climb_and_a_landing_approach_plan_their_times_from_their_own_tuning_values() -> None:
    tuning = ALL_DIFFERENT_TAKE_OFF_AND_LANDING_TUNING
    at_half_a_meter = snapshot_with(height=0.5)
    flew_to_one_meter = add_down_range(FLYING, down_reading_at(1.0, NOW), READING_LIMITS, tuning)

    climb = get_or_make_steady_climb(FLYING, at_half_a_meter, 1.625, READING_LIMITS, tuning)
    approach = get_or_make_landing_approach(flew_to_one_meter, snapshot_at(NOW), tuning)

    # 1 m at 2 m/s takes 0.5 s, then the backup time of 2.5 s.
    assert climb == SteadyClimb(height=1.625, ends_at=NOW + 3.0)
    # 0.75 m at 0.0625 m/s takes 12 s, then the backup time of 3 s.
    assert approach == LandingApproach(ends_at=NOW + 15.0, brakes_until=NOW + 0.75)


# --- Flow -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("velocity_uncertainty", "arrived", "is_flow"),
    [
        (WITH_FLOW, NOW, True),
        (0.0, NOW, True),
        # The largest float below the threshold, so any lower threshold fails this.
        (math.nextafter(READING_LIMITS.flow_velocity_uncertainty, 0.0), NOW, True),
        (READING_LIMITS.flow_velocity_uncertainty, NOW, False),
        (WITH_FLOW, NOW - READING_LIMITS.stale_after, True),
        (WITH_FLOW, NOW - READING_LIMITS.stale_after - 0.01, False),
        (None, NOW, False),
        (math.nan, NOW, False),
        (math.inf, NOW, False),
        (-math.inf, NOW, False),
        (-WITH_FLOW, NOW, False),
    ],
    ids=[
        "low",
        "zero",
        "just under the threshold",
        "at the threshold",
        "at its age limit",
        "stale",
        "missing",
        "NaN",
        "infinite",
        "minus infinity",
        "negative",
    ],
)
def test_flow_is_a_fresh_velocity_uncertainty_from_zero_to_under_the_threshold(
    velocity_uncertainty: float | None, arrived: float, is_flow: bool
) -> None:
    snapshot = snapshot_with(velocity_uncertainty=velocity_uncertainty, velocity_uncertainty_arrived=arrived)

    assert has_fresh_flow(snapshot, READING_LIMITS) is is_flow


# --- The down range ---------------------------------------------------------------------


def test_a_fresh_distance_is_read() -> None:
    reading = get_fresh_down_distance(snapshot_with(down=RangeReading.at_distance(0.6)), READING_LIMITS)

    assert reading is not None
    assert reading.value == 0.6


def test_a_distance_at_its_age_limit_is_still_fresh() -> None:
    # Touchdown's age limit is READING_LIMITS.stale_after, like every other reading's (ADR-0081).
    snapshot = snapshot_with(down=RangeReading.at_distance(0.6), down_arrived=NOW - READING_LIMITS.stale_after)

    assert get_fresh_down_distance(snapshot, READING_LIMITS) is not None


@pytest.mark.parametrize(
    "snapshot",
    [
        snapshot_with(),
        snapshot_with(down=RangeReading.invalid()),
        snapshot_with(down=RangeReading.out_of_range()),
        snapshot_with(down=RangeReading.at_distance(0.02), down_arrived=STALE),
        snapshot_with(down=RangeReading.at_distance(math.nan)),
        snapshot_with(down=RangeReading.at_distance(math.inf)),
    ],
    ids=["missing", "invalid", "out of range", "stale", "NaN", "infinite"],
)
def test_anything_but_a_fresh_distance_is_no_reading(snapshot: Snapshot) -> None:
    assert get_fresh_down_distance(snapshot, READING_LIMITS) is None


# --- Touchdown --------------------------------------------------------------------------
# Timed from 0.0, so each subtraction comes out exact.


def test_one_low_reading_does_not_confirm_touchdown() -> None:
    low = low_reading_at(0.0)

    assert not has_touched_down(after(descending_from(-1.0), low), low, TUNING)


@pytest.mark.parametrize(
    ("time", "has_landed"), limit_cases_in_seconds(TUNING.touchdown_hold, crossed_at_the_limit=True)
)
def test_a_down_range_that_stays_low_for_the_hold_confirms_touchdown(time: float, has_landed: bool) -> None:
    low = low_reading_at(time)

    assert has_touched_down(after(descending_from(-1.0), low_reading_at(0.0), low), low, TUNING) == has_landed


@pytest.mark.parametrize(
    ("above_the_threshold", "is_low"), [(0.0, True), (0.001, False)], ids=["at the threshold", "1 mm over it"]
)
def test_a_down_range_up_to_the_touchdown_down_range_is_low(above_the_threshold: float, is_low: bool) -> None:
    distance = READING_LIMITS.touchdown_down_range + above_the_threshold
    later = down_reading_at(distance, TUNING.touchdown_hold)

    descending = after(descending_from(-1.0), down_reading_at(distance, 0.0), later)

    assert has_touched_down(descending, later, TUNING) == is_low


@pytest.mark.parametrize(
    "interruption",
    [RangeReading.at_distance(0.6), RangeReading.invalid(), RangeReading.out_of_range()],
    ids=["high", "invalid", "out of range"],
)
def test_any_other_reading_restarts_the_hold(interruption: RangeReading) -> None:
    middle = TUNING.touchdown_hold / 2
    later = low_reading_at(TUNING.touchdown_hold + 0.01)

    descending = after(
        descending_from(-1.0),
        low_reading_at(0.0),
        snapshot_with(down=interruption, down_arrived=middle, time=middle),
        later,
    )

    assert not has_touched_down(descending, later, TUNING)


@pytest.mark.parametrize(
    ("time_since", "has_landed"), limit_cases_in_seconds(TUNING.touchdown_hold, crossed_at_the_limit=True)
)
def test_a_final_descent_starts_the_hold_over_from_the_reading_it_was_decided_on(
    time_since: float, has_landed: bool
) -> None:
    # A landing right after a take-off has floor readings from before it: they can't show that it came down.
    on_the_floor = after(FLYING, *[low_reading_at(time) for time in (-3.0, -2.0, -1.0, 0.0)])
    descending = add_movement(on_the_floor, LEVEL_DESCENT, LEVEL, 0.0, TUNING)
    low = low_reading_at(time_since)

    assert has_touched_down(after(descending, low), low, TUNING) == has_landed


def test_only_a_movement_sent_for_the_final_descent_counts_as_one() -> None:
    """The landing approach could stream the same setpoint down. Touchdown and the time limit stop the motors, so both
    count from the final descent, not from there."""
    low = low_reading_at(TUNING.touchdown_hold)
    approaching = add_movement(FLYING, LEVEL_DESCENT, LandingApproach(NOW, brakes_until=NOW), 0.0, TUNING)
    descending = add_movement(approaching, LEVEL_DESCENT, LEVEL, 5.0, TUNING)

    assert not has_touched_down(after(approaching, low_reading_at(0.0), low), low, TUNING)
    ends_at = 5.0 + compute_final_descent_time_limit(None, TUNING)
    assert not is_final_descent_time_limit_up(descending, snapshot_at(ends_at - 0.01), TUNING)
    assert is_final_descent_time_limit_up(descending, snapshot_at(ends_at + 0.01), TUNING)


def test_a_height_estimate_alone_never_confirms() -> None:
    # ADR-0019: the height estimate comes mostly from the down sensor, so it
    # can't stand in when the sensor fails.
    times = [step * 0.05 for step in range(20)]
    snapshots = [
        snapshot_with(down=RangeReading.invalid(), height=0.0, height_arrived=time, time=time) for time in times
    ]

    assert not has_touched_down(after(descending_from(-1.0), *snapshots), snapshots[-1], TUNING)


# --- The final descent's time limit -----------------------------------------------------


def test_the_highest_distance_ignores_short_outliers() -> None:
    flying = after(FLYING, down_reading_at(0.9, 0.0), down_reading_at(0.1, 0.05), down_reading_at(0.85, 0.1))

    assert get_highest_down_distance(flying, 0.1, TUNING) == 0.9


def test_a_low_outlier_that_starts_a_new_down_window_doesnt_hide_the_height() -> None:
    # The unsafe case: it can also start the final descent, and a short time limit stops the motors in the air.
    window = TUNING.recent_down_range_window
    flying = after(FLYING, down_reading_at(0.9, 0.0), down_reading_at(0.1, window))

    assert get_highest_down_distance(flying, window, TUNING) == 0.9


def test_the_highest_distance_always_covers_the_window_and_never_much_over_twice_it() -> None:
    window = TUNING.recent_down_range_window
    tick = 0.05
    # The high reading at every place in a down window, looked back on after each later tick.
    for high_tick in range(45):
        flying = FLYING
        for tick_number in range(high_tick + 60):
            time = tick_number * tick
            flying = after(flying, down_reading_at(3.0 if tick_number == high_tick else 0.5, time))
            age = (tick_number - high_tick) * tick
            highest = get_highest_down_distance(flying, time, TUNING)
            if 0.0 <= age <= window:
                assert highest == 3.0
            elif age < 0.0 or age > 2 * window + 2 * tick:
                assert highest == 0.5


@pytest.mark.parametrize(
    ("time", "is_window_over"), limit_cases_in_seconds(TUNING.recent_down_range_window, crossed_at_the_limit=True)
)
def test_after_a_take_over_a_low_height_isnt_trusted_until_the_first_down_window_is_over(
    time: float, is_window_over: bool
) -> None:
    taken_over = after(make_taken_over_flight(0.0), down_reading_at(0.9, 0.0), down_reading_at(0.8, time))

    expected = 0.9 if is_window_over else TUNING.height_if_unknown
    assert get_highest_down_distance(taken_over, time, TUNING) == expected


def test_after_a_take_over_a_reading_above_the_unknown_height_counts_at_once() -> None:
    # The unsafe case: the low outlier can start the final descent, and the time limit has to cover the real height.
    height = TUNING.height_if_unknown + 0.7
    taken_over = after(make_taken_over_flight(0.0), down_reading_at(height, 0.0), down_reading_at(0.1, 0.05))

    assert get_highest_down_distance(taken_over, 0.05, TUNING) == height


@pytest.mark.parametrize(("time", "is_unknown"), limit_cases_in_seconds(TUNING.recent_down_range_window))
def test_with_no_usable_down_range_for_the_window_the_time_limit_assumes_the_unknown_height(
    time: float, is_unknown: bool
) -> None:
    height = 0.9
    descending = add_movement(after(FLYING, down_reading_at(height, 0.0)), HIGH_LEVEL_DESCENT, BLIND, time, TUNING)

    ends_at = time + compute_final_descent_time_limit(None if is_unknown else height, TUNING)
    assert not is_final_descent_time_limit_up(descending, snapshot_at(ends_at - 0.01), TUNING)
    assert is_final_descent_time_limit_up(descending, snapshot_at(ends_at + 0.01), TUNING)


def test_a_high_level_move_sent_again_starts_its_time_limit_again() -> None:
    # The drone starts the move over, so the first send's time limit would stop the motors in the air.
    first = add_movement(FLYING, HIGH_LEVEL_DESCENT, BLIND, 0.0, TUNING)
    again = add_movement(first, HIGH_LEVEL_DESCENT, BLIND, 5.0, TUNING)

    first_ends_at = compute_final_descent_time_limit(None, TUNING)
    assert not is_final_descent_time_limit_up(again, snapshot_at(first_ends_at + 0.01), TUNING)


def test_a_repeated_level_setpoint_keeps_the_time_limit_of_its_first_send() -> None:
    descending = descending_from(0.0)
    ends_at = compute_final_descent_time_limit(None, TUNING)

    for time in (ends_at / 3, ends_at * 2 / 3, ends_at):
        descending = add_movement(descending, LEVEL_DESCENT, LEVEL, time, TUNING)

    assert is_final_descent_time_limit_up(descending, snapshot_at(ends_at + 0.01), TUNING)
    assert descending.latest_movement is not None
    assert descending.latest_movement.last_sent_at == ends_at  # so a recording shows how long the stream went on


def test_the_final_descent_time_limit_comes_from_the_highest_distance_at_the_descent_speed() -> None:
    expected = 0.6 / 0.25 + TUNING.final_descent_time_margin

    assert compute_final_descent_time_limit(0.6, replace(TUNING, final_descent_speed=0.25)) == pytest.approx(expected)


def test_without_a_known_height_the_time_limit_assumes_the_unknown_height() -> None:
    expected = TUNING.height_if_unknown / TUNING.final_descent_speed + TUNING.final_descent_time_margin

    assert compute_final_descent_time_limit(None, TUNING) == pytest.approx(expected)
