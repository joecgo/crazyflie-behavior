"""The commands sent to the drone, as frozen values (glossary: Command).

The safety layer works out one for each approved command request, the tick step hands it to the drone interface, and
each adapter sends it. The module is beside the packages because `safety/` and `drone/` both use it, and `drone/` may
not import `safety/`.

`Arm`, `StopMotors`, `ResetEstimate`, `Chirp`, `Tone` and `Silence` are sent as they were asked for, so a behavior's
request and the command are the same value.
"""

from dataclasses import dataclass

from crazyflie_behavior.geometry import Vector3

MIN_TONE_PITCH = 20.0
"""Hertz. The lowest pitch people hear."""
MAX_TONE_PITCH = 20_000.0
"""Hertz. The highest pitch people hear."""


# --- Movement commands ----------------------------------------------------


@dataclass(frozen=True, slots=True)
class LevelSetpoint:
    """A level setpoint. The initial climb streams them up, and the level final descent down."""

    vertical_speed: float
    """Meters per second, up."""


@dataclass(frozen=True, slots=True)
class VelocitySetpoint:
    """A velocity setpoint, streamed in steering mode."""

    velocity: Vector3
    """World frame, meters per second."""
    yaw_rate_rad_per_s: float


@dataclass(frozen=True, slots=True)
class HighLevelMove:
    """A high-level move to a position."""

    position: Vector3
    """World frame, meters."""
    duration: float
    """Seconds."""


@dataclass(frozen=True, slots=True)
class RelativeHighLevelMove:
    """A high-level move by an offset from the high-level commander's own setpoint, or from the drone's position
    estimate after a setpoint stream: a hover, or a climb or landing approach with no position estimate."""

    offset: Vector3
    """World frame, meters."""
    duration: float
    """Seconds."""


@dataclass(frozen=True, slots=True)
class HighLevelDescent:
    """The final descent without a fresh down range distance: one high-level move straight down, at a constant speed."""

    distance: float
    """Meters down."""
    duration: float
    """Seconds."""


type MovementCommand = LevelSetpoint | VelocitySetpoint | HighLevelMove | RelativeHighLevelMove | HighLevelDescent
"""A command that moves the drone. The flight state remembers the latest one."""


# --- The other commands ---------------------------------------------------


@dataclass(frozen=True, slots=True)
class Arm:
    """Enable the motors."""


@dataclass(frozen=True, slots=True)
class StartTakeOff:
    """The first level setpoint of a take-off. A command of its own, so the adapter can log its take-off warnings
    before it and start the take-off block after it."""

    vertical_speed: float
    """Meters per second, up."""


@dataclass(frozen=True, slots=True)
class StopMotors:
    """Stop the motors, which ends the flight."""


@dataclass(frozen=True, slots=True)
class ResetEstimate:
    """An estimate reset, for a clean launch (ADR-0054). It has no command slot."""


@dataclass(frozen=True, slots=True)
class Chirp:
    """One chirp from the buzzer: a short sound that stops by itself (ADR-0053)."""


@dataclass(frozen=True, slots=True)
class Tone:
    """A steady tone from the buzzer at `pitch`, until a silence (ADR-0053)."""

    pitch: float
    """Hertz."""

    def __post_init__(self) -> None:
        # The comparison is false for NaN too.
        if not MIN_TONE_PITCH <= self.pitch <= MAX_TONE_PITCH:
            raise ValueError(f"Tone pitch must be {MIN_TONE_PITCH:g}-{MAX_TONE_PITCH:g} Hz: {self.pitch}")


@dataclass(frozen=True, slots=True)
class Silence:
    """Stop the buzzer (ADR-0053)."""


type DroneCommand = Arm | StartTakeOff | MovementCommand | StopMotors | ResetEstimate | Chirp | Tone | Silence
"""Every command the drone interface sends."""
