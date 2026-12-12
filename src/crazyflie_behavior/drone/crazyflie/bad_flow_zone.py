"""Crossing the bad-flow zone level (ADR-0048, ADR-0056, ADR-0077): the flow check. Its numbers are in
`TakeOffAndLandingTuning`.

This module doesn't import cflib, so it's type-checked strictly and unit-tested without a drone.
"""

from crazyflie_behavior.drone.interface import ReadingLimits
from crazyflie_behavior.snapshot import Snapshot


def has_fresh_flow(snapshot: Snapshot, reading_limits: ReadingLimits) -> bool:
    """A velocity uncertainty fresh at the snapshot's time, from 0 to under `flow_velocity_uncertainty`
    (ADR-0060, ADR-0077).

    Missing, stale, negative or not finite is no flow.
    """
    uncertainty = snapshot.velocity_uncertainty
    # False for NaN and for either infinity, so only a finite value can pass.
    return (
        uncertainty is not None
        and not uncertainty.is_stale(snapshot.time, reading_limits.stale_after)
        and 0.0 <= uncertainty.value < reading_limits.flow_velocity_uncertainty
    )
