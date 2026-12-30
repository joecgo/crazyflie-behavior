"""Command requests, and why one is refused: how behaviors ask the safety layer to command the drone.

A behavior makes command requests, and the safety rules answer each one in the same tick (ADR-0128). What an approved
one is sent as is worked out in `approved_commands.py`. Behaviors import this module, never the rules.

A climb and a landing are one request per step. Behaviors ask for them through `take_off` and `land`, in
`behaviors/take_off_and_landing.py`, which pick the step for the tick.

TODO: `SetVelocity` is refused until steering mode has a speed envelope (backlog #211).
"""

import math
from dataclasses import dataclass
from enum import Enum

from crazyflie_behavior.drone_commands import Arm, Chirp, ResetEstimate, Silence, StopMotors, Tone
from crazyflie_behavior.geometry import Vector3

# --- The steps of a climb -------------------------------------------------


@dataclass(frozen=True, slots=True)
class TakeOff:
    """Leave the floor: start the initial climb of a take-off to `height`."""

    height: float
    """Meters."""

    def __post_init__(self) -> None:
        if not (math.isfinite(self.height) and self.height > 0.0):
            raise ValueError(f"Take-off height must be positive: {self.height}")


@dataclass(frozen=True, slots=True)
class ClimbLevel:
    """Go on with the initial climb: up, level, through the bad-flow zone."""


@dataclass(frozen=True, slots=True)
class ClimbTo:
    """Climb from the end of the initial climb to the take-off height, and hover there."""

    height: float
    """Meters."""


# --- The steps of a landing -----------------------------------------------


@dataclass(frozen=True, slots=True)
class HoverBeforeLanding:
    """Start a landing with a short hover, to stop a move first."""


@dataclass(frozen=True, slots=True)
class ApproachFloor:
    """Move straight down to where the final descent starts."""


@dataclass(frozen=True, slots=True)
class DescendLevel:
    """Go down level through the bad-flow zone, with a fresh down range distance."""


@dataclass(frozen=True, slots=True)
class DescendBlind:
    """Go down with one high-level move, without a fresh down range distance."""


# --- The rest -------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Hover:
    """Stop and hold the current position."""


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


type ClimbRequest = TakeOff | ClimbLevel | ClimbTo
"""One step of a climb."""

type LandingRequest = HoverBeforeLanding | ApproachFloor | DescendLevel | DescendBlind | StopMotors
"""One step of a landing. After a flight end, only these are approved."""

type MovementRequest = Arm | ClimbRequest | LandingRequest | Hover | SetVelocity | MoveTo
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

    # A climb's and a landing's steps.
    NOT_IN_INITIAL_CLIMB = "not_in_initial_climb"
    CLIMB_OVER = "climb_over"
    """The initial climb has a phase end reason, so it doesn't go on."""
    CLIMB_NOT_DONE = "climb_not_done"
    """The initial climb hasn't reached the final descent height with flow."""
    IN_INITIAL_CLIMB = "in_initial_climb"
    ALREADY_DESCENDING = "already_descending"
    """A second blind descent would start its time limit over."""
    TOUCHDOWN_NOT_CONFIRMED = "touchdown_not_confirmed"
    """Neither the down range nor the final descent's time limit says the drone is on the floor."""

    # A hover, a move and the steps of a landing.
    NOT_FLYING = "not_flying"
    TAKING_OFF = "taking_off"
    LANDING = "landing"
    OUTSIDE_FLIGHT_BOX = "outside_flight_box"
    TARGET_NOT_FINITE = "target_not_finite"

    # Refusals that come from no rule list.
    FLIGHT_OVER = "flight_over"
    """After the flight end, only a step of a landing is approved."""
    STEERING_MODE_UNAVAILABLE = "steering_mode_unavailable"
    """TODO: goes out of use once steering mode has a speed envelope (backlog #211)."""


class FlightEndReason(Enum):
    """Why this run's flight is over (ADR-0083). Each value ends the sentence "The flight is over: ..."."""

    PRE_CHECK_FAILED = "the safety pre-check failed"
    STOP_REQUEST = "a stop request"
    BEHAVIOR_DONE_IN_FLIGHT = "the behavior was done while the drone was possibly flying"
    NO_COMMAND = "the behavior sent no command in a phase that needs one"
    ERROR = "an error ended the tick loop"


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
class Refused:
    """The request isn't sent."""

    broken_rules: tuple[BrokenRule, ...]
    """Every rule the request breaks, each once. Never empty."""

    def __post_init__(self) -> None:
        if not self.broken_rules:
            raise ValueError("A refusal needs a broken rule")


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
