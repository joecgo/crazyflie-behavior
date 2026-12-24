"""The base class of fault drones, which inject a fault for a test program (ADR-0112)."""

from crazyflie_behavior.drone.interface import DroneInterface
from crazyflie_behavior.flight_state import FlightState
from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.snapshot import Snapshot
from crazyflie_behavior.take_off_and_landing_events import TakeOffAndLandingEvent


class FaultDrone(DroneInterface):
    """Passes every call on to the drone it wraps, unchanged. A subclass overrides only the part it fakes."""

    def __init__(self, drone: DroneInterface) -> None:
        self._drone = drone

    def connect(self) -> None:
        self._drone.connect()

    def disconnect(self) -> None:
        self._drone.disconnect()

    def arm(self) -> None:
        self._drone.arm()

    def disarm(self) -> None:
        self._drone.disarm()

    def take_off(self, height: float) -> None:
        self._drone.take_off(height)

    def land(self) -> None:
        self._drone.land()

    def set_velocity(self, velocity: Vector3, yaw_rate_rad_per_s: float = 0.0) -> None:
        self._drone.set_velocity(velocity, yaw_rate_rad_per_s)

    def move_to(self, position: Vector3, duration: float) -> None:
        self._drone.move_to(position, duration)

    def hover(self) -> None:
        self._drone.hover()

    def emergency_stop(self) -> None:
        self._drone.emergency_stop()

    def reset_estimate(self) -> None:
        self._drone.reset_estimate()

    def chirp(self) -> None:
        self._drone.chirp()

    def play_tone(self, pitch: float) -> None:
        self._drone.play_tone(pitch)

    def silence(self) -> None:
        self._drone.silence()

    def take_snapshot(self, dt: float) -> Snapshot:
        return self._drone.take_snapshot(dt)

    def get_flight_state(self) -> FlightState:
        return self._drone.get_flight_state()

    def update_take_off_and_landing(self, snapshot: Snapshot) -> None:
        self._drone.update_take_off_and_landing(snapshot)

    def drain_events(self) -> tuple[TakeOffAndLandingEvent, ...]:
        return self._drone.drain_events()
