"""What both adapters answer the same way when they connect and close."""

import pytest

from crazyflie_behavior.drone.connection_helpers import LinkClosure, choose_link_closure, make_lost_link_message
from crazyflie_behavior.flight_state import (
    FlightState,
    end_flight_with_motor_stop,
    make_taken_over_flight,
    start_flight,
)

NEVER_FLEW = FlightState()
FLYING = start_flight(NEVER_FLEW, 10.0)
STOPPED = end_flight_with_motor_stop(FLYING, 15.0)
FLYING_AGAIN = start_flight(STOPPED, 20.0)
TAKEN_OVER = make_taken_over_flight(10.0)


@pytest.mark.parametrize(
    ("flight_state", "link_closure"),
    [
        pytest.param(NEVER_FLEW, LinkClosure.AT_ONCE, id="never flew"),
        pytest.param(FLYING, LinkClosure.LAST_RESORT_LANDING, id="flying"),
        pytest.param(STOPPED, LinkClosure.WAIT_FOR_NOT_FLYING, id="motors stopped"),
        pytest.param(FLYING_AGAIN, LinkClosure.LAST_RESORT_LANDING, id="flying again"),
        pytest.param(TAKEN_OVER, LinkClosure.LAST_RESORT_LANDING, id="taken over"),
    ],
)
def test_how_to_close_follows_the_flight_state(flight_state: FlightState, link_closure: LinkClosure) -> None:
    """cflib's own close sends a zero-thrust setpoint, which drops a flying drone (ADR-0038)."""
    assert choose_link_closure(flight_state) is link_closure


@pytest.mark.parametrize(
    ("flight_state", "may_be_flying"), [(NEVER_FLEW, False), (FLYING, True), (STOPPED, False), (TAKEN_OVER, True)]
)
def test_the_text_after_a_lost_link_says_whether_the_drone_may_be_flying(
    flight_state: FlightState, may_be_flying: bool
) -> None:
    text = make_lost_link_message(flight_state)

    assert ("possibly still flying" in text) == may_be_flying
    assert ("Run the rescue landing" in text) == may_be_flying
    assert ("wasn't flying" in text) == (not may_be_flying)
