"""Take-off and landing on its own, fed built snapshots: for states no packet from the drone can produce, so the
adapter tests can't reach them through the fake cflib (ADR-0107).
"""

import logging
import math
from unittest.mock import Mock

import pytest
from tests.limit_test_helpers import limit_cases_in_seconds

from crazyflie_behavior.drone.crazyflie import take_off_and_landing as take_off_and_landing_module
from crazyflie_behavior.drone.crazyflie.bad_flow_zone import (
    FINAL_DESCENT_HEIGHT,
    FINAL_DESCENT_SPEED,
    INITIAL_CLIMB_SPEED,
)
from crazyflie_behavior.drone.crazyflie.take_off_and_landing import (
    LANDING_APPROACH_BACKUP_TIME,
    LANDING_APPROACH_SPEED,
    TAKE_OFF_HEIGHT_SPEED,
    FlightCommands,
    TakeOffAndLanding,
)
from crazyflie_behavior.drone.crazyflie.touchdown import HEIGHT_IF_UNKNOWN
from crazyflie_behavior.drone.interface import STALE_AFTER
from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.snapshot import DroneStatus, RangeReading, RangeReadings, Snapshot, Stamped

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
        velocity_estimate=Stamped(Vector3(0.0, 0.0, INITIAL_CLIMB_SPEED), time, None),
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
        is_in_initial_climb=False,
        may_be_flying=False,
    )


@pytest.fixture
def commands() -> Mock:
    return Mock(spec=FlightCommands)


@pytest.fixture
def take_off_and_landing(commands: Mock) -> TakeOffAndLanding:
    """In the initial climb: a take-off from the floor, decided at START."""
    part = TakeOffAndLanding(commands)
    part.update(snapshot_at(START, down=0.02, velocity_uncertainty=Stamped(FLOW, START, None), status=ON_THE_FLOOR))
    part.take_off(1.0, lambda _: None)
    return part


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
    assert last_level_setpoint(commands) == pytest.approx(INITIAL_CLIMB_SPEED)
    commands.go_to.assert_not_called()


def test_a_stale_velocity_uncertainty_at_the_final_descent_height_lands_there_and_logs_its_age(
    take_off_and_landing: TakeOffAndLanding, commands: Mock, caplog: pytest.LogCaptureFixture
) -> None:
    # One down-range packet carries both, so no packet makes the distance fresh and the uncertainty stale.
    now = START + 2 * STALE_AFTER
    stale = Stamped(FLOW, now - STALE_AFTER - TICK, None)  # one tick past its age limit (ADR-0081)

    with caplog.at_level(logging.WARNING, logger=take_off_and_landing_module.__name__):
        take_off_and_landing.update(snapshot_at(now, down=FINAL_DESCENT_HEIGHT, velocity_uncertainty=stale))

    assert last_level_setpoint(commands) == pytest.approx(-FINAL_DESCENT_SPEED)
    commands.go_to.assert_not_called()
    assert "s old at the end of the initial climb" in caplog.text
    assert "No flow" not in caplog.text


def test_a_climb_with_no_velocity_uncertainty_at_the_final_descent_height_lands_there_and_says_it_is_missing(
    take_off_and_landing: TakeOffAndLanding, commands: Mock, caplog: pytest.LogCaptureFixture
) -> None:
    # connect() always delivers one, so no adapter after connect() has none.
    with caplog.at_level(logging.WARNING, logger=take_off_and_landing_module.__name__):
        take_off_and_landing.update(snapshot_at(START + TICK, down=FINAL_DESCENT_HEIGHT, velocity_uncertainty=None))

    assert last_level_setpoint(commands) == pytest.approx(-FINAL_DESCENT_SPEED)
    commands.go_to.assert_not_called()
    assert "No flow at the end of the initial climb" in caplog.text
    assert "velocity uncertainty missing" in caplog.text


# --- The landing approach without a position estimate ---------------------------------
# After connect() the adapter always has a position estimate (ADR-0107).


@pytest.fixture
def flying_without_an_estimate(commands: Mock) -> TakeOffAndLanding:
    """Flying at 1.0 m by the down range, with no position estimate, after an update at START."""
    part = TakeOffAndLanding(commands)
    part.take_over_flight()  # airborne, past the initial climb
    part.update(snapshot_at(START, down=1.0, velocity_uncertainty=Stamped(FLOW, START, None), has_position=False))
    return part


def test_without_a_position_estimate_the_landing_approach_goes_straight_down(
    flying_without_an_estimate: TakeOffAndLanding, commands: Mock
) -> None:
    flying_without_an_estimate.land()

    commands.go_to_relative.assert_called_once_with(
        Vector3(0.0, 0.0, -HEIGHT_IF_UNKNOWN), pytest.approx(HEIGHT_IF_UNKNOWN / LANDING_APPROACH_SPEED)
    )
    commands.go_to.assert_not_called()


def test_without_a_position_estimate_the_landing_approach_still_goes_at_its_own_speed(
    flying_without_an_estimate: TakeOffAndLanding, commands: Mock, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A speed unlike every other shows this move reads the landing approach's constant too (ADR-0099).
    speed = min(TAKE_OFF_HEIGHT_SPEED, FINAL_DESCENT_SPEED) / 2
    monkeypatch.setattr(take_off_and_landing_module, "LANDING_APPROACH_SPEED", speed)

    flying_without_an_estimate.land()

    commands.go_to_relative.assert_called_once_with(
        Vector3(0.0, 0.0, -HEIGHT_IF_UNKNOWN), pytest.approx(HEIGHT_IF_UNKNOWN / speed)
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
    backup_ends = START + duration + LANDING_APPROACH_BACKUP_TIME  # in the order land() adds them, so it's exact
    time = backup_ends + time_past_the_limit
    still_above = FINAL_DESCENT_HEIGHT + 0.05

    flying_without_an_estimate.update(
        snapshot_at(time, down=still_above, velocity_uncertainty=Stamped(FLOW, time, None), has_position=False)
    )

    if is_past_the_limit:
        assert last_level_setpoint(commands) == pytest.approx(-FINAL_DESCENT_SPEED)
    else:
        commands.send_level_setpoint.assert_not_called()
    assert ("hasn't reached the final descent height" in caplog.text) == is_past_the_limit
