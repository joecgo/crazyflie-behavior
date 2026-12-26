"""Take-off and landing events: a phase starting or ending, or how touchdown happened (ADR-0121).

Take-off and landing reports them through the drone interface's `drain_events()`, and the tick step hands them to
the recorder after the send. Behaviors never see them. The log file keeps every take-off and landing line for
people; these are only what a replay or a page of recorded flights reads, so log wording never becomes part of the
recording's format.
"""

from dataclasses import dataclass
from enum import Enum, auto


class TakeOffAndLandingEventKind(Enum):
    """What happened. A recording names each one through its own table, so renaming one here changes no recording."""

    INITIAL_CLIMB_STARTED = auto()
    INITIAL_CLIMB_HANDED_OVER = auto()
    """The initial climb ended with the hand-over to a high-level climb to the take-off height (ADR-0048)."""
    INITIAL_CLIMB_TIME_LIMIT_UP = auto()
    """The initial climb ended in a landing: its time limit was up (ADR-0049)."""
    INITIAL_CLIMB_STALE_VELOCITY_UNCERTAINTY = auto()
    """The initial climb ended in a landing: the velocity uncertainty was stale at its end."""
    INITIAL_CLIMB_NO_FLOW = auto()
    """The initial climb ended in a landing: no flow at its end."""
    LANDING_APPROACH_STARTED = auto()
    LANDING_APPROACH_BACKUP_TIME_UP = auto()
    """The landing approach's backup time ended it before the down range did, so the final descent starts on the same
    tick (ADR-0068)."""
    FINAL_DESCENT_STARTED_LEVEL = auto()
    """Down on level setpoints, with a fresh down range distance (ADR-0019, ADR-0048)."""
    FINAL_DESCENT_STARTED_HIGH_LEVEL = auto()
    """One high-level move down, without a fresh down range distance (ADR-0099)."""
    TOUCHDOWN_CONFIRMED = auto()
    """The down range confirmed touchdown, so the motors stop."""
    FINAL_DESCENT_TIME_LIMIT_UP = auto()
    """Touchdown never confirmed: the final descent's time limit was up, so the motors stop."""
    LANDING_CANCELLED = auto()
    """A new movement command cancelled the landing approach. In the final descent, movement commands are ignored."""
    MOTOR_STOP_ENDED_PHASE = auto()
    """A motor stop ended the phase under way: a disarm, or a land on a drone that isn't flying."""
    EMERGENCY_STOP_ENDED_PHASE = auto()
    """An emergency stop ended the phase under way."""


@dataclass(frozen=True, slots=True)
class TakeOffAndLandingEvent:
    """One take-off and landing event, with the numbers that describe it. A number its kind doesn't have is None."""

    kind: TakeOffAndLandingEventKind
    down_distance: float | None = None
    """Meters, by the down range: at the hand-over, at the end of an initial climb with no flow, or where a level
    final descent started."""
    height: float | None = None
    """Meters: the take-off height climbed to after the hand-over, or the height a landing approach aims for. None for
    a landing approach with no position estimate, which moves down by its fixed distance instead."""
    duration: float | None = None
    """Seconds: a landing approach's move, or a high-level final descent's move."""
    velocity_uncertainty: float | None = None
    """Meters per second, at the end of an initial climb with no flow. None when it was missing."""
    velocity_uncertainty_age: float | None = None
    """Seconds: how old the velocity uncertainty was at the end of the initial climb, when it was stale."""
