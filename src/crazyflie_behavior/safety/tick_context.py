"""The tick context: what one tick decides from, as one frozen value (glossary: Tick context)."""

from dataclasses import dataclass

from crazyflie_behavior.flight_state import (
    FlightState,
    LandingApproach,
    PhaseEndReason,
    SteadyClimb,
    get_landing_approach_end_reason,
    get_or_make_landing_approach,
    get_or_make_steady_climb,
    get_phase_end_reason,
    get_steady_climb_end_reason,
    is_possibly_flying,
)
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


def get_or_make_steady_climb_this_tick(tick: TickContext, height: float) -> SteadyClimb:
    """The steady climb under way, or the one to `height` meters that would start now."""
    tuning = tick.tuning
    return get_or_make_steady_climb(
        tick.flight_state, tick.snapshot, height, tuning.reading_limits, tuning.take_off_and_landing
    )


def get_steady_climb_end_reason_this_tick(tick: TickContext, height: float) -> PhaseEndReason | None:
    """Why the steady climb under way is over, or the one to `height` meters that would start now. None if it isn't."""
    climb = get_or_make_steady_climb_this_tick(tick, height)
    tuning = tick.tuning
    return get_steady_climb_end_reason(climb, tick.snapshot, tuning.reading_limits, tuning.take_off_and_landing)


def get_or_make_landing_approach_this_tick(tick: TickContext) -> LandingApproach:
    """The landing approach under way, or the one that would start now."""
    return get_or_make_landing_approach(tick.flight_state, tick.snapshot, tick.tuning.take_off_and_landing)


def get_landing_approach_end_reason_this_tick(tick: TickContext) -> PhaseEndReason | None:
    """Why the landing approach under way is over, or the one that would start now. None if it isn't."""
    approach = get_or_make_landing_approach_this_tick(tick)
    tuning = tick.tuning
    return get_landing_approach_end_reason(approach, tick.snapshot, tuning.reading_limits, tuning.take_off_and_landing)
