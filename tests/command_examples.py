"""One example of every command request and every command, for tests that need a case for each type."""

import math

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
    ApproachFloor,
    ClimbLevel,
    ClimbTo,
    CommandRequest,
    DescendBlind,
    DescendLevel,
    Hover,
    HoverBeforeLanding,
    MoveTo,
    SetVelocity,
    TakeOff,
)

_REQUESTS: tuple[CommandRequest, ...] = (
    Arm(),
    TakeOff(0.5),
    ClimbLevel(),
    ClimbTo(0.5),
    HoverBeforeLanding(),
    ApproachFloor(),
    DescendLevel(),
    DescendBlind(),
    StopMotors(),
    Hover(),
    SetVelocity(Vector3(0.1, 0.2, 0.3)),
    MoveTo(Vector3(1.0, 0.5, 0.75), duration=6.0),
    Chirp(),
    Tone(523.25),
    Silence(),
    ResetEstimate(),
)
REQUEST_EXAMPLES: dict[type, CommandRequest] = {type(request): request for request in _REQUESTS}
"""By type: look one up with a case from `one_case_per_class_in(CommandRequest)`."""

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
