"""Command requests and verdicts: how behaviors ask the safety layer to command the drone.

A behavior makes command requests; the safety rules answer each with a verdict
in the same tick (ADR-0128), and the safety layer is the only code that sends
commands (ADR-0008). Behaviors import this module, never the safety layer itself.

The safety layer approves only arm, take off, hover and land (ADR-0030), a
move inside the flight box (ADR-0123), the buzzer requests: chirp, tone and
silence (ADR-0053), and the estimate reset, on the floor (ADR-0054).
TODO: it refuses `SetVelocity` until steering mode has a speed envelope
(backlog #211).
"""

import math
from dataclasses import dataclass
from enum import Enum

from crazyflie_behavior.geometry import Vector3

MIN_TONE_PITCH = 20.0
"""Hertz. The lowest pitch people hear."""
MAX_TONE_PITCH = 20_000.0
"""Hertz. The highest pitch people hear."""


@dataclass(frozen=True, slots=True)
class Arm:
    """Enable the motors."""


@dataclass(frozen=True, slots=True)
class TakeOff:
    """Rise straight up to `height` and hover."""

    height: float
    """Meters."""

    def __post_init__(self) -> None:
        if not (math.isfinite(self.height) and self.height > 0.0):
            raise ValueError(f"Take-off height must be positive: {self.height}")


@dataclass(frozen=True, slots=True)
class Hover:
    """Stop and hold the current position."""


@dataclass(frozen=True, slots=True)
class Land:
    """Descend straight down, then stop the motors."""


@dataclass(frozen=True, slots=True)
class SetVelocity:
    """Steering mode (ADR-0005). TODO: always refused until it has a speed envelope (backlog #211)."""

    velocity: Vector3
    """World frame, meters per second."""


@dataclass(frozen=True, slots=True)
class MoveTo:
    """Move-to mode (ADR-0005, ADR-0123): fly to `position` and hold there. The safety layer sets how long it takes."""

    position: Vector3
    """World frame, meters. Inside the flight box."""
    duration: float | None = None
    """Seconds, for a slower move than the safety layer's own. One that's too short is clamped to the shortest
    allowed, and one that isn't finite is ignored (ADR-0126)."""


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


@dataclass(frozen=True, slots=True)
class ResetEstimate:
    """An estimate reset, for a clean launch (ADR-0054). It has no command slot."""


type MovementRequest = Arm | TakeOff | Hover | Land | SetVelocity | MoveTo
"""The command requests that share the movement slot (ADR-0025)."""

type BuzzerRequest = Chirp | Tone | Silence
"""The command requests that share the buzzer slot (ADR-0025, ADR-0053)."""

type CommandRequest = MovementRequest | BuzzerRequest | ResetEstimate
"""What a behavior can ask the drone to do (glossary: Command request)."""


class SafetyRule(Enum):
    """The safety rules' names (glossary: Safety rule). Each says what's wrong when the rule is broken.

    A recording holds a rule's value from here. So a value never changes, and one that goes out of use is never used
    again (ADR-0131).
    """

    # The safety pre-check. An unusable value is missing, stale or not finite; the message says which.
    UNUSABLE_POSITION_ESTIMATE = "unusable_position_estimate"
    UNUSABLE_DRONE_STATUS = "unusable_drone_status"
    UNUSABLE_DOWN_RANGE = "unusable_down_range"
    UNUSABLE_BATTERY_VOLTAGE = "unusable_battery_voltage"
    UNUSABLE_VELOCITY_UNCERTAINTY = "unusable_velocity_uncertainty"
    LOW_BATTERY = "low_battery"
    CRASHED = "crashed"
    TUMBLED = "tumbled"
    NO_FLOW = "no_flow"

    # Arming, a take-off and an estimate reset.
    NOT_ARMED = "not_armed"
    ALREADY_FLYING = "already_flying"
    BATTERY_BELOW_TAKE_OFF_LIMIT = "battery_below_take_off_limit"
    NO_FLOOR_READING = "no_floor_reading"
    """The down range reads a longer distance than on the floor, or no distance at all."""
    UNUSABLE_VELOCITY_ESTIMATE = "unusable_velocity_estimate"
    ESTIMATE_MOVING = "estimate_moving"
    ESTIMATE_OFF_RESET_POINT = "estimate_off_reset_point"

    # A move.
    NOT_FLYING = "not_flying"
    TAKING_OFF = "taking_off"
    LANDING = "landing"
    OUTSIDE_FLIGHT_BOX = "outside_flight_box"
    TARGET_NOT_FINITE = "target_not_finite"

    # Refusals that come from no rule list.
    FLIGHT_OVER = "flight_over"
    """TODO: nothing refuses with it until behaviors run the landing after a flight end (backlog #216)."""
    STEERING_MODE_UNAVAILABLE = "steering_mode_unavailable"
    """TODO: goes out of use once steering mode has a speed envelope (backlog #211)."""


@dataclass(frozen=True, slots=True)
class BrokenRule:
    """A safety rule that's broken, and why."""

    rule: SafetyRule
    """For code to compare."""
    message: str
    """For a person to read."""


def format_broken_rules(broken_rules: tuple[BrokenRule, ...]) -> str:
    """Every broken rule's message, for a log line."""
    return "; ".join(broken_rule.message for broken_rule in broken_rules)


@dataclass(frozen=True, slots=True)
class Approved:
    """The request may be sent as it was asked."""


@dataclass(frozen=True, slots=True)
class Clamped:
    """The move is approved, with the duration the safety layer gives it."""

    as_sent: MoveTo
    """The move with that duration."""


@dataclass(frozen=True, slots=True)
class Refused:
    """The request isn't sent."""

    broken_rules: tuple[BrokenRule, ...]
    """Every rule the request breaks, each once. Never empty."""

    def __post_init__(self) -> None:
        if not self.broken_rules:
            raise ValueError("A refusal needs a broken rule")


type Verdict = Approved | Clamped | Refused
"""The safety layer's answer to a command request (glossary: Verdict).

Approved or clamped means the safety layer accepted the request, not that the drone did it: what happens shows up in
later snapshots (ADR-0025).
"""


@dataclass(frozen=True, slots=True)
class JudgedRequest:
    """A command request with its verdict (glossary: Judged request)."""

    request: CommandRequest
    verdict: Verdict


@dataclass(frozen=True, slots=True)
class Refusal:
    """A command request the safety layer refused (glossary: Refusal). It lasts one tick."""

    request: CommandRequest
    """The whole request: a refused move to one point says nothing about another."""
    broken_rules: tuple[BrokenRule, ...]
    """Every rule the request breaks. They tell a behavior whether asking for something else can help."""


def format_refusals(refusals: tuple[Refusal, ...]) -> str:
    """Every refused request with its broken rules' messages, for a log line."""
    return "; ".join(
        f"{refusal.request} was refused: {format_broken_rules(refusal.broken_rules)}" for refusal in refusals
    )


@dataclass(frozen=True, slots=True)
class Attempt:
    """One pass of a behavior deciding and the safety rules judging (glossary: Attempt)."""

    judged_requests: tuple[JudgedRequest, ...]
    """In the order they'd be sent: movement, buzzer, estimate reset."""

    @property
    def refusals(self) -> tuple[Refusal, ...]:
        return tuple(
            Refusal(judged.request, judged.verdict.broken_rules)
            for judged in self.judged_requests
            if isinstance(judged.verdict, Refused)
        )
