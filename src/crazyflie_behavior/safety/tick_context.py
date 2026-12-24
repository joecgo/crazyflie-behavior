"""The tick context: what one tick decides from, as one frozen value (glossary: Tick context)."""

from dataclasses import dataclass

from crazyflie_behavior.flight_state import FlightState, is_in_initial_climb, may_be_flying
from crazyflie_behavior.safety.limits import Limits
from crazyflie_behavior.snapshot import Snapshot


@dataclass(frozen=True, slots=True)
class TickContext:
    """The snapshot, the flight state and the limits of one tick. The tick step builds it at the start of the tick, and
    the safety pre-check and every safety rule decide from the same one."""

    snapshot: Snapshot
    flight_state: FlightState
    """As it was at the start of the tick: without this snapshot's down range or anything this tick sends."""
    limits: Limits

    @property
    def may_be_flying(self) -> bool:
        """Whether the drone may be in the air (glossary: May be flying)."""
        return may_be_flying(self.flight_state, self.snapshot, self.limits.reading, self.limits.take_off_and_landing)

    @property
    def is_in_initial_climb(self) -> bool:
        """Whether the drone climbs level through the bad-flow zone, at the start of a take-off."""
        return is_in_initial_climb(self.flight_state)
