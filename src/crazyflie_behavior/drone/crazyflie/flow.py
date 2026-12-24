"""Whether the Flow deck sees flow: the check at the end of the initial climb.

This module doesn't import cflib, so it's type-checked strictly and unit-tested without a drone.
"""

from crazyflie_behavior.reading_limits import ReadingLimits
from crazyflie_behavior.snapshot import Snapshot, is_value_usable


def has_fresh_flow(snapshot: Snapshot, reading_limits: ReadingLimits) -> bool:
    """A velocity uncertainty fresh at the snapshot's time, from 0 to under `flow_velocity_uncertainty`
    (ADR-0060, ADR-0077).

    Missing, stale, negative or not finite is no flow.
    """
    uncertainty = snapshot.velocity_uncertainty
    return (
        is_value_usable(uncertainty, snapshot.time, reading_limits.stale_after)
        and 0.0 <= uncertainty.value < reading_limits.flow_velocity_uncertainty
    )
