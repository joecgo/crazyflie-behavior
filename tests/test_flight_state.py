"""The flight state: what each send and each down range adds to it, and what it says about touchdown and the final
descent's time limit."""

import math
from dataclasses import replace

import pytest
from tests.default_tuning import READING_LIMITS, TAKE_OFF_AND_LANDING_TUNING
from tests.limit_test_helpers import limit_cases_in_seconds

from crazyflie_behavior.flight_state import (
    FinalDescent,
    FlightState,
    HighLevelClimb,
    HighLevelDescent,
    InitialClimb,
    LandingApproach,
    LevelSetpoint,
    TakeOffAndLandingPhase,
    add_down_range,
    add_movement,
    compute_final_descent_time_limit,
    get_fresh_down_distance,
    get_highest_down_distance,
    has_touched_down,
    is_final_descent_time_limit_up,
    is_in_initial_climb,
    is_landing,
    is_possibly_flying,
    is_taking_off,
    start_flight,
    take_over_flight,
)
from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.snapshot import DroneStatus, RangeReading, RangeReadings, Snapshot, Stamped

TUNING = TAKE_OFF_AND_LANDING_TUNING
NOW = 100.0
FRESH = NOW - 0.05
STALE = NOW - READING_LIMITS.stale_after - 0.01
FLYING = FlightState(flight_started_at=-10.0)
"""In a flight that started long before any time here, with no down range yet."""
STATUS_FLYING = DroneStatus(
    is_armed=True, is_flying=True, is_crashed=False, is_tumbled=False, can_arm=False, is_locked=False
)
LEVEL_DESCENT = LevelSetpoint(-TUNING.final_descent_speed)
HIGH_LEVEL_DESCENT = HighLevelDescent(distance=1.0, duration=1.0 / TUNING.final_descent_speed)


