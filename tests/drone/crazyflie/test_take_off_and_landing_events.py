"""Take-off and landing's events, fed built snapshots: each kind on the update or command that caused it (ADR-0121).
Every case drains what came before it, so an event handed over twice, or a drain that changes the flight, fails
here too."""

from collections.abc import Callable
from unittest.mock import Mock

import pytest
from tests.default_tuning import READING_LIMITS, TAKE_OFF_AND_LANDING_TUNING
from tests.drone.crazyflie.adapter_test_helpers import get_landing_approach_end

from crazyflie_behavior.drone.crazyflie.take_off_and_landing import FlightCommands, TakeOffAndLanding
from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.snapshot import DroneStatus, RangeReading, RangeReadings, Snapshot, Stamped
from crazyflie_behavior.take_off_and_landing_events import TakeOffAndLandingEvent, TakeOffAndLandingEventKind

Kind = TakeOffAndLandingEventKind
TUNING = TAKE_OFF_AND_LANDING_TUNING
START = 100.0
TICK = 0.05
FLOW = 0.01
"""Meters per second: a velocity uncertainty with flow."""
FLYING = DroneStatus(is_armed=True, is_flying=True, is_crashed=False, is_tumbled=False, can_arm=False, is_locked=False)
ON_THE_FLOOR = DroneStatus(
    is_armed=True, is_flying=False, is_crashed=False, is_tumbled=False, can_arm=False, is_locked=False
)
FLYING_HEIGHT = 1.0
"""Meters: the estimate's and down range's height while flying, well above the final descent height."""


def snapshot_at(
    time: float,
    *,
    down: float | None,
    velocity_uncertainty: Stamped[float] | None = None,
    status: DroneStatus = FLYING,
    has_position: bool = True,
) -> Snapshot:
    """A snapshot at `time` whose down range (`down`, meters, or none at all), position and status arrived then."""
    return Snapshot(
        time=time,
        dt=TICK,
        position_estimate=Stamped(Vector3(0.5, -0.25, FLYING_HEIGHT if down is None else down), time, None)
        if has_position
        else None,
        velocity_estimate=None,
        velocity_uncertainty=velocity_uncertainty,
        range_readings=RangeReadings(
            front=None,
            back=None,
            left=None,
            right=None,
            up=None,
            down=None if down is None else Stamped(RangeReading.at_distance(down), time, None),
        ),
        battery_voltage=None,
        previous_battery_voltage=None,
        drone_status=Stamped(status, time, None),
    )


def drained(take_off_and_landing: TakeOffAndLanding) -> TakeOffAndLanding:
    """`take_off_and_landing` with the events so far handed over, so a case sees only its own."""
    take_off_and_landing.drain_events()
    return take_off_and_landing


def on_the_floor(commands: Mock) -> TakeOffAndLanding:
    """Armed on the floor, after an update at START."""
    take_off_and_landing = TakeOffAndLanding(commands, reading_limits=READING_LIMITS, tuning=TUNING)
    take_off_and_landing.update(
        snapshot_at(START, down=0.02, velocity_uncertainty=Stamped(FLOW, START, None), status=ON_THE_FLOOR)
    )
    return take_off_and_landing


def climbing(commands: Mock) -> TakeOffAndLanding:
    """In the initial climb: a take-off from the floor at START."""
    take_off_and_landing = on_the_floor(commands)
    take_off_and_landing.take_off(FLYING_HEIGHT)
    return drained(take_off_and_landing)


def climbing_to_height(commands: Mock) -> TakeOffAndLanding:
    """In the high-level climb, handed over at the final descent height at START + TICK."""
    take_off_and_landing = climbing(commands)
    now = START + TICK
    take_off_and_landing.update(
        snapshot_at(now, down=TUNING.final_descent_height, velocity_uncertainty=Stamped(FLOW, now, None))
    )
    commands.go_to.reset_mock()  # so a case finds only its own move
    return drained(take_off_and_landing)


def flying(commands: Mock, *, has_position: bool = True) -> TakeOffAndLanding:
    """Flying at FLYING_HEIGHT past the initial climb, after an update at START: no phase under way."""
    take_off_and_landing = TakeOffAndLanding(commands, reading_limits=READING_LIMITS, tuning=TUNING)
    at_the_start = snapshot_at(
        START, down=FLYING_HEIGHT, velocity_uncertainty=Stamped(FLOW, START, None), has_position=has_position
    )
    take_off_and_landing.take_over_flight(at_the_start)
    take_off_and_landing.update(at_the_start)
    return drained(take_off_and_landing)


