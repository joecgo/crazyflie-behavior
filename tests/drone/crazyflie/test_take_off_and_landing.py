"""Take-off and landing on its own, fed built snapshots: for states no packet from the drone can produce, so the
adapter tests can't reach them through the fake cflib (ADR-0107).
"""

import logging
import math
from dataclasses import replace
from unittest.mock import Mock

import pytest
from tests.default_tuning import READING_LIMITS, TAKE_OFF_AND_LANDING_TUNING
from tests.drone.crazyflie.adapter_test_helpers import get_landing_approach_end
from tests.limit_test_helpers import limit_cases_in_seconds

from crazyflie_behavior.drone.crazyflie import take_off_and_landing as take_off_and_landing_module
from crazyflie_behavior.drone.crazyflie.take_off_and_landing import FlightCommands, TakeOffAndLanding
from crazyflie_behavior.flight_state import is_taking_off
from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.snapshot import DroneStatus, RangeReading, RangeReadings, Snapshot, Stamped
from crazyflie_behavior.take_off_and_landing_tuning import TakeOffAndLandingTuning

START = 100.0
TICK = 0.05
FLOW = 0.01
"""Meters per second: a velocity uncertainty with flow."""
FLYING = DroneStatus(is_armed=True, is_flying=True, is_crashed=False, is_tumbled=False, can_arm=False, is_locked=False)
ON_THE_FLOOR = DroneStatus(
    is_armed=True, is_flying=False, is_crashed=False, is_tumbled=False, can_arm=False, is_locked=False
)


def snapshot_at(
    time: float,
    *,
    down: float,
    velocity_uncertainty: Stamped[float] | None,
    status: DroneStatus = FLYING,
    has_position: bool = True,
) -> Snapshot:
    """A snapshot at `time` whose down range (`down`, meters), position and status arrived then. `has_position`:
    whether there's a position estimate at all."""
    return Snapshot(
        time=time,
        dt=TICK,
        position_estimate=Stamped(Vector3(0.5, -0.25, down), time, None) if has_position else None,
        velocity_estimate=Stamped(Vector3(0.0, 0.0, TAKE_OFF_AND_LANDING_TUNING.initial_climb_speed), time, None),
        velocity_uncertainty=velocity_uncertainty,
        range_readings=RangeReadings(
            front=None,
            back=None,
            left=None,
            right=None,
            up=None,
            down=Stamped(RangeReading.at_distance(down), time, None),
        ),
        battery_voltage=None,
        previous_battery_voltage=None,
        drone_status=Stamped(status, time, None),
    )


@pytest.fixture
def commands() -> Mock:
    return Mock(spec=FlightCommands)


def on_the_floor(commands: Mock) -> TakeOffAndLanding:
    """Armed, on the floor, after an update at START."""
    take_off_and_landing = TakeOffAndLanding(
        commands, reading_limits=READING_LIMITS, tuning=TAKE_OFF_AND_LANDING_TUNING
    )
    take_off_and_landing.update(
        snapshot_at(START, down=0.02, velocity_uncertainty=Stamped(FLOW, START, None), status=ON_THE_FLOOR)
    )
    return take_off_and_landing


@pytest.fixture
def take_off_and_landing(commands: Mock) -> TakeOffAndLanding:
    """In the initial climb: a take-off from the floor, decided at START."""
    take_off_and_landing = on_the_floor(commands)
    take_off_and_landing.take_off(1.0)
    return take_off_and_landing


def last_level_setpoint(commands: Mock) -> float:
    return commands.send_level_setpoint.call_args.args[0]


@pytest.mark.parametrize("down", [math.nan, math.inf], ids=["NaN", "infinite"])
def test_a_non_finite_down_range_doesnt_end_the_climb(
    take_off_and_landing: TakeOffAndLanding, commands: Mock, down: float
) -> None:
    # The deck sends whole millimeters, so this comes from no packet.
    take_off_and_landing.update(
        snapshot_at(START + TICK, down=down, velocity_uncertainty=Stamped(FLOW, START + TICK, None))
    )

    assert take_off_and_landing.is_in_initial_climb
    assert last_level_setpoint(commands) == pytest.approx(TAKE_OFF_AND_LANDING_TUNING.initial_climb_speed)
    commands.go_to.assert_not_called()


