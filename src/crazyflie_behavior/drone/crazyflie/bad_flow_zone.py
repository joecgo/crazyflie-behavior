"""Crossing the bad-flow zone level (ADR-0048, ADR-0056, ADR-0077): its numbers and the flow check.

This module doesn't import cflib, so it's type-checked strictly and unit-tested without a drone.
"""

from crazyflie_behavior.drone.interface import FLOW_VELOCITY_UNCERTAINTY, STALE_AFTER
from crazyflie_behavior.snapshot import Snapshot

INITIAL_CLIMB_SPEED = 0.4
"""Meters per second: up in the level initial climb (ADR-0070, ADR-0077)."""
FINAL_DESCENT_SPEED = 0.3
"""Meters per second: down in the final descent, level or by one high-level move; it also sets the final
descent's time limit (ADR-0072, ADR-0099)."""
FINAL_DESCENT_HEIGHT = 0.15
"""Meters, by the down range: the initial climb ends here and the final descent starts here. Take-off
targets must be above it."""
INITIAL_CLIMB_TIME_LIMIT = 1.5
"""Seconds from the take-off to the end of the initial climb, or the drone lands."""


def has_fresh_flow(snapshot: Snapshot) -> bool:
    """A velocity uncertainty fresh at the snapshot's time, from 0 to under FLOW_VELOCITY_UNCERTAINTY (ADR-0060,
    ADR-0077).

    Missing, stale, negative or not finite is no flow.
    """
    uncertainty = snapshot.velocity_uncertainty
    # False for NaN and for either infinity, so only a finite value can pass.
    return (
        uncertainty is not None
        and not uncertainty.is_stale(snapshot.time, STALE_AFTER)
        and 0.0 <= uncertainty.value < FLOW_VELOCITY_UNCERTAINTY
    )
