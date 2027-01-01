"""The take-off and landing tuning group. It's a shared module: the flight state and the safety layer decide with it,
and the drone package needs it for the last-resort landing."""

from dataclasses import dataclass
from typing import ClassVar

from crazyflie_behavior.tuning import TuningGroup


@dataclass(frozen=True, slots=True)
class TakeOffAndLandingTuning(TuningGroup):
    """Take-off and landing: crossing the bad-flow zone level, going up and down above it, and touchdown."""

    NAME: ClassVar[str] = "take_off_and_landing"

    # Crossing the bad-flow zone level (ADR-0048, ADR-0056, ADR-0077).
    initial_climb_speed: float = 0.4
    """Meters per second: up in the level initial climb (ADR-0070, ADR-0077)."""
    final_descent_speed: float = 0.3
    """Meters per second: down in the final descent, level or by one high-level move; it also sets the final
    descent's time limit (ADR-0072, ADR-0099)."""
    final_descent_height: float = 0.15
    """Meters, by the down range: the initial climb ends here. The final descent starts here, or higher up if flow
    or the down range distance is lost there. Take-off targets must be above it."""
    initial_climb_time_limit: float = 1.5
    """Seconds from the take-off to the end of the initial climb, or the drone lands."""

    # Above the bad-flow zone, on velocity setpoints.
    take_off_height_speed: float = 0.4
    """Meters per second: up in the steady climb."""
    climb_braking_distance: float = 0.2
    """Meters below the take-off height where the steady climb ends and the climb's last high-level move takes over. It
    goes with `take_off_height_speed`: from this far, that move asks for the same speed, so the drone neither slows down
    nor speeds up there. The last move never goes further than this."""
    steady_climb_backup_time: float = 1.0
    """Seconds the steady climb may take longer than planned before the drone lands."""
    landing_approach_speed: float = 0.3
    """Meters per second: down in the landing approach."""
    landing_approach_backup_time: float = 1.0
    """Seconds the landing approach may take longer than planned before the final descent starts anyway."""
    landing_brake_time: float = 0.5
    """Seconds a landing approach goes on without flow at its start, to stop any sideways movement first."""

    hover_settle_duration: float = 1.0
    """Seconds to settle into a hover."""
    min_move_duration: float = 0.5
    """Seconds: the shortest move of a behavior's. The climb's last move is the one move without a duration."""
    take_off_status_grace: float = 1.0
    """Seconds after a take-off is sent during which the drone is possibly flying before its
    status shows it (ADR-0032). VERIFY at the bench."""

    # Touchdown (ADR-0012, ADR-0019).
    touchdown_hold: float = 0.3
    """Seconds the down range must stay at or below the reading limits' `touchdown_down_range` to confirm
    touchdown, so one noisy reading can't."""
    recent_down_range_window: float = 1.0
    """Seconds a down window lasts: how far back, at least, the final descent's time limit looks for the highest down
    range distance. If the latest one is older than this, the time limit assumes `height_if_unknown`. In the first down
    window after a take-over, it assumes at least that."""
    final_descent_time_margin: float = 2.0
    """Seconds added to the final descent's time limit."""
    height_if_unknown: float = 2.0
    """Meters. How high the drone is assumed to be when its height is unknown: about the ceiling. A down range
    distance can still show it's higher."""

    last_resort_landing_speed: float = 0.3
    """Meters per second: sets the last-resort landing's fixed time, the time to come down from the highest
    height assumed (ADR-0084, ADR-0099)."""
