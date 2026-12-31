"""The drone interface: the five functions the tick step senses and commands a drone through (ADR-0008).

Only the tick step uses it. Behaviors ask for commands in their decisions.

Rules every adapter follows:
- `take_snapshot` and `send` never block (ADR-0003). A command starts an action, and what happened shows in later
  snapshots.
- Positions and velocities are in the world frame, SI units (ADR-0004). Yaw is held fixed (ADR-0008).
- Exceptions are for bugs and broken connections, never for normal refusals. After a lost link, `take_snapshot` raises
  `ConnectionError` (ADR-0084). Every tick starts with a snapshot, so `send` needs no check of its own (ADR-0086).
- An adapter decides nothing about the flight. It sends what it's given, and what's safe was judged before (ADR-0130).
"""

from collections.abc import Callable
from dataclasses import dataclass

from crazyflie_behavior.drone_commands import DroneCommand
from crazyflie_behavior.flight_state import FlightState
from crazyflie_behavior.snapshot import Snapshot


@dataclass(frozen=True, slots=True)
class DroneInterface:
    """What every adapter provides: the Crazyflie adapter and the mock adapter. A dataclass of functions, not a base
    class, so a fault drone is the same interface with one function swapped."""

    connect: Callable[[], FlightState]
    """Open the link and start telemetry. May block. Returns the flight state to start from: no flight, or a started one
    if the adapter was built to take over a flight, as only the rescue landing program does (ADR-0038).

    When it returns, every telemetry value has arrived at least once, so the first snapshot has nothing missing
    (ADR-0031). Raises for a drone that is already flying, unless it takes over the flight. Raises `ConnectionError` for
    a link lost while connecting (ADR-0095), and `RuntimeError` if an earlier link is still open, even a lost one: call
    `disconnect` first (ADR-0102)."""

    take_snapshot: Callable[[float], Snapshot]
    """Called once per tick, with the seconds since the previous tick started: return this tick's snapshot, a copy of
    the latest telemetry. It sends no command, but an adapter may do its own upkeep here, such as stopping telemetry it
    no longer needs. The snapshot's time comes from the adapter's clock, read after its values are copied (ADR-0046).
    Raises `ConnectionError` after a lost link (ADR-0084, ADR-0086)."""

    send: Callable[[DroneCommand], None]
    """Start one command and return. A setpoint is a stream: send it on every tick, or the drone stops following it."""

    disconnect: Callable[[FlightState | None], None]
    """Silence the buzzer and close the link. May block. It gets the flight state, or None if `connect` never returned
    one, and never sends anything that stops the motors of a drone whose flight is started.

    If a flight is still started, it sends the last-resort landing and closes only the radio link (ADR-0084). After a
    lost link it closes without landing, raising `ConnectionError` unless a snapshot already did."""

    emergency_stop: Callable[[], None]
    """Cut the motors at once. The drone falls. Critical faults only, and it goes out at any time (ADR-0013)."""