def snapshot_with(
    down: RangeReading | None = None,
    down_arrived: float = FRESH,
    height: float | None = None,
    height_arrived: float = FRESH,
    time: float = NOW,
) -> Snapshot:
    return Snapshot(
        time=time,
        dt=0.05,
        position_estimate=(None if height is None else Stamped(Vector3(0.0, 0.0, height), height_arrived, None)),
        velocity_estimate=None,
        velocity_uncertainty=None,
        range_readings=RangeReadings(
            front=None,
            back=None,
            left=None,
            right=None,
            up=None,
            down=None if down is None else Stamped(down, down_arrived, None),
        ),
        battery_voltage=None,
        previous_battery_voltage=None,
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
    return add_movement(FLYING, LEVEL_DESCENT, time, TUNING)


# --- The flight -------------------------------------------------------------------------


def test_in_a_flight_a_missing_drone_status_counts_as_flying() -> None:
    assert is_possibly_flying(FLYING, snapshot_at(0.0), READING_LIMITS, TUNING)


@pytest.mark.parametrize(
    ("previous", "highest"), [(FlightState(), None), (FLYING, 1.5)], ids=["on the floor", "in flight"]
)
def test_a_take_off_from_the_floor_forgets_the_highest_down_range_and_one_in_flight_keeps_it(
    previous: FlightState, highest: float | None
) -> None:
    # A drone carried to its take-off point has read heights it never flew at.
    snapshot = replace(down_reading_at(1.5, 0.0), drone_status=Stamped(STATUS_FLYING, 0.0, None))

    started = start_flight(after(previous, snapshot), snapshot, READING_LIMITS, TUNING)

    assert started.current_highest_down_distance == highest


@pytest.mark.parametrize(
    ("phase", "answers"),
    [
        (InitialClimb(take_off_height=0.5), (True, True, False)),
        (HighLevelClimb(ends_at=NOW), (False, True, False)),
        (LandingApproach(ends_at=NOW), (False, False, True)),
        (FinalDescent(is_level=True), (False, False, True)),
        (None, (False, False, False)),
    ],
    ids=["initial climb", "high-level climb", "landing approach", "final descent", "none"],
)
def test_each_phase_is_part_of_a_take_off_a_landing_or_neither(
    phase: TakeOffAndLandingPhase, answers: tuple[bool, bool, bool]
) -> None:
    in_the_phase = replace(FLYING, phase=phase)

    assert (is_in_initial_climb(in_the_phase), is_taking_off(in_the_phase), is_landing(in_the_phase)) == answers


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
    descending = add_movement(on_the_floor, LEVEL_DESCENT, 0.0, TUNING)
    low = low_reading_at(time_since)

    assert has_touched_down(after(descending, low), low, TUNING) == has_landed


def test_only_a_final_descent_can_touch_down() -> None:
    low = low_reading_at(TUNING.touchdown_hold)
    climbing = add_movement(FLYING, LevelSetpoint(TUNING.initial_climb_speed), 0.0, TUNING)

    assert not has_touched_down(after(climbing, low_reading_at(0.0), low), low, TUNING)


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
    taken_over = after(take_over_flight(0.0), down_reading_at(0.9, 0.0), down_reading_at(0.8, time))

    expected = 0.9 if is_window_over else TUNING.height_if_unknown
    assert get_highest_down_distance(taken_over, time, TUNING) == expected


def test_after_a_take_over_a_reading_above_the_unknown_height_counts_at_once() -> None:
    # The unsafe case: the low outlier can start the final descent, and the time limit has to cover the real height.
    height = TUNING.height_if_unknown + 0.7
    taken_over = after(take_over_flight(0.0), down_reading_at(height, 0.0), down_reading_at(0.1, 0.05))

    assert get_highest_down_distance(taken_over, 0.05, TUNING) == height


@pytest.mark.parametrize(("time", "is_unknown"), limit_cases_in_seconds(TUNING.recent_down_range_window))
def test_with_no_usable_down_range_for_the_window_the_time_limit_assumes_the_unknown_height(
    time: float, is_unknown: bool
) -> None:
    height = 0.9
    descending = add_movement(after(FLYING, down_reading_at(height, 0.0)), HIGH_LEVEL_DESCENT, time, TUNING)

    ends_at = time + compute_final_descent_time_limit(None if is_unknown else height, TUNING)
    assert not is_final_descent_time_limit_up(descending, snapshot_at(ends_at - 0.01), TUNING)
    assert is_final_descent_time_limit_up(descending, snapshot_at(ends_at + 0.01), TUNING)


def test_a_high_level_move_sent_again_starts_its_time_limit_again() -> None:
    # The drone starts the move over, so the first send's time limit would stop the motors in the air.
    first = add_movement(FLYING, HIGH_LEVEL_DESCENT, 0.0, TUNING)
    again = add_movement(first, HIGH_LEVEL_DESCENT, 5.0, TUNING)

    first_ends_at = compute_final_descent_time_limit(None, TUNING)
    assert not is_final_descent_time_limit_up(again, snapshot_at(first_ends_at + 0.01), TUNING)


def test_a_repeated_level_setpoint_keeps_the_time_limit_of_its_first_send() -> None:
    descending = descending_from(0.0)
    ends_at = compute_final_descent_time_limit(None, TUNING)

    for time in (ends_at / 3, ends_at * 2 / 3, ends_at):
        descending = add_movement(descending, LEVEL_DESCENT, time, TUNING)

    assert is_final_descent_time_limit_up(descending, snapshot_at(ends_at + 0.01), TUNING)


def test_the_final_descent_time_limit_comes_from_the_highest_distance_at_the_descent_speed() -> None:
    expected = 0.6 / 0.25 + TUNING.final_descent_time_margin

    assert compute_final_descent_time_limit(0.6, replace(TUNING, final_descent_speed=0.25)) == pytest.approx(expected)


def test_without_a_known_height_the_time_limit_assumes_the_unknown_height() -> None:
    expected = TUNING.height_if_unknown / TUNING.final_descent_speed + TUNING.final_descent_time_margin

    assert compute_final_descent_time_limit(None, TUNING) == pytest.approx(expected)
