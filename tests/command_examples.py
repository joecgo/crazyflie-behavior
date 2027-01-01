"""One example of every command request and every command, for tests that need a case for each type."""

import math

from crazyflie_behavior.behaviors.take_off import Climbing, TakeOffFailed, get_climb_progress, make_take_off_request
from crazyflie_behavior.drone_commands import (
    Arm,
    Chirp,
    DroneCommand,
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
from crazyflie_behavior.safety.requests import (
    ApproachFloorRequest,
    ArmRequest,
    ChirpRequest,
    ClimbLevelRequest,
    ClimbRequest,
    ClimbSteadyRequest,
    ClimbToRequest,
    CommandRequest,
    DescendBlindRequest,
    DescendLevelRequest,
    HoverRequest,
    MoveToRequest,
    ResetEstimateRequest,
    SetVelocityRequest,
    SilenceRequest,
    StopMotorsRequest,
    TakeOffRequest,
    ToneRequest,
)
from crazyflie_behavior.safety.tick_context import TickContext


def make_take_off(height: float) -> TakeOffRequest:
    """At the default initial climb speed."""
    return TakeOffRequest(height, StartTakeOff(0.4))


def make_climb_steady(height: float) -> ClimbSteadyRequest:
    """At the default speed."""
    return ClimbSteadyRequest(height, VelocitySetpoint(Vector3(0.0, 0.0, 0.4), yaw_rate_rad_per_s=0.0))


def make_climb_to(height: float, start: Vector3 = Vector3.ZERO) -> ClimbToRequest:  # frozen
    """The climb's last move, over `start`."""
    return ClimbToRequest(HighLevelMove(Vector3(start.x, start.y, height), duration=0.0))


STILL = RelativeHighLevelMove(Vector3.ZERO, duration=1.0)
CLIMB_LEVEL = ClimbLevelRequest(LevelSetpoint(0.4))
APPROACH_FLOOR = ApproachFloorRequest(VelocitySetpoint(Vector3(0.0, 0.0, -0.3), yaw_rate_rad_per_s=0.0))
DESCEND_LEVEL = DescendLevelRequest(LevelSetpoint(-0.3))
DESCEND_BLIND = DescendBlindRequest(HighLevelDescent(distance=3.0, duration=10.0))
HOVER = HoverRequest(STILL)

_REQUESTS: tuple[CommandRequest, ...] = (
    ArmRequest(),
    make_take_off(0.5),
    CLIMB_LEVEL,
    make_climb_steady(1.0),
    make_climb_to(0.5),
    APPROACH_FLOOR,
    DESCEND_LEVEL,
    DESCEND_BLIND,
    StopMotorsRequest(),
    HOVER,
    SetVelocityRequest(Vector3(0.1, 0.2, 0.3)),
    MoveToRequest(Vector3(1.0, 0.5, 0.75), duration=6.0),
    ChirpRequest(),
    ToneRequest(Tone(523.25)),
    SilenceRequest(),
    ResetEstimateRequest(),
)
REQUEST_EXAMPLES: dict[type, CommandRequest] = {type(request): request for request in _REQUESTS}
"""By type: look one up with a case from `one_case_per_class_in(CommandRequest)`. With the default tuning, each one's
numbers pass their rules in any test's snapshot with the drone at (0, 0, 0.5)."""

_COMMANDS: tuple[DroneCommand, ...] = (
    Arm(),
    StartTakeOff(0.4),
    LevelSetpoint(-0.3),
    VelocitySetpoint(Vector3(0.1, 0.2, 0.3), yaw_rate_rad_per_s=math.pi),
    HighLevelMove(Vector3(1.0, 0.5, 0.75), duration=6.0),
    RelativeHighLevelMove(Vector3(0.0, 0.0, -0.25), duration=1.5),
    HighLevelDescent(distance=1.5, duration=5.0),
    StopMotors(),
    ResetEstimate(),
    Chirp(),
    Tone(523.25),
    Silence(),
)
COMMAND_EXAMPLES: dict[type, DroneCommand] = {type(command): command for command in _COMMANDS}
"""By type: look one up with a case from `one_case_per_class_in(DroneCommand)`."""


def make_take_off_step(tick: TickContext, height: float) -> ClimbRequest | None:
    """What a take-off to `height` asks for on this tick, from the floor on, for a test's own behavior."""
    if tick.flight_state.flight_started_at is None:
        return make_take_off_request(tick, height)
    progress = get_climb_progress(tick, height, height_tolerance=0.0)
    assert not isinstance(progress, TakeOffFailed), progress.message
    return progress.request if isinstance(progress, Climbing) else None
