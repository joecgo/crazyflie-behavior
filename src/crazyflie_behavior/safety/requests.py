"""Command requests, and why one is refused: how behaviors ask the safety layer to command the drone.

A behavior makes command requests, and the safety rules answer each one in the same tick (ADR-0128). Behaviors import
this module, never the rules.

A request asks, and the command it holds is what's sent once it's approved. `MoveToRequest` is the exception: the safety
layer makes its command, with the behavior's duration or the shortest one allowed (ADR-0126).

A climb and a landing are one request per step. Its type says which step, so the rules know what its command may do.
Behaviors ask for them through `make_take_off_request` and `get_climb_progress` in `behaviors/take_off.py`, and
`get_next_landing_request` in `behaviors/landing.py`, which pick the step for the tick and make its command.

TODO: `SetVelocityRequest` is refused until steering mode has a speed envelope (backlog #211).
"""

import math
from dataclasses import dataclass, field
from enum import Enum

from crazyflie_behavior.drone_commands import (
    Arm,
    Chirp,
    HighLevelDescent,
    HighLevelMove,
    LevelSetpoint,
    RelativeHighLevelMove,
    ResetEstimate,
    Silence,
    StartTakeOff,
    StopMotors,
    Tone,
    VelocitySetpoint,
)
from crazyflie_behavior.geometry import Vector3

# --- The steps of a climb -------------------------------------------------


@dataclass(frozen=True, slots=True)
class TakeOffRequest:
    """Leave the floor: start the initial climb of a take-off to `height`."""

    height: float
    """Meters: where the whole take-off goes, so one that's too high is refused on the floor."""
    command: StartTakeOff

    def __post_init__(self) -> None:
        if not (math.isfinite(self.height) and self.height > 0.0):
            raise ValueError(f"Take-off height must be positive: {self.height}")


@dataclass(frozen=True, slots=True)
class ClimbLevelRequest:
    """Go on with the initial climb: up, level, through the bad-flow zone."""

    command: LevelSetpoint


@dataclass(frozen=True, slots=True)
class ClimbSteadyRequest:
    """Climb straight up at a steady speed, from the end of the initial climb to just below `height`. Asked for again on
    every tick until then."""

    height: float
    """Meters: the take-off height."""
    command: VelocitySetpoint


@dataclass(frozen=True, slots=True)
class ClimbToRequest:
    """End the climb: brake over the last bit to the take-off height, and hover there."""

    command: HighLevelMove
    """Its duration is 0. Straight up or down to the take-off height."""


# --- The steps of a landing -----------------------------------------------


@dataclass(frozen=True, slots=True)
class ApproachFloorRequest:
    """Go straight down at a steady speed, to where the final descent starts. Asked for again on every tick until
    then."""

    command: VelocitySetpoint


@dataclass(frozen=True, slots=True)
class DescendLevelRequest:
    """Go down level through the bad-flow zone, for when there's a fresh down range distance at the start. It goes on if
    that's lost."""

    command: LevelSetpoint


@dataclass(frozen=True, slots=True)
class DescendBlindRequest:
    """Go down with one high-level move, without a fresh down range distance."""

    command: HighLevelDescent


@dataclass(frozen=True, slots=True)
class StopMotorsRequest:
    """Stop the motors, which ends the flight."""

    command: StopMotors = field(default_factory=StopMotors)


# --- The rest -------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class HoverRequest:
    """Stop and hold the current position."""

    command: RelativeHighLevelMove
    """By no distance, so it holds where it is."""


@dataclass(frozen=True, slots=True)
class SetVelocityRequest:
    """Steering mode (ADR-0005). TODO: always refused until it has a speed envelope (backlog #211)."""

    velocity: Vector3
    """World frame, meters per second."""


@dataclass(frozen=True, slots=True)
class MoveToRequest:
    """Move-to mode (ADR-0005, ADR-0123): fly to `position` and hold there. The safety layer sets how long it takes."""

    position: Vector3
    """World frame, meters. Inside the flight box."""
    duration: float | None = None
    """Seconds, for a slower move than the safety layer's own. One that's too short is clamped to the shortest
    allowed, and one that isn't finite is ignored (ADR-0126)."""


@dataclass(frozen=True, slots=True)
class ArmRequest:
    """Enable the motors."""

    command: Arm = field(default_factory=Arm)