def test_a_stale_velocity_uncertainty_at_the_final_descent_height_lands_there_and_logs_its_age(
    take_off_and_landing: TakeOffAndLanding, commands: Mock, caplog: pytest.LogCaptureFixture
) -> None:
    # One down-range packet carries both, so no packet makes the distance fresh and the uncertainty stale.
    now = START + 2 * READING_LIMITS.stale_after
    stale = Stamped(FLOW, now - READING_LIMITS.stale_after - TICK, None)  # one tick past its age limit (ADR-0081)

    with caplog.at_level(logging.WARNING, logger=take_off_and_landing_module.__name__):
        take_off_and_landing.update(
            snapshot_at(now, down=TAKE_OFF_AND_LANDING_TUNING.final_descent_height, velocity_uncertainty=stale)
        )

    assert last_level_setpoint(commands) == pytest.approx(-TAKE_OFF_AND_LANDING_TUNING.final_descent_speed)
    commands.go_to.assert_not_called()
    assert "s old at the end of the initial climb" in caplog.text
    assert "No flow" not in caplog.text


def test_a_climb_with_no_velocity_uncertainty_at_the_final_descent_height_lands_there_and_says_it_is_missing(
    take_off_and_landing: TakeOffAndLanding, commands: Mock, caplog: pytest.LogCaptureFixture
) -> None:
    # connect() always delivers one, so no adapter after connect() has none.
    with caplog.at_level(logging.WARNING, logger=take_off_and_landing_module.__name__):
        take_off_and_landing.update(
            snapshot_at(START + TICK, down=TAKE_OFF_AND_LANDING_TUNING.final_descent_height, velocity_uncertainty=None)
        )

    assert last_level_setpoint(commands) == pytest.approx(-TAKE_OFF_AND_LANDING_TUNING.final_descent_speed)
    commands.go_to.assert_not_called()
    assert "No flow at the end of the initial climb" in caplog.text
    assert "velocity uncertainty missing" in caplog.text


# --- The end of the take-off ----------------------------------------------------------


@pytest.mark.parametrize("is_in_flight", [False, True], ids=["after the hand-over", "a take-off in flight"])
@pytest.mark.parametrize(
    ("time_past_the_limit", "is_past_the_limit"), limit_cases_in_seconds(0.0, crossed_at_the_limit=True)
)
def test_a_take_off_ends_when_its_high_level_moves_time_is_up(
    commands: Mock, is_in_flight: bool, time_past_the_limit: float, is_past_the_limit: bool
) -> None:
    """The safety layer refuses every move until then, so a take-off that never ended would refuse them all."""
    take_off_and_landing = on_the_floor(commands)
    climb_starts_at = START + TICK
    height = 1.0 if is_in_flight else TAKE_OFF_AND_LANDING_TUNING.final_descent_height
    at_the_start = snapshot_at(climb_starts_at, down=height, velocity_uncertainty=Stamped(FLOW, climb_starts_at, None))
    if is_in_flight:
        take_off_and_landing.take_over_flight(at_the_start)
        take_off_and_landing.update(at_the_start)
        take_off_and_landing.take_off(1.5)
    else:
        take_off_and_landing.take_off(1.5)
        take_off_and_landing.update(at_the_start)
    [_target, duration] = commands.go_to.call_args.args
    time = climb_starts_at + duration + time_past_the_limit

    take_off_and_landing.update(snapshot_at(time, down=1.4, velocity_uncertainty=Stamped(FLOW, time, None)))

    assert is_taking_off(take_off_and_landing.flight_state) == (not is_past_the_limit)
    commands.go_to.assert_called_once()  # the drone holds at the move's end by itself


