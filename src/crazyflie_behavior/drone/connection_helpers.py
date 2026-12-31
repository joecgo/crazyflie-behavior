"""What both adapters answer the same way when they connect and close, so the mock can't drift from the Crazyflie
adapter.

Only the two adapters use it. It has no link, and it sends and logs nothing.
"""

from enum import Enum, auto

from crazyflie_behavior.flight_state import FlightState

ALREADY_CONNECTED_MESSAGE = "Already connected: call disconnect() first, also after a lost link."
"""Why `connect` refuses while a link is open (ADR-0102)."""
STILL_FLYING_MESSAGE = "The drone is still flying: run the rescue landing, or wait a few seconds if it just landed."
"""Why `connect` refuses a drone that's flying (ADR-0038)."""


class LinkClosure(Enum):
    """How to close a link that's up (glossary: Link closure)."""

    LAST_RESORT_LANDING = auto()
    """A flight is still started: send the last-resort landing, then close only the radio link (ADR-0084)."""
    WAIT_FOR_NOT_FLYING = auto()
    """The motors were stopped: closing the link before the drone reports not flying could lock it (ADR-0058)."""
    AT_ONCE = auto()
    """Nothing was flown."""


def choose_link_closure(flight_state: FlightState) -> LinkClosure:
    """How to close the link. A take-off that may have gone out counts as a started flight, so it's never dropped."""
    if flight_state.flight_started_at is not None:
        return LinkClosure.LAST_RESORT_LANDING
    if flight_state.motor_stop_sent_at is not None:
        return LinkClosure.WAIT_FOR_NOT_FLYING
    return LinkClosure.AT_ONCE


def make_lost_link_message(flight_state: FlightState) -> str:
    """What to tell the operator when closing after a lost link. No fresh drone status arrives any more, so it goes by
    the flight state alone, and says "possibly still flying" for a take-off that never lifted too."""
    if flight_state.flight_started_at is not None:
        return (
            "Closing without landing: the link is lost and the drone is possibly still flying. "
            "Run the rescue landing, or tools/emergency_stop.py with something soft under the drone."
        )
    return "Closing without landing: the link is lost. The drone wasn't flying."
