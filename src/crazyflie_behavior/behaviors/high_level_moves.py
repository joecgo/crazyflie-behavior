"""The high-level moves a take-off and a landing are both built from. Each says how far and how long, from the tick
context."""

from crazyflie_behavior.drone_commands import HighLevelMove, RelativeHighLevelMove
from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.safety.tick_context import TickContext


def make_hover(tick: TickContext) -> RelativeHighLevelMove:
    """The drone holds at the high-level commander's own setpoint, or at its own position estimate after a setpoint
    stream: both are on board, so no telemetry delay goes into it. It keeps the yaw (ADR-0103)."""
    return RelativeHighLevelMove(Vector3.ZERO, tick.tuning.take_off_and_landing.hover_settle_duration)


def make_vertical_move(start: Vector3, height: float, speed: float, tick: TickContext) -> HighLevelMove:
    """Straight up or down from `start` to `height`, at `speed` on average."""
    return HighLevelMove(Vector3(start.x, start.y, height), compute_move_duration(height - start.z, speed, tick))


def compute_move_duration(distance: float, speed: float, tick: TickContext) -> float:
    """Seconds. The high-level commander takes a duration, not a speed. The minimum stops a tiny distance from becoming
    a near-instant, violent move."""
    if speed <= 0.0:
        raise ValueError(f"Speed must be positive: {speed}")
    return max(abs(distance) / speed, tick.tuning.take_off_and_landing.min_move_duration)


def get_estimated_position(tick: TickContext) -> Vector3 | None:
    """Where the drone estimates it is, or None without a finite estimate. A stale one counts: the failsafe landing
    still goes straight down from it."""
    estimate = tick.snapshot.position_estimate
    if estimate is None or not estimate.value.is_finite():
        return None
    return estimate.value