# --- The landing approach without a position estimate ---------------------------------
# After connect() the adapter always has a position estimate (ADR-0107).


@pytest.fixture
def take_off_and_landing_tuning() -> TakeOffAndLandingTuning:
    """The take-off and landing group. A test that needs another value parametrizes this fixture."""
    return TAKE_OFF_AND_LANDING_TUNING


@pytest.fixture
def flying_without_an_estimate(
    commands: Mock, take_off_and_landing_tuning: TakeOffAndLandingTuning
) -> TakeOffAndLanding:
    """Flying at 1.0 m by the down range, with no position estimate, after an update at START."""
    take_off_and_landing = TakeOffAndLanding(
        commands, reading_limits=READING_LIMITS, tuning=take_off_and_landing_tuning
    )
    at_the_start = snapshot_at(START, down=1.0, velocity_uncertainty=Stamped(FLOW, START, None), has_position=False)
    take_off_and_landing.take_over_flight(at_the_start)  # airborne, past the initial climb
    take_off_and_landing.update(at_the_start)
    return take_off_and_landing


def test_without_a_position_estimate_the_landing_approach_goes_straight_down(
    flying_without_an_estimate: TakeOffAndLanding, commands: Mock
) -> None:
    flying_without_an_estimate.land()

    commands.go_to_relative.assert_called_once_with(
        Vector3(0.0, 0.0, -TAKE_OFF_AND_LANDING_TUNING.height_if_unknown),
        pytest.approx(
            TAKE_OFF_AND_LANDING_TUNING.height_if_unknown / TAKE_OFF_AND_LANDING_TUNING.landing_approach_speed
        ),
    )
    commands.go_to.assert_not_called()


SLOW_LANDING_APPROACH_SPEED = (
    min(TAKE_OFF_AND_LANDING_TUNING.take_off_height_speed, TAKE_OFF_AND_LANDING_TUNING.final_descent_speed) / 2
)
"""Meters per second, unlike every other speed: a move at it reads the landing approach's own value (ADR-0099)."""


@pytest.mark.parametrize(
    "take_off_and_landing_tuning",
    [replace(TAKE_OFF_AND_LANDING_TUNING, landing_approach_speed=SLOW_LANDING_APPROACH_SPEED)],
)
def test_without_a_position_estimate_the_landing_approach_still_goes_at_its_own_speed(
    flying_without_an_estimate: TakeOffAndLanding, commands: Mock
) -> None:
    speed = SLOW_LANDING_APPROACH_SPEED

    flying_without_an_estimate.land()

    commands.go_to_relative.assert_called_once_with(
        Vector3(0.0, 0.0, -TAKE_OFF_AND_LANDING_TUNING.height_if_unknown),
        pytest.approx(TAKE_OFF_AND_LANDING_TUNING.height_if_unknown / speed),
    )


# The backup's end is worked out in the test, so the cases are times past it.
@pytest.mark.parametrize(
    ("time_past_the_limit", "is_past_the_limit"), limit_cases_in_seconds(0.0, crossed_at_the_limit=True)
)
def test_without_a_position_estimate_the_landing_approach_waits_a_backup_past_the_end_of_its_go_to_for_the_down_range(
    flying_without_an_estimate: TakeOffAndLanding,
    commands: Mock,
    caplog: pytest.LogCaptureFixture,
    time_past_the_limit: float,
    is_past_the_limit: bool,
) -> None:
    # The drone trails the move, so it is still above the final descent height when the move ends (ADR-0068).
    flying_without_an_estimate.land()
    duration = commands.go_to_relative.call_args.args[1]
    backup_ends = (
        START + duration + TAKE_OFF_AND_LANDING_TUNING.landing_approach_backup_time
    )  # in the order land() adds them, so it's exact
    time = backup_ends + time_past_the_limit
    still_above = TAKE_OFF_AND_LANDING_TUNING.final_descent_height + 0.05

    flying_without_an_estimate.update(
        snapshot_at(time, down=still_above, velocity_uncertainty=Stamped(FLOW, time, None), has_position=False)
    )

    if is_past_the_limit:
        assert last_level_setpoint(commands) == pytest.approx(-TAKE_OFF_AND_LANDING_TUNING.final_descent_speed)
    else:
        commands.send_level_setpoint.assert_not_called()
    assert ("hasn't reached the final descent height" in caplog.text) == is_past_the_limit


