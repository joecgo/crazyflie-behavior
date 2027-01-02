"""The telemetry buffer: latest telemetry, written in the background (ADR-0007).

Adapters write here from whatever thread their data arrives on, and
`make_snapshot()` copies it out for each tick. It's read no other way, apart from
`connect()`'s check that every value has arrived (ADR-0104). A single lock
guards both sides. It's the only lock in the data path, so behaviors never
need one.

Every adapter uses this same class (ADR-0008), so the locking is written and
tested once.
"""

import threading
from collections.abc import Mapping
from dataclasses import dataclass, replace

from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.snapshot import (
    DroneStatus,
    RangeDirection,
    RangeReading,
    RangeReadings,
    Snapshot,
    Stamped,
)
from crazyflie_behavior.timing.clock import Clock


@dataclass(frozen=True, slots=True)
class _LatestTelemetry:
    """The latest value of each telemetry variable, and None for one that hasn't arrived."""

    position_estimate: Stamped[Vector3] | None
    velocity_estimate: Stamped[Vector3] | None
    velocity_uncertainty: Stamped[float] | None
    range_readings: RangeReadings
    battery_voltage: Stamped[float] | None
    drone_status: Stamped[DroneStatus] | None


_NOTHING_ARRIVED = _LatestTelemetry(
    position_estimate=None,
    velocity_estimate=None,
    velocity_uncertainty=None,
    range_readings=RangeReadings(front=None, back=None, left=None, right=None, up=None, down=None),
    battery_voltage=None,
    drone_status=None,
)


class TelemetryBuffer:
    """Thread-safe store of the latest value of each telemetry variable.

    It holds one frozen value. Each write swaps it for the next one under the lock, so a reader never sees half of a
    write.
    """

    # Quoted because in Python 3.12 threading.Lock is a factory function at
    # run time, so `threading.Lock | None` only works as a type-checker hint.
    def __init__(self, clock: Clock, *, lock: "threading.Lock | None" = None) -> None:
        """`lock` lets a test hold the buffer's lock; adapters leave it out."""
        self._clock = clock
        self._lock = lock if lock is not None else threading.Lock()
        self._latest = _NOTHING_ARRIVED

    # --- Writers: called by adapters, from any thread -------------------------

    def write_position_estimate(self, position: Vector3, drone_time: float | None) -> None:
        stamped = Stamped(position, self._clock.now(), drone_time)
        with self._lock:
            self._latest = replace(self._latest, position_estimate=stamped)

    def write_velocity_estimate(self, velocity: Vector3, drone_time: float | None) -> None:
        stamped = Stamped(velocity, self._clock.now(), drone_time)
        with self._lock:
            self._latest = replace(self._latest, velocity_estimate=stamped)

    def write_velocity_uncertainty(self, uncertainty: float, drone_time: float | None) -> None:
        stamped = Stamped(uncertainty, self._clock.now(), drone_time)
        with self._lock:
            self._latest = replace(self._latest, velocity_uncertainty=stamped)

    def write_range_readings(
        self,
        range_readings: Mapping[RangeDirection, RangeReading],
        drone_time: float | None,
    ) -> None:
        """Write readings that arrived together. They always appear together.

        A snapshot never mixes some directions from one sample with others
        from the previous sample (a torn read).
        """
        arrival_time = self._clock.now()
        # `RangeReadings` names its fields by the directions' values.
        stamped = {
            direction.value: Stamped(reading, arrival_time, drone_time) for direction, reading in range_readings.items()
        }
        with self._lock:
            self._latest = replace(self._latest, range_readings=replace(self._latest.range_readings, **stamped))

    def write_battery_voltage(self, voltage: float, drone_time: float | None) -> None:
        stamped = Stamped(voltage, self._clock.now(), drone_time)
        with self._lock:
            self._latest = replace(self._latest, battery_voltage=stamped)

    def write_drone_status(self, status: DroneStatus, drone_time: float | None) -> None:
        stamped = Stamped(status, self._clock.now(), drone_time)
        with self._lock:
            self._latest = replace(self._latest, drone_status=stamped)

    def write_estimates_and_status(
        self,
        position: Vector3,
        velocity: Vector3,
        status: DroneStatus,
        drone_time: float | None,
    ) -> None:
        """Write a position estimate, velocity estimate and drone status that arrived
        together. They always appear together, like `write_range_readings`."""
        arrival_time = self._clock.now()
        with self._lock:
            self._latest = replace(
                self._latest,
                position_estimate=Stamped(position, arrival_time, drone_time),
                velocity_estimate=Stamped(velocity, arrival_time, drone_time),
                drone_status=Stamped(status, arrival_time, drone_time),
            )

    def clear(self) -> None:
        """Drop every value, as if none had arrived yet. `connect()` does this after its estimate reset, so nothing from
        before the reset is used (ADR-0038)."""
        with self._lock:
            self._latest = _NOTHING_ARRIVED

    # --- Readers: the adapters' take_snapshot() and connect() (ADR-0104) --------

    def find_missing_values(self) -> list[str]:
        """The telemetry values that haven't arrived yet, by name (ADR-0031).

        A value counts as arrived once it has been written, even as an invalid
        range reading.
        """
        with self._lock:
            latest = self._latest
        values: dict[str, object | None] = {
            "position estimate": latest.position_estimate,
            "velocity estimate": latest.velocity_estimate,
            "velocity uncertainty": latest.velocity_uncertainty,
            "battery voltage": latest.battery_voltage,
            "drone status": latest.drone_status,
        }
        for direction in RangeDirection:
            values[f"{direction.value} range"] = getattr(latest.range_readings, direction.value)
        return [name for name, value in values.items() if value is None]

    def make_snapshot(self, dt: float) -> Snapshot:
        """This tick's read-only snapshot of every value (ADR-0007).

        The snapshot's time is read after its values, still under the lock
        (ADR-0046): every value was stamped before it was stored, so none is
        newer than the snapshot.
        """
        with self._lock:
            latest = self._latest
            time = self._clock.now()

        return Snapshot(
            time=time,
            dt=dt,
            position_estimate=latest.position_estimate,
            velocity_estimate=latest.velocity_estimate,
            velocity_uncertainty=latest.velocity_uncertainty,
            range_readings=latest.range_readings,
            battery_voltage=latest.battery_voltage,
            drone_status=latest.drone_status,
        )