def approaching(commands: Mock) -> TakeOffAndLanding:
    """In the landing approach, started at START."""
    take_off_and_landing = flying(commands)
    take_off_and_landing.land()
    return drained(take_off_and_landing)


def descending(commands: Mock) -> TakeOffAndLanding:
    """In a level final descent from the final descent height, started at START + TICK."""
    take_off_and_landing = approaching(commands)
    take_off_and_landing.update(snapshot_at(START + TICK, down=TUNING.final_descent_height))
    return drained(take_off_and_landing)


def event(kind: TakeOffAndLandingEventKind, **numbers: float | None) -> TakeOffAndLandingEvent:
    return TakeOffAndLandingEvent(kind, **numbers)


type EventsAndExpected = tuple[tuple[TakeOffAndLandingEvent, ...], list[TakeOffAndLandingEvent]]
"""What one step reported, and what it should have."""


# --- Each path: one step from a state, and the events it reports ---------------------


def climb_starts(commands: Mock) -> EventsAndExpected:
    take_off_and_landing = on_the_floor(commands)
    take_off_and_landing.take_off(FLYING_HEIGHT)
    return take_off_and_landing.drain_events(), [event(Kind.INITIAL_CLIMB_STARTED)]


def climb_hands_over(commands: Mock) -> EventsAndExpected:
    take_off_and_landing = climbing(commands)
    now = START + TICK
    take_off_and_landing.update(
        snapshot_at(now, down=TUNING.final_descent_height, velocity_uncertainty=Stamped(FLOW, now, None))
    )
    return take_off_and_landing.drain_events(), [
        event(Kind.INITIAL_CLIMB_HANDED_OVER, down_distance=TUNING.final_descent_height, height=FLYING_HEIGHT)
    ]


def climb_time_limit_up(commands: Mock) -> EventsAndExpected:
    take_off_and_landing = climbing(commands)
    now = START + TUNING.initial_climb_time_limit
    take_off_and_landing.update(snapshot_at(now, down=0.05, velocity_uncertainty=Stamped(FLOW, now, None)))
    return take_off_and_landing.drain_events(), [
        event(Kind.INITIAL_CLIMB_TIME_LIMIT_UP),
        event(Kind.FINAL_DESCENT_STARTED_LEVEL, down_distance=0.05),
    ]


def climb_time_limit_up_on_the_floor(commands: Mock) -> EventsAndExpected:
    take_off_and_landing = climbing(commands)
    now = START + TUNING.initial_climb_time_limit
    take_off_and_landing.update(
        snapshot_at(now, down=0.02, velocity_uncertainty=Stamped(FLOW, now, None), status=ON_THE_FLOOR)
    )
    # The time limit says why the motors stopped: no motor stop event after it.
    return take_off_and_landing.drain_events(), [event(Kind.INITIAL_CLIMB_TIME_LIMIT_UP)]


def climb_ends_with_no_flow(commands: Mock) -> EventsAndExpected:
    take_off_and_landing = climbing(commands)
    now = START + TICK
    no_flow = 5.0
    take_off_and_landing.update(
        snapshot_at(now, down=TUNING.final_descent_height, velocity_uncertainty=Stamped(no_flow, now, None))
    )
    return take_off_and_landing.drain_events(), [
        event(Kind.INITIAL_CLIMB_NO_FLOW, down_distance=TUNING.final_descent_height, velocity_uncertainty=no_flow),
        event(Kind.FINAL_DESCENT_STARTED_LEVEL, down_distance=TUNING.final_descent_height),
    ]


def climb_ends_with_no_velocity_uncertainty(commands: Mock) -> EventsAndExpected:
    take_off_and_landing = climbing(commands)
    take_off_and_landing.update(snapshot_at(START + TICK, down=TUNING.final_descent_height))
    return take_off_and_landing.drain_events(), [
        event(Kind.INITIAL_CLIMB_NO_FLOW, down_distance=TUNING.final_descent_height),
        event(Kind.FINAL_DESCENT_STARTED_LEVEL, down_distance=TUNING.final_descent_height),
    ]


def climb_ends_with_a_stale_velocity_uncertainty(commands: Mock) -> EventsAndExpected:
    take_off_and_landing = climbing(commands)
    now = START + 2 * READING_LIMITS.stale_after
    arrived = now - READING_LIMITS.stale_after - TICK
    take_off_and_landing.update(
        snapshot_at(now, down=TUNING.final_descent_height, velocity_uncertainty=Stamped(FLOW, arrived, None))
    )
    return take_off_and_landing.drain_events(), [
        event(Kind.INITIAL_CLIMB_STALE_VELOCITY_UNCERTAINTY, velocity_uncertainty_age=now - arrived),
        event(Kind.FINAL_DESCENT_STARTED_LEVEL, down_distance=TUNING.final_descent_height),
    ]