# --- A send that raises -----------------------------------------------------------------
# As when the link breaks: the command may have gone out, or not.

SEND_ERROR = ConnectionError("the send broke")


def test_a_take_off_whose_send_raises_still_counts_as_a_flight(commands: Mock) -> None:
    # It may have gone out, so disconnect() must land the drone, not only stop its motors.
    take_off_and_landing = on_the_floor(commands)
    commands.send_level_setpoint.side_effect = SEND_ERROR

    with pytest.raises(ConnectionError):
        take_off_and_landing.take_off(1.0)

    assert take_off_and_landing.is_possibly_flying(take_off_and_landing.snapshot)


def test_a_motor_stop_whose_send_raises_doesnt_end_the_flight(
    take_off_and_landing: TakeOffAndLanding, commands: Mock
) -> None:
    # It may not have gone out, so the motors may still be holding the drone up.
    commands.stop_motors.side_effect = SEND_ERROR

    with pytest.raises(ConnectionError):
        take_off_and_landing.stop_motors()

    assert take_off_and_landing.is_possibly_flying(take_off_and_landing.snapshot)
    assert not take_off_and_landing.has_stopped_motors


def test_a_high_level_final_descent_whose_send_raises_is_sent_again_with_a_new_time_limit(
    flying_without_an_estimate: TakeOffAndLanding, commands: Mock
) -> None:
    # Only waited for, it would end in a motor stop at its time limit, on a drone that never came down.
    def update_with_no_down_range(time: float) -> None:
        flying_without_an_estimate.update(
            snapshot_at(time, down=math.nan, velocity_uncertainty=Stamped(FLOW, time, None), has_position=False)
        )

    flying_without_an_estimate.land()
    first_try = get_landing_approach_end(flying_without_an_estimate)
    commands.go_to_relative.side_effect = SEND_ERROR
    with pytest.raises(ConnectionError):
        update_with_no_down_range(first_try)
    commands.go_to_relative.side_effect = None
    commands.go_to_relative.reset_mock()

    second_try = first_try + 1.0
    update_with_no_down_range(second_try)

    commands.go_to_relative.assert_called_once()
    time_limit = commands.go_to_relative.call_args.args[1]  # the descent's move lasts until its time limit
    update_with_no_down_range(first_try + time_limit + TICK)
    commands.stop_motors.assert_not_called()
    update_with_no_down_range(second_try + time_limit + TICK)
    commands.stop_motors.assert_called_once()


def test_cancelling_a_phase_keeps_an_initial_climb(take_off_and_landing: TakeOffAndLanding) -> None:
    # The adapter ignores its commands during the initial climb before any cancels a phase, so only this test
    # reaches it (ADR-0117).
    take_off_and_landing.cancel_phase()

    assert take_off_and_landing.is_in_initial_climb


def test_cancelling_a_phase_ends_a_high_level_climb(take_off_and_landing: TakeOffAndLanding) -> None:
    now = START + TICK
    height = TAKE_OFF_AND_LANDING_TUNING.final_descent_height
    take_off_and_landing.update(snapshot_at(now, down=height, velocity_uncertainty=Stamped(FLOW, now, None)))
    is_taking_off_before = is_taking_off(take_off_and_landing.flight_state)

    take_off_and_landing.cancel_phase()

    assert is_taking_off_before
    assert not is_taking_off(take_off_and_landing.flight_state)
