"""The tuning the safety rules decide with: the safety layer's own group, and the two it shares with the drone
package."""

from dataclasses import dataclass
from typing import ClassVar

from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.reading_limits import ReadingLimits
from crazyflie_behavior.take_off_and_landing_tuning import TakeOffAndLandingTuning
from crazyflie_behavior.tuning import TuningGroup, make_overridable_field


@dataclass(frozen=True, slots=True)
class SafetyTuning(TuningGroup):
    """The safety layer's limits (ADR-0115). The ones it shares with the adapters are in `ReadingLimits`
    and `TakeOffAndLandingTuning`."""

    NAME: ClassVar[str] = "safety"

    battery_stale_after: float = 3.0
    """Seconds. The battery voltage streams once a second. Every other value's age limit is the reading
    limits' `stale_after` (ADR-0081)."""
    # Battery limits (ADR-0051).
    low_battery_voltage: float = 3.2
    """Volts. The low-battery limit: the safety pre-check fails when two readings in a row are below it (ADR-0069)."""
    battery_sag_voltage: float = 0.42
    """Volts. The sag value the take-off limit allows for."""
    take_off_max_distance_from_reset_point: float = 0.05
    """Meters: on a take-off request with flow arriving, how far from the reset point (0, 0) the horizontal
    position estimate may be (ADR-0054). How fast the estimate may be moving then is in the reading limits:
    `floor_max_speed` (ADR-0060)."""
    velocity_uncertainty_limit_per_meter: float = 0.1
    """Meters per second, per meter of height: in flight, the velocity uncertainty must be under this times the
    height, kept between the reading limits' `flow_velocity_uncertainty` and the cap below (ADR-0064)."""
    max_velocity_uncertainty_limit: float = 0.1
    """Meters per second: the cap on the in-flight velocity uncertainty limit (ADR-0064)."""
    # Move-to mode's pace and flight box (ADR-0123, ADR-0126).
    move_max_average_speed: float = make_overridable_field(0.5, lowest=0.1, highest=0.5, unit="m/s")
    """Meters per second: a move's distance divided by its duration never exceeds this, so a long move can't be
    planned over a short time. A move's duration comes from it divided by `MOVE_PEAK_SPEED_FACTOR`, so a move averages
    less still.
    It says nothing about the speed at any moment inside the move; the firmware's velocity cap limits that, on each
    axis, and this is never above it (ADR-0126)."""
    flight_box_min_x: float = make_overridable_field(0.0, lowest=-3.0, highest=0.0, unit="m")
    """The flight box, in meters in the estimate's frame, whose origin is the launch point (ADR-0054). Each
    x and y range keeps the launch point inside the box; the height range starts above the floor it launches from."""
    flight_box_max_x: float = make_overridable_field(2.0, lowest=0.5, highest=3.0, unit="m")
    flight_box_min_y: float = make_overridable_field(0.0, lowest=-3.0, highest=0.0, unit="m")
    flight_box_max_y: float = make_overridable_field(2.0, lowest=0.5, highest=3.0, unit="m")
    """+y is to the drone's left at launch, so the default box is the square ahead and left of the launch point."""
    flight_box_min_height: float = make_overridable_field(0.4, lowest=0.3, highest=0.5, unit="m")
    flight_box_max_height: float = make_overridable_field(1.0, lowest=0.6, highest=1.5, unit="m")

    @property
    def take_off_battery_voltage(self) -> float:
        """Volts. The take-off limit: a take-off is refused below this, so the sag doesn't fail the safety
        pre-check at once."""
        return self.low_battery_voltage + self.battery_sag_voltage

    def is_in_flight_box(self, position: Vector3) -> bool:
        """Whether a position is inside the flight box, edges included. False for one that isn't finite."""
        return (
            self.flight_box_min_x <= position.x <= self.flight_box_max_x
            and self.flight_box_min_y <= position.y <= self.flight_box_max_y
            and self.is_in_flight_box_height_range(position.z)
        )

    def is_in_flight_box_height_range(self, height: float) -> bool:
        """Whether a height is inside the flight box's, edges included. For a climb, which goes up over the drone's own
        x and y: those may be a little outside the box at the launch point. False for one that isn't finite."""
        return self.flight_box_min_height <= height <= self.flight_box_max_height


@dataclass(frozen=True, slots=True)
class DecisionTuning:
    """The tuning groups a tick decides with, in its tick context. The program hands them to the tick step once, so
    the behavior and every safety rule use the same ones."""

    safety: SafetyTuning
    reading_limits: ReadingLimits
    take_off_and_landing: TakeOffAndLandingTuning