def approach_starts(commands: Mock) -> EventsAndExpected:
    take_off_and_landing = flying(commands)
    take_off_and_landing.land()
    [target, duration] = commands.go_to.call_args.args
    return take_off_and_landing.drain_events(), [
        event(Kind.LANDING_APPROACH_STARTED, height=target.z, duration=duration)
    ]


def land_during_the_high_level_climb(commands: Mock) -> EventsAndExpected:
    take_off_and_landing = climbing_to_height(commands)
    take_off_and_landing.update(snapshot_at(START + 2 * TICK, down=0.5))
    take_off_and_landing.land()
    [target, duration] = commands.go_to.call_args.args
    return take_off_and_landing.drain_events(), [
        event(Kind.LANDING_APPROACH_STARTED, height=target.z, duration=duration)
    ]


def high_level_climb_ends(commands: Mock) -> EventsAndExpected:
    take_off_and_landing = climbing_to_height(commands)
    take_off_and_landing.update(snapshot_at(START + 60.0, down=FLYING_HEIGHT))
    take_off_and_landing.cancel_phase()  # no phase is left to cancel
    return take_off_and_landing.drain_events(), []


def a_new_command_during_the_high_level_climb(commands: Mock) -> EventsAndExpected:
    take_off_and_landing = climbing_to_height(commands)
    take_off_and_landing.cancel_phase()
    return take_off_and_landing.drain_events(), []


def approach_starts_without_a_position_estimate(commands: Mock) -> EventsAndExpected:
    take_off_and_landing = flying(commands, has_position=False)
    take_off_and_landing.land()
    [_offset, duration] = commands.go_to_relative.call_args.args
    return take_off_and_landing.drain_events(), [event(Kind.LANDING_APPROACH_STARTED, duration=duration)]


def land_at_the_final_descent_height_skips_the_approach(commands: Mock) -> EventsAndExpected:
    take_off_and_landing = flying(commands)
    take_off_and_landing.update(snapshot_at(START + TICK, down=TUNING.final_descent_height))
    take_off_and_landing.land()
    return take_off_and_landing.drain_events(), [
        event(Kind.FINAL_DESCENT_STARTED_LEVEL, down_distance=TUNING.final_descent_height)
    ]


def approach_reaches_the_final_descent_height(commands: Mock) -> EventsAndExpected:
    take_off_and_landing = approaching(commands)
    take_off_and_landing.update(snapshot_at(START + TICK, down=TUNING.final_descent_height))
    return take_off_and_landing.drain_events(), [
        event(Kind.FINAL_DESCENT_STARTED_LEVEL, down_distance=TUNING.final_descent_height)
    ]


def approach_backup_time_up(commands: Mock) -> EventsAndExpected:
    take_off_and_landing = approaching(commands)
    take_off_and_landing.update(snapshot_at(get_landing_approach_end(take_off_and_landing), down=FLYING_HEIGHT))
    return take_off_and_landing.drain_events(), [
        event(Kind.LANDING_APPROACH_BACKUP_TIME_UP),
        event(Kind.FINAL_DESCENT_STARTED_LEVEL, down_distance=FLYING_HEIGHT),
    ]


def approach_backup_time_up_with_no_down_range(commands: Mock) -> EventsAndExpected:
    take_off_and_landing = approaching(commands)
    take_off_and_landing.update(snapshot_at(get_landing_approach_end(take_off_and_landing), down=None))
    [_offset, duration] = commands.go_to_relative.call_args.args
    return take_off_and_landing.drain_events(), [
        event(Kind.LANDING_APPROACH_BACKUP_TIME_UP),
        event(Kind.FINAL_DESCENT_STARTED_HIGH_LEVEL, duration=duration),
    ]


def take_off_during_the_approach_cancels_it(commands: Mock) -> EventsAndExpected:
    take_off_and_landing = approaching(commands)
    take_off_and_landing.take_off(FLYING_HEIGHT)
    return take_off_and_landing.drain_events(), [event(Kind.LANDING_CANCELLED)]


def take_off_on_the_floor_during_the_approach_cancels_it(commands: Mock) -> EventsAndExpected:
    take_off_and_landing = approaching(commands)
    # Settled on the floor before the down range reached the final descent height: no longer "possibly flying".
    take_off_and_landing.update(snapshot_at(START + TICK, down=None, status=ON_THE_FLOOR))
    take_off_and_landing.take_off(FLYING_HEIGHT)
    return take_off_and_landing.drain_events(), [event(Kind.LANDING_CANCELLED), event(Kind.INITIAL_CLIMB_STARTED)]