@dataclass(frozen=True, slots=True)
class ResetEstimateRequest:
    """An estimate reset, before a launch (ADR-0054)."""

    command: ResetEstimate = field(default_factory=ResetEstimate)


@dataclass(frozen=True, slots=True)
class ChirpRequest:
    """One chirp from the buzzer (ADR-0053)."""

    command: Chirp = field(default_factory=Chirp)


@dataclass(frozen=True, slots=True)
class ToneRequest:
    """A steady tone from the buzzer, until a silence (ADR-0053)."""

    command: Tone


@dataclass(frozen=True, slots=True)
class SilenceRequest:
    """Stop the buzzer (ADR-0053)."""

    command: Silence = field(default_factory=Silence)


# Without the `type` keyword down to MovementRequest, so `isinstance` takes them.
ClimbRequest = TakeOffRequest | ClimbLevelRequest | ClimbSteadyRequest | ClimbToRequest
"""One step of a climb."""

LandingRequest = ApproachFloorRequest | DescendLevelRequest | DescendBlindRequest | StopMotorsRequest
"""One step of a landing, or the motor stop that ends it. After a flight end, only these are approved."""

FlightRequest = ClimbRequest | LandingRequest | HoverRequest | SetVelocityRequest | MoveToRequest
"""The command requests that control the drone in flight (glossary: Flight request)."""

MovementRequest = ArmRequest | FlightRequest
"""The command requests that share the movement slot (ADR-0025)."""

type BuzzerRequest = ChirpRequest | ToneRequest | SilenceRequest
"""The command requests that share the buzzer slot (ADR-0025, ADR-0053)."""

type CommandRequest = MovementRequest | BuzzerRequest | ResetEstimateRequest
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
    NOT_TAKING_OFF = "not_taking_off"
    CLIMB_OVER = "climb_over"
    """The initial climb or the steady climb has a phase end reason, so it doesn't go on."""
    CLIMB_NOT_DONE = "climb_not_done"
    """The initial climb hasn't reached the final descent height with flow."""
    IN_INITIAL_CLIMB = "in_initial_climb"
    APPROACH_OVER = "approach_over"
    """The landing approach has a phase end reason, or would have one if it started now."""
    ALREADY_DESCENDING = "already_descending"
    """A second blind descent would start its time limit over, and a landing approach would leave the final descent."""
    DESCENT_OVER = "descent_over"
    """The final descent has a phase end reason, so the motors stop next."""
    TOUCHDOWN_NOT_CONFIRMED = "touchdown_not_confirmed"
    """Neither the down range nor the final descent's time limit says the drone is on the floor."""

    # The command in a hover or in a climb's or a landing's step.
    WRONG_CLIMB_SPEED = "wrong_climb_speed"
    WRONG_DESCENT_SPEED = "wrong_descent_speed"
    """The final descent's time limit depends on its speed, so a slower one could stop the motors in the air."""
    BLIND_DESCENT_TOO_SHORT = "blind_descent_too_short"
    """It would end before the final descent's time limit."""
    WRONG_VELOCITY = "wrong_velocity"
    """The steady climb's or the landing approach's setpoint goes sideways, at another speed, or turns."""
    MOVES_SIDEWAYS = "moves_sideways"
    MOVE_TOO_FAST = "move_too_fast"
    """The climb's last move has a duration, or goes further than `climb_braking_distance`."""
    NOT_A_HOVER = "not_a_hover"

    # A hover, a move and the steps of a landing.
    NOT_FLYING = "not_flying"
    TAKING_OFF = "taking_off"
    LANDING = "landing"
    OUTSIDE_FLIGHT_BOX = "outside_flight_box"
    TARGET_NOT_FINITE = "target_not_finite"

    # A request after the flight end, which `judge` checks beside the request's own rules.
    FLIGHT_OVER = "flight_over"
    """After the flight end, only a landing's steps and the motor stop are approved."""

    # Steering mode.
    STEERING_MODE_UNAVAILABLE = "steering_mode_unavailable"
    """TODO: goes out of use once steering mode has a speed envelope (backlog #211)."""


class FlightEndReason(Enum):
    """Why this run's flight is over (ADR-0083). Each value ends the sentence "The flight is over: ..."."""

    PRE_CHECK_FAILED = "the safety pre-check failed"
    STOP_REQUEST = "a stop request"
    BEHAVIOR_DONE_IN_FLIGHT = "the behavior was done with its flight still started"
    NO_COMMAND = "the behavior made no flight request in a phase that needs one"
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
