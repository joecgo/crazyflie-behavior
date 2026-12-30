"""The tick context: what one tick decides from, as one frozen value (glossary: Tick context)."""

from dataclasses import dataclass

from crazyflie_behavior.flight_state import FlightState, PhaseEndReason, get_phase_end_reason, is_possibly_flying
from crazyflie_behavior.safety.limits import DecisionTuning
from crazyflie_behavior.snapshot import Snapshot


@dataclass(frozen=True, slots=True)
class TickContext:
    """The snapshot, the flight state and the decision tuning of one tick. It's built at the start of the tick, and the
    safety pre-check, the behavior, the failsafe landing and every safety rule decide from the same one."""

    snapshot: Snapshot
    flight_state: FlightState
    """With this snapshot added, but without anything this tick sends."""
    tuning: DecisionTuning


def is_possibly_flying_this_tick(tick: TickContext) -> bool:
    """Whether the drone could be in the air, judged from the start of the tick (glossary: Possibly flying)."""
    return is_possibly_flying(
        tick.flight_state, tick.snapshot, tick.tuning.reading_limits, tick.tuning.take_off_and_landing
    )


def get_phase_end_reason_this_tick(tick: TickContext) -> PhaseEndReason | None:
    """Why the flight phase under way is over, or None while it goes on (glossary: Phase end reason)."""
    return get_phase_end_reason(
        tick.flight_state, tick.snapshot, tick.tuning.reading_limits, tick.tuning.take_off_and_landing
    )