def descent_confirms_touchdown(commands: Mock) -> EventsAndExpected:
    take_off_and_landing = descending(commands)
    low = READING_LIMITS.touchdown_down_range
    take_off_and_landing.update(snapshot_at(START + 2 * TICK, down=low))
    take_off_and_landing.update(snapshot_at(START + 3 * TICK + TUNING.touchdown_hold, down=low))
    return take_off_and_landing.drain_events(), [event(Kind.TOUCHDOWN_CONFIRMED)]


def land_during_a_climb_that_stayed_low(commands: Mock) -> EventsAndExpected:
    # Low through the climb for the whole hold, then a land: only readings from the final descent on confirm touchdown.
    take_off_and_landing = climbing(commands)
    low = READING_LIMITS.touchdown_down_range
    landed_at = START + 2 * TICK + TUNING.touchdown_hold
    for time in (START + TICK, landed_at):
        take_off_and_landing.update(snapshot_at(time, down=low, velocity_uncertainty=Stamped(FLOW, time, None)))
    take_off_and_landing.drain_events()
    take_off_and_landing.land()
    take_off_and_landing.update(snapshot_at(landed_at + TICK, down=low))
    return take_off_and_landing.drain_events(), [event(Kind.FINAL_DESCENT_STARTED_LEVEL, down_distance=low)]


def descent_time_limit_up(commands: Mock) -> EventsAndExpected:
    take_off_and_landing = descending(commands)
    late = START + TICK + TUNING.final_descent_time_margin + FLYING_HEIGHT / TUNING.final_descent_speed + 10.0
    take_off_and_landing.update(snapshot_at(late, down=TUNING.final_descent_height))
    return take_off_and_landing.drain_events(), [event(Kind.FINAL_DESCENT_TIME_LIMIT_UP)]


PATHS: list[Callable[[Mock], EventsAndExpected]] = [
    climb_starts,
    climb_hands_over,
    climb_time_limit_up,
    climb_time_limit_up_on_the_floor,
    climb_ends_with_no_flow,
    climb_ends_with_no_velocity_uncertainty,
    climb_ends_with_a_stale_velocity_uncertainty,
    land_during_the_high_level_climb,
    high_level_climb_ends,
    a_new_command_during_the_high_level_climb,
    approach_starts,
    approach_starts_without_a_position_estimate,
    land_at_the_final_descent_height_skips_the_approach,
    approach_reaches_the_final_descent_height,
    approach_backup_time_up,
    approach_backup_time_up_with_no_down_range,
    take_off_during_the_approach_cancels_it,
    take_off_on_the_floor_during_the_approach_cancels_it,
    descent_confirms_touchdown,
    land_during_a_climb_that_stayed_low,
    descent_time_limit_up,
]


@pytest.mark.parametrize("path", PATHS)
def test_each_take_off_and_landing_path_reports_its_events_once_in_order(
    path: Callable[[Mock], EventsAndExpected],
) -> None:
    events, expected = path(Mock(spec=FlightCommands))

    assert list(events) == expected


# --- Stops from outside take-off and landing ------------------------------------------

STATES: dict[str, Callable[[Mock], TakeOffAndLanding]] = {
    "climbing": climbing,
    "climbing to height": climbing_to_height,
    "approaching": approaching,
    "descending": descending,
    "no phase": flying,
    "on the floor": on_the_floor,
}
STOPS: dict[str, tuple[Callable[[TakeOffAndLanding], None], TakeOffAndLandingEventKind]] = {
    "motor stop": (TakeOffAndLanding.stop_motors, Kind.MOTOR_STOP_ENDED_PHASE),
    "emergency stop": (TakeOffAndLanding.emergency_stop, Kind.EMERGENCY_STOP_ENDED_PHASE),
}


@pytest.mark.parametrize("stop_name", list(STOPS))
@pytest.mark.parametrize("state_name", list(STATES))
def test_a_stop_ends_the_phase_under_way_with_one_event_and_reports_nothing_with_none(
    state_name: str, stop_name: str
) -> None:
    take_off_and_landing = STATES[state_name](Mock(spec=FlightCommands))
    stop, kind = STOPS[stop_name]
    is_in_a_phase = state_name in ("climbing", "climbing to height", "approaching", "descending")

    stop(take_off_and_landing)

    assert take_off_and_landing.drain_events() == ((event(kind),) if is_in_a_phase else ())
