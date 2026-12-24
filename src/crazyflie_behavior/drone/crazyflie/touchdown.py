"""Deciding whether a landing has really touched down, and when the final descent must be over (ADR-0012,
ADR-0019). Every down range the take-off and landing code reads goes through `get_fresh_down_distance` here.

A landing stops the motors once the down range confirms touchdown, or once the
final descent's time limit is up, when the drone must be on the floor. It never
stops them just because the planned descent is over: a plan made from a stale
or drifted height estimate could cut them in mid-air. This module doesn't
import cflib, so it's type-checked strictly and unit-tested without a drone.
"""

from crazyflie_behavior.drone.crazyflie.adapter_tuning import TakeOffAndLandingTuning
from crazyflie_behavior.drone.interface import ReadingLimits
from crazyflie_behavior.snapshot import RangeStatus, Snapshot, Stamped, is_value_usable


def get_fresh_down_distance(snapshot: Snapshot, reading_limits: ReadingLimits) -> Stamped[float] | None:
    """The down range's distance, if it's a finite distance reading fresh at the snapshot's time.

    Every down range read in the take-off and landing code goes through here, so not finite counts as missing
    everywhere (ADR-0110).
    """
    down = snapshot.range_readings.down
    if (
        not is_value_usable(down, snapshot.time, reading_limits.stale_after)
        or down.value.status is not RangeStatus.DISTANCE
        or down.value.distance is None
    ):
        return None
    return Stamped(down.value.distance, down.arrival_time, down.drone_time)


def compute_final_descent_deadline(
    start: float, highest_recent_distance: float | None, tuning: TakeOffAndLandingTuning
) -> float:
    """When the final descent must be over: by then the drone is on the floor.

    Computed when the final descent starts, from the highest recent down range
    (so a short outlier can't shorten it), or `height_if_unknown` without one, at
    the final descent's speed, plus `final_descent_time_margin`.
    """
    height = tuning.height_if_unknown if highest_recent_distance is None else highest_recent_distance
    return start + height / tuning.final_descent_speed + tuning.final_descent_time_margin


class TouchdownDetector:
    """Watches the down range during an initial climb or a landing. It says when touchdown is confirmed, and gives the
    highest recent reading, which sets the final descent's time limit.

    Take-off and landing builds a new one when either starts. A landing that starts during the initial climb keeps
    the climb's, for the readings it already has (ADR-0049).

    It remembers readings across ticks, so it's an ordinary class, not a
    dataclass (ADR-0018). Give it every snapshot from then on.
    It takes its time from each snapshot, never from a clock (ADR-0104).
    """

    def __init__(self, reading_limits: ReadingLimits, tuning: TakeOffAndLandingTuning) -> None:
        self._reading_limits = reading_limits
        self._tuning = tuning
        self._recent_down_readings: list[Stamped[float]] = []
        self._low_since: float | None = None

    def observe(self, snapshot: Snapshot) -> None:
        reading = get_fresh_down_distance(snapshot, self._reading_limits)
        if reading is None:
            self._low_since = None  # without a fresh, finite distance, the hold starts over
        else:
            if not self._recent_down_readings or self._recent_down_readings[-1].arrival_time != reading.arrival_time:
                self._recent_down_readings.append(reading)
            if reading.value > self._reading_limits.touchdown_down_range:
                self._low_since = None
            elif self._low_since is None:
                self._low_since = reading.arrival_time
        self._recent_down_readings = [
            recent_reading
            for recent_reading in self._recent_down_readings
            if recent_reading.compute_age(snapshot.time) <= self._tuning.recent_down_range_window
        ]

    def is_touchdown_confirmed(self, snapshot: Snapshot) -> bool:
        """True once the down range has stayed low for `touchdown_hold` by the snapshot's time."""
        return self._low_since is not None and snapshot.time - self._low_since >= self._tuning.touchdown_hold

    def compute_highest_recent_distance(self) -> float | None:
        """The highest down range in the last `recent_down_range_window`, if any."""
        return max((recent_reading.value for recent_reading in self._recent_down_readings), default=None)
