"""A recording's format: each record type to and from JSON, and reading a recording back (ADR-0034, ADR-0087).

A recording is a header line, one line per tick and a last line. Each line's JSON keys are its record's field
names, plus `kind`, which says which line it is. A command, a flight phase, a command request or a verdict also has
`type`, which says which one it is. A float that isn't finite is the string "nan", "inf" or
"-inf", never null, which means missing (ADR-0087). The file holds standard JSON only.
"""

import gzip
import json
import math
import zlib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import cast

from crazyflie_behavior.drone_commands import (
    Arm,
    Chirp,
    DroneCommand,
    HighLevelDescent,
    HighLevelMove,
    LevelSetpoint,
    MovementCommand,
    PlainCommand,
    RelativeHighLevelMove,
    ResetEstimate,
    Silence,
    StartTakeOff,
    StopMotors,
    Tone,
    VelocitySetpoint,
)
from crazyflie_behavior.flight_state import (
    Cruise,
    FinalDescent,
    FlightPhase,
    FlightState,
    InitialClimb,
    LandingApproach,
    PhaseEndReason,
    SentMovement,
    SteadyClimb,
)
from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.safety.requests import (
    ApproachFloorRequest,
    ArmRequest,
    ChirpRequest,
    ClimbLevelRequest,
    ClimbSteadyRequest,
    ClimbToRequest,
    CommandRequest,
    DescendBlindRequest,
    DescendLevelRequest,
    FlightEndReason,
    HoverRequest,
    MoveToRequest,
    ResetEstimateRequest,
    SetVelocityRequest,
    SilenceRequest,
    StopMotorsRequest,
    TakeOffRequest,
    ToneRequest,
)
from crazyflie_behavior.snapshot import DroneStatus, RangeReading, RangeReadings, RangeStatus, Snapshot, Stamped

FORMAT_VERSION = 13
"""Every change to the format bumps it (ADR-0034). The reader refuses any other version."""

type Json = bool | int | float | str | list[Json] | dict[str, Json] | None
"""A value `json` writes and reads back as it was. Its floats are finite: `encode_float` turns the rest into strings."""

_NAN = "nan"
_INFINITY = "inf"
_MINUS_INFINITY = "-inf"
_NON_FINITE_FLOATS = {_NAN: math.nan, _INFINITY: math.inf, _MINUS_INFINITY: -math.inf}

_FLIGHT_END_REASONS = {
    FlightEndReason.PRE_CHECK_FAILED: "pre_check_failed",
    FlightEndReason.STOP_REQUEST: "stop_request",
    FlightEndReason.BEHAVIOR_DONE_IN_FLIGHT: "behavior_done_in_flight",
    FlightEndReason.NO_COMMAND: "no_command",
    FlightEndReason.ERROR: "error",
}
"""Each flight end reason's name in a recording. These names are part of the format, so changing one needs a new format
version. The enum member's own string is only a sentence for the log, so its wording can change at any time."""

_PHASE_END_REASONS = {
    PhaseEndReason.CLIMB_DONE: "climb_done",
    PhaseEndReason.CLIMB_TIME_LIMIT_UP: "climb_time_limit_up",
    PhaseEndReason.CLIMB_WITHOUT_FLOW: "climb_without_flow",
    PhaseEndReason.CLIMB_STALE_VELOCITY_UNCERTAINTY: "climb_stale_velocity_uncertainty",
    PhaseEndReason.STEADY_CLIMB_DONE: "steady_climb_done",
    PhaseEndReason.STEADY_CLIMB_BACKUP_TIME_UP: "steady_climb_backup_time_up",
    PhaseEndReason.APPROACH_DONE: "approach_done",
    PhaseEndReason.APPROACH_WITHOUT_DOWN_RANGE_DISTANCE: "approach_without_down_range_distance",
    PhaseEndReason.APPROACH_BACKUP_TIME_UP: "approach_backup_time_up",
    PhaseEndReason.APPROACH_WITHOUT_FLOW: "approach_without_flow",
    PhaseEndReason.TOUCHDOWN_CONFIRMED: "touchdown_confirmed",
    PhaseEndReason.DESCENT_TIME_LIMIT_UP: "descent_time_limit_up",
}
"""Each phase end reason's name in a recording, part of the format as the flight end reasons' are."""


@dataclass(frozen=True, slots=True)
class CodeVersion:
    """Which code ran: its git commit, and whether the files matched it (ADR-0088)."""

    commit: str | None
    """None when git couldn't tell."""
    is_tree_clean: bool | None
    """False when any file differs from the commit, untracked files included. None when git couldn't tell."""


@dataclass(frozen=True, slots=True)
class TuningGroupRecord:
    """One group of tuning values, as a run logs and records them (ADR-0115)."""

    name: str
    """Such as "safety"."""
    values: tuple[tuple[str, float | int], ...]
    """Each value's name and value, in order, such as ("low_battery_voltage", 3.2)."""


@dataclass(frozen=True, slots=True)
class RecordingHeader:
    """A recording's first line (ADR-0034, ADR-0088)."""

    format_version: int
    code_version: CodeVersion
    program: str
    adapter: str
    """The adapter the run used: "crazyflie" or "mock"."""
    arguments: tuple[str, ...]
    """The program's command-line arguments, as given. With a clean tree, the commit and these decide every setting."""
    tuning: tuple[TuningGroupRecord, ...]
    """The run's tuning values: the shared tuning groups, then its program's own (ADR-0115)."""
    converted_from: str | None
    """What the recording was converted from, such as "format version 3", or None for one written during its run. What
    its old format didn't have is null: the flight state, the phase end reasons, the failsafe landing and each
    approved request's command."""


@dataclass(frozen=True, slots=True)
class RecordedBrokenRule:
    """A broken safety rule. Its name is plain text, so a recording that names a rule this code doesn't know still
    reads back (ADR-0131)."""

    rule: str
    """Such as "low_battery"."""
    message: str


@dataclass(frozen=True, slots=True)
class RecordedRefused:
    """A refused verdict."""

    broken_rules: tuple[RecordedBrokenRule, ...]


@dataclass(frozen=True, slots=True)
class RecordedApproved:
    """An approved verdict."""

    command: DroneCommand | None
    """What the request is sent as, if its attempt is the one that's sent: its own command, or for a move, the one the
    safety layer made. None in a converted recording, whose format didn't have it."""


type RecordedVerdict = RecordedApproved | RecordedRefused


@dataclass(frozen=True, slots=True)
class RecordedTakeOff:
    """A `whole_take_off` request, in converted recordings only. Until format version 10 it was one request for a whole
    take-off, which the adapter then ran by itself."""

    height: float
    """Meters."""


@dataclass(frozen=True, slots=True)
class RecordedLand:
    """A `land` request, in converted recordings only. Like `RecordedTakeOff`, one request for a whole landing."""


type RecordedRequest = CommandRequest | RecordedTakeOff | RecordedLand


@dataclass(frozen=True, slots=True)
class RecordedJudgedRequest:
    """A command request as it was asked for, and the verdict on it."""

    request: RecordedRequest
    verdict: RecordedVerdict


type RecordedAttempt = tuple[RecordedJudgedRequest, ...]
"""One attempt's judged requests (glossary: Attempt). Empty when the behavior asked for nothing."""


@dataclass(frozen=True, slots=True)
class RecordedTick:
    """One tick's line: the snapshot, the flight state, what was decided from them, and the timing."""

    tick_number: int
    """Counted from 0, as in the log file's tick lines."""
    snapshot: Snapshot | None
    """None when the tick step raised before it had a snapshot."""
    flight_state: FlightState | None
    """With this snapshot added, but without anything this tick sent. None when there's no snapshot, and in a converted
    recording."""
    phase_end_reason: PhaseEndReason | None
    """Why the flight phase under way was over, or None while it went on."""
    attempts: tuple[RecordedAttempt, ...]
    """Every attempt, in order. Empty when the behavior didn't run, or raised before its first attempt was judged. Only
    the last one's requests were sent, and none if one of them was refused."""
    failsafe_landing: RecordedJudgedRequest | None
    """The failsafe landing's request, once the flight was over. It took the place of the last attempt's movement
    (ADR-0133). None when it asked for nothing."""
    pre_check_failures: tuple[RecordedBrokenRule, ...]
    """Why the safety pre-check failed, on the tick it failed."""
    flight_end_reason: FlightEndReason | None
    """Only on the tick the flight end was set."""
    lateness: float
    work_time: float


@dataclass(frozen=True, slots=True)
class RecordedError:
    """The error that ended a run."""

    type_name: str
    """Its class, such as ConnectionError for a lost link (ADR-0084)."""
    message: str


@dataclass(frozen=True, slots=True)
class LastLine:
    """A recording's last line: how the run ended (ADR-0087)."""

    error: RecordedError | None
    """None when the run ended normally."""


@dataclass(frozen=True, slots=True)
class Recording:
    """A recording, read back (glossary: Recording)."""

    header: RecordingHeader
    ticks: tuple[RecordedTick, ...]
    last_line: LastLine | None
    """None when the file has no last line, as after a crash."""


# --- Values ------------------------------------------------------------------------------


def encode_float(value: float) -> Json:
    """A float, or "nan", "inf" or "-inf" for one that isn't finite (ADR-0087)."""
    if math.isnan(value):
        return _NAN
    if math.isinf(value):
        return _INFINITY if value > 0.0 else _MINUS_INFINITY
    return value


def decode_float(value: object) -> float:
    if isinstance(value, bool):
        raise ValueError(f"Not a float: {value!r}")
    if isinstance(value, int | float):
        return float(value)
    if isinstance(value, str) and value in _NON_FINITE_FLOATS:
        return _NON_FINITE_FLOATS[value]
    raise ValueError(f"Not a float: {value!r}")


def _encode_optional_float(value: float | None) -> Json:
    return None if value is None else encode_float(value)


def _decode_optional_float(value: object) -> float | None:
    return None if value is None else decode_float(value)


def _decode_bool(value: object) -> bool:
    if not isinstance(value, bool):
        raise ValueError(f"Not a bool: {value!r}")
    return value


def _decode_int(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"Not an integer: {value!r}")
    return value


def _decode_str(value: object) -> str:
    if not isinstance(value, str):
        raise ValueError(f"Not a string: {value!r}")
    return value


def _decode_list(value: object) -> list[object]:
    if not isinstance(value, list):
        raise ValueError(f"Not a list: {value!r}")
    return cast(list[object], value)


def _get_object(value: object) -> dict[str, object]:
    if not isinstance(value, dict):
        raise ValueError(f"Not a JSON object: {value!r}")
    return cast(dict[str, object], value)


def _get_fields(value: object, *names: str) -> dict[str, object]:
    """A JSON object's fields, which must be exactly `names`: a missing or unknown one is an error."""
    fields = _get_object(value)
    if set(fields) != set(names):
        raise ValueError(f"Expected the fields {sorted(names)}, got {sorted(fields)}")
    return fields


def encode_vector3(vector: Vector3) -> dict[str, Json]:
    return {"x": encode_float(vector.x), "y": encode_float(vector.y), "z": encode_float(vector.z)}


def decode_vector3(value: object) -> Vector3:
    fields = _get_fields(value, "x", "y", "z")
    return Vector3(decode_float(fields["x"]), decode_float(fields["y"]), decode_float(fields["z"]))


# --- The snapshot ------------------------------------------------------------------------


def _encode_stamped[T](stamped: Stamped[T] | None, encode_value: Callable[[T], Json]) -> Json:
    if stamped is None:
        return None
    return {
        "value": encode_value(stamped.value),
        "arrival_time": encode_float(stamped.arrival_time),
        "drone_time": _encode_optional_float(stamped.drone_time),
    }


def _decode_stamped[T](value: object, decode_value: Callable[[object], T]) -> Stamped[T] | None:
    if value is None:
        return None
    fields = _get_fields(value, "value", "arrival_time", "drone_time")
    return Stamped(
        decode_value(fields["value"]),
        decode_float(fields["arrival_time"]),
        _decode_optional_float(fields["drone_time"]),
    )


def _encode_range_reading(reading: RangeReading) -> Json:
    return {"status": reading.status.value, "distance": _encode_optional_float(reading.distance)}


def _decode_range_reading(value: object) -> RangeReading:
    fields = _get_fields(value, "status", "distance")
    return RangeReading(RangeStatus(_decode_str(fields["status"])), _decode_optional_float(fields["distance"]))


def _encode_range_readings(readings: RangeReadings) -> Json:
    return {
        "front": _encode_stamped(readings.front, _encode_range_reading),
        "back": _encode_stamped(readings.back, _encode_range_reading),
        "left": _encode_stamped(readings.left, _encode_range_reading),
        "right": _encode_stamped(readings.right, _encode_range_reading),
        "up": _encode_stamped(readings.up, _encode_range_reading),
        "down": _encode_stamped(readings.down, _encode_range_reading),
    }


def _decode_range_readings(value: object) -> RangeReadings:
    fields = _get_fields(value, "front", "back", "left", "right", "up", "down")
    return RangeReadings(
        front=_decode_stamped(fields["front"], _decode_range_reading),
        back=_decode_stamped(fields["back"], _decode_range_reading),
        left=_decode_stamped(fields["left"], _decode_range_reading),
        right=_decode_stamped(fields["right"], _decode_range_reading),
        up=_decode_stamped(fields["up"], _decode_range_reading),
        down=_decode_stamped(fields["down"], _decode_range_reading),
    )


def _encode_drone_status(status: DroneStatus) -> Json:
    return {
        "is_armed": status.is_armed,
        "is_flying": status.is_flying,
        "is_crashed": status.is_crashed,
        "is_tumbled": status.is_tumbled,
        "can_arm": status.can_arm,
        "is_locked": status.is_locked,
    }


def _decode_drone_status(value: object) -> DroneStatus:
    fields = _get_fields(value, "is_armed", "is_flying", "is_crashed", "is_tumbled", "can_arm", "is_locked")
    return DroneStatus(
        is_armed=_decode_bool(fields["is_armed"]),
        is_flying=_decode_bool(fields["is_flying"]),
        is_crashed=_decode_bool(fields["is_crashed"]),
        is_tumbled=_decode_bool(fields["is_tumbled"]),
        can_arm=_decode_bool(fields["can_arm"]),
        is_locked=_decode_bool(fields["is_locked"]),
    )


def encode_snapshot(snapshot: Snapshot) -> dict[str, Json]:
    return {
        "time": encode_float(snapshot.time),
        "dt": encode_float(snapshot.dt),
        "position_estimate": _encode_stamped(snapshot.position_estimate, encode_vector3),
        "velocity_estimate": _encode_stamped(snapshot.velocity_estimate, encode_vector3),
        "velocity_uncertainty": _encode_stamped(snapshot.velocity_uncertainty, encode_float),
        "range_readings": _encode_range_readings(snapshot.range_readings),
        "battery_voltage": _encode_stamped(snapshot.battery_voltage, encode_float),
        "drone_status": _encode_stamped(snapshot.drone_status, _encode_drone_status),
    }


def decode_snapshot(value: object) -> Snapshot:
    fields = _get_fields(
        value,
        "time",
        "dt",
        "position_estimate",
        "velocity_estimate",
        "velocity_uncertainty",
        "range_readings",
        "battery_voltage",
        "drone_status",
    )
    return Snapshot(
        time=decode_float(fields["time"]),
        dt=decode_float(fields["dt"]),
        position_estimate=_decode_stamped(fields["position_estimate"], decode_vector3),
        velocity_estimate=_decode_stamped(fields["velocity_estimate"], decode_vector3),
        velocity_uncertainty=_decode_stamped(fields["velocity_uncertainty"], decode_float),
        range_readings=_decode_range_readings(fields["range_readings"]),
        battery_voltage=_decode_stamped(fields["battery_voltage"], decode_float),
        drone_status=_decode_stamped(fields["drone_status"], _decode_drone_status),
    )


# --- The flight state --------------------------------------------------------------------


def encode_flight_state(flight_state: FlightState) -> dict[str, Json]:
    movement = flight_state.latest_movement
    return {
        "flight_started_at": _encode_optional_float(flight_state.flight_started_at),
        "was_taken_over": flight_state.was_taken_over,
        "motor_stop_sent_at": _encode_optional_float(flight_state.motor_stop_sent_at),
        "phase": _encode_phase(flight_state.phase),
        "latest_movement": None if movement is None else _encode_sent_movement(movement),
        "down_range_low_since": _encode_optional_float(flight_state.down_range_low_since),
        "down_window_started_at": _encode_optional_float(flight_state.down_window_started_at),
        "current_highest_down_distance": _encode_optional_float(flight_state.current_highest_down_distance),
        "previous_highest_down_distance": _encode_optional_float(flight_state.previous_highest_down_distance),
        "last_down_distance_at": _encode_optional_float(flight_state.last_down_distance_at),
        "battery_low_since": _encode_optional_float(flight_state.battery_low_since),
    }


def decode_flight_state(value: object) -> FlightState:
    fields = _get_fields(
        value,
        "flight_started_at",
        "was_taken_over",
        "motor_stop_sent_at",
        "phase",
        "latest_movement",
        "down_range_low_since",
        "down_window_started_at",
        "current_highest_down_distance",
        "previous_highest_down_distance",
        "last_down_distance_at",
        "battery_low_since",
    )
    movement = fields["latest_movement"]
    return FlightState(
        flight_started_at=_decode_optional_float(fields["flight_started_at"]),
        was_taken_over=_decode_bool(fields["was_taken_over"]),
        motor_stop_sent_at=_decode_optional_float(fields["motor_stop_sent_at"]),
        phase=_decode_phase(fields["phase"]),
        latest_movement=None if movement is None else _decode_sent_movement(movement),
        down_range_low_since=_decode_optional_float(fields["down_range_low_since"]),
        down_window_started_at=_decode_optional_float(fields["down_window_started_at"]),
        current_highest_down_distance=_decode_optional_float(fields["current_highest_down_distance"]),
        previous_highest_down_distance=_decode_optional_float(fields["previous_highest_down_distance"]),
        last_down_distance_at=_decode_optional_float(fields["last_down_distance_at"]),
        battery_low_since=_decode_optional_float(fields["battery_low_since"]),
    )


def _encode_phase(phase: FlightPhase) -> Json:
    """A flight phase, with its type's name in `type`. Null for none."""
    match phase:
        case None:
            return None
        case InitialClimb():
            return {"type": "initial_climb"}
        case SteadyClimb():
            return {
                "type": "steady_climb",
                "height": encode_float(phase.height),
                "ends_at": encode_float(phase.ends_at),
            }
        case Cruise():
            return {"type": "cruise"}
        case LandingApproach():
            return {
                "type": "landing_approach",
                "ends_at": encode_float(phase.ends_at),
                "brakes_until": encode_float(phase.brakes_until),
            }
        case FinalDescent():
            return {"type": "final_descent", "is_level": phase.is_level}


def _decode_phase(value: object) -> FlightPhase:
    if value is None:
        return None
    match _get_object(value).get("type"):
        case "initial_climb":
            _get_fields(value, "type")
            return InitialClimb()
        case "steady_climb":
            fields = _get_fields(value, "type", "height", "ends_at")
            return SteadyClimb(decode_float(fields["height"]), decode_float(fields["ends_at"]))
        case "cruise":
            _get_fields(value, "type")
            return Cruise()
        case "landing_approach":
            fields = _get_fields(value, "type", "ends_at", "brakes_until")
            return LandingApproach(decode_float(fields["ends_at"]), decode_float(fields["brakes_until"]))
        case "final_descent":
            return FinalDescent(_decode_bool(_get_fields(value, "type", "is_level")["is_level"]))
        case _:
            raise ValueError(f"Not a flight phase: {value!r}")


def _encode_sent_movement(movement: SentMovement) -> Json:
    return {
        "command": _encode_movement_command(movement.command),
        "phase": _encode_phase(movement.phase),
        "first_sent_at": encode_float(movement.first_sent_at),
        "last_sent_at": encode_float(movement.last_sent_at),
        "highest_down_distance": _encode_optional_float(movement.highest_down_distance),
    }


def _decode_sent_movement(value: object) -> SentMovement:
    fields = _get_fields(value, "command", "phase", "first_sent_at", "last_sent_at", "highest_down_distance")
    return SentMovement(
        command=_decode_movement_command(fields["command"]),
        phase=_decode_phase(fields["phase"]),
        first_sent_at=decode_float(fields["first_sent_at"]),
        last_sent_at=decode_float(fields["last_sent_at"]),
        highest_down_distance=_decode_optional_float(fields["highest_down_distance"]),
    )


def _encode_movement_command(command: MovementCommand) -> dict[str, Json]:
    """A movement command, with its type's name in `type`."""
    match command:
        case LevelSetpoint():
            return {"type": "level_setpoint", "vertical_speed": encode_float(command.vertical_speed)}
        case VelocitySetpoint():
            return {
                "type": "velocity_setpoint",
                "velocity": encode_vector3(command.velocity),
                "yaw_rate_rad_per_s": encode_float(command.yaw_rate_rad_per_s),
            }
        case HighLevelMove():
            return {
                "type": "high_level_move",
                "position": encode_vector3(command.position),
                "duration": encode_float(command.duration),
            }
        case RelativeHighLevelMove():
            return {
                "type": "relative_high_level_move",
                "offset": encode_vector3(command.offset),
                "duration": encode_float(command.duration),
            }
        case HighLevelDescent():
            return {
                "type": "high_level_descent",
                "distance": encode_float(command.distance),
                "duration": encode_float(command.duration),
            }


def _decode_movement_command(value: object) -> MovementCommand:
    match _get_object(value).get("type"):
        case "level_setpoint":
            return LevelSetpoint(decode_float(_get_fields(value, "type", "vertical_speed")["vertical_speed"]))
        case "velocity_setpoint":
            fields = _get_fields(value, "type", "velocity", "yaw_rate_rad_per_s")
            return VelocitySetpoint(decode_vector3(fields["velocity"]), decode_float(fields["yaw_rate_rad_per_s"]))
        case "high_level_move":
            fields = _get_fields(value, "type", "position", "duration")
            return HighLevelMove(decode_vector3(fields["position"]), decode_float(fields["duration"]))
        case "relative_high_level_move":
            fields = _get_fields(value, "type", "offset", "duration")
            return RelativeHighLevelMove(decode_vector3(fields["offset"]), decode_float(fields["duration"]))
        case "high_level_descent":
            fields = _get_fields(value, "type", "distance", "duration")
            return HighLevelDescent(decode_float(fields["distance"]), decode_float(fields["duration"]))
        case _:
            raise ValueError(f"Not a movement command: {value!r}")


# --- The other commands ------------------------------------------------------------------


def _encode_command(command: DroneCommand) -> dict[str, Json]:
    """A command, with its type's name in `type`."""
    match command:
        case StartTakeOff():
            return {"type": "start_take_off", "vertical_speed": encode_float(command.vertical_speed)}
        case LevelSetpoint() | VelocitySetpoint() | HighLevelMove() | RelativeHighLevelMove() | HighLevelDescent():
            return _encode_movement_command(command)
        case _:
            return _encode_plain_command(command)


def _decode_command(value: object) -> DroneCommand:
    match _get_object(value).get("type"):
        case "start_take_off":
            return StartTakeOff(decode_float(_get_fields(value, "type", "vertical_speed")["vertical_speed"]))
        case (
            "level_setpoint"
            | "velocity_setpoint"
            | "high_level_move"
            | "relative_high_level_move"
            | "high_level_descent"
        ):
            return _decode_movement_command(value)
        case _:
            return _decode_plain_command(value)


def _encode_plain_command(command: PlainCommand) -> dict[str, Json]:
    match command:
        case Arm():
            return {"type": "arm"}
        case StopMotors():
            return {"type": "stop_motors"}
        case ResetEstimate():
            return {"type": "reset_estimate"}
        case Chirp():
            return {"type": "chirp"}
        case Tone():
            return {"type": "tone", "pitch": encode_float(command.pitch)}
        case Silence():
            return {"type": "silence"}


def _decode_plain_command(value: object) -> PlainCommand:
    match _get_object(value).get("type"):
        case "arm":
            _get_fields(value, "type")
            return Arm()
        case "stop_motors":
            _get_fields(value, "type")
            return StopMotors()
        case "reset_estimate":
            _get_fields(value, "type")
            return ResetEstimate()
        case "chirp":
            _get_fields(value, "type")
            return Chirp()
        case "tone":
            return Tone(decode_float(_get_fields(value, "type", "pitch")["pitch"]))
        case "silence":
            _get_fields(value, "type")
            return Silence()
        case _:
            raise ValueError(f"Not a command: {value!r}")


# --- Command requests and verdicts -------------------------------------------------------


def encode_request(command_request: RecordedRequest) -> dict[str, Json]:
    """A command request, with its type's name in `type`."""
    match command_request:
        case TakeOffRequest():
            return {
                "type": "take_off",
                "height": encode_float(command_request.height),
                "command": _encode_command(command_request.command),
            }
        case ClimbLevelRequest():
            return {"type": "climb_level", "command": _encode_command(command_request.command)}
        case ClimbSteadyRequest():
            return {
                "type": "climb_steady",
                "height": encode_float(command_request.height),
                "command": _encode_command(command_request.command),
            }
        case ClimbToRequest():
            return {"type": "climb_to", "command": _encode_command(command_request.command)}
        case ApproachFloorRequest():
            return {"type": "approach_floor", "command": _encode_command(command_request.command)}
        case DescendLevelRequest():
            return {"type": "descend_level", "command": _encode_command(command_request.command)}
        case DescendBlindRequest():
            return {"type": "descend_blind", "command": _encode_command(command_request.command)}
        case HoverRequest():
            return {"type": "hover", "command": _encode_command(command_request.command)}
        case SetVelocityRequest():
            return {"type": "set_velocity", "velocity": encode_vector3(command_request.velocity)}
        case MoveToRequest():
            return {
                "type": "move_to",
                "position": encode_vector3(command_request.position),
                "duration": _encode_optional_float(command_request.duration),
            }
        case RecordedTakeOff():
            return {"type": "whole_take_off", "height": encode_float(command_request.height)}
        case RecordedLand():
            return {"type": "land"}
        case ArmRequest():
            return {"type": "arm", "command": _encode_command(command_request.command)}
        case StopMotorsRequest():
            return {"type": "stop_motors", "command": _encode_command(command_request.command)}
        case ResetEstimateRequest():
            return {"type": "reset_estimate", "command": _encode_command(command_request.command)}
        case ChirpRequest():
            return {"type": "chirp", "command": _encode_command(command_request.command)}
        case ToneRequest():
            return {"type": "tone", "command": _encode_command(command_request.command)}
        case SilenceRequest():
            return {"type": "silence", "command": _encode_command(command_request.command)}


def decode_request(value: object) -> RecordedRequest:
    match _get_object(value).get("type"):
        case "take_off":
            fields = _get_fields(value, "type", "height", "command")
            return TakeOffRequest(decode_float(fields["height"]), _decode_command_of(fields["command"], StartTakeOff))
        case "climb_level":
            return ClimbLevelRequest(_decode_only_command(value, LevelSetpoint))
        case "climb_steady":
            fields = _get_fields(value, "type", "height", "command")
            command = _decode_command_of(fields["command"], VelocitySetpoint)
            return ClimbSteadyRequest(decode_float(fields["height"]), command)
        case "climb_to":
            return ClimbToRequest(_decode_only_command(value, HighLevelMove))
        case "approach_floor":
            return ApproachFloorRequest(_decode_only_command(value, VelocitySetpoint))
        case "descend_level":
            return DescendLevelRequest(_decode_only_command(value, LevelSetpoint))
        case "descend_blind":
            return DescendBlindRequest(_decode_only_command(value, HighLevelDescent))
        case "hover":
            return HoverRequest(_decode_only_command(value, RelativeHighLevelMove))
        case "set_velocity":
            return SetVelocityRequest(decode_vector3(_get_fields(value, "type", "velocity")["velocity"]))
        case "move_to":
            fields = _get_fields(value, "type", "position", "duration")
            return MoveToRequest(decode_vector3(fields["position"]), _decode_optional_float(fields["duration"]))
        case "whole_take_off":
            return RecordedTakeOff(decode_float(_get_fields(value, "type", "height")["height"]))
        case "land":
            _get_fields(value, "type")
            return RecordedLand()
        case "arm":
            return ArmRequest(_decode_only_command(value, Arm))
        case "stop_motors":
            return StopMotorsRequest(_decode_only_command(value, StopMotors))
        case "reset_estimate":
            return ResetEstimateRequest(_decode_only_command(value, ResetEstimate))
        case "chirp":
            return ChirpRequest(_decode_only_command(value, Chirp))
        case "tone":
            return ToneRequest(_decode_only_command(value, Tone))
        case "silence":
            return SilenceRequest(_decode_only_command(value, Silence))
        case _:
            raise ValueError(f"Not a command request: {value!r}")


def _decode_only_command[T: DroneCommand](value: object, *command_types: type[T]) -> T:
    """The command of a request that has no other field."""
    return _decode_command_of(_get_fields(value, "type", "command")["command"], *command_types)


def _decode_command_of[T: DroneCommand](value: object, *command_types: type[T]) -> T:
    """A command that must be one of `command_types`, the ones its request can hold."""
    command = _decode_command(value)
    if not isinstance(command, command_types):
        raise ValueError(f"Not a command this request can hold: {value!r}")
    return command


def _encode_broken_rule(broken_rule: RecordedBrokenRule) -> Json:
    return {"rule": broken_rule.rule, "message": broken_rule.message}


def _decode_broken_rule(value: object) -> RecordedBrokenRule:
    fields = _get_fields(value, "rule", "message")
    return RecordedBrokenRule(_decode_str(fields["rule"]), _decode_str(fields["message"]))


def _encode_verdict(verdict: RecordedVerdict) -> Json:
    """A verdict, with its type's name in `type`."""
    match verdict:
        case RecordedApproved():
            return {
                "type": "approved",
                "command": None if verdict.command is None else _encode_command(verdict.command),
            }
        case RecordedRefused():
            return {
                "type": "refused",
                "broken_rules": [_encode_broken_rule(broken_rule) for broken_rule in verdict.broken_rules],
            }


def _decode_verdict(value: object) -> RecordedVerdict:
    match _get_object(value).get("type"):
        case "approved":
            command = _get_fields(value, "type", "command")["command"]
            return RecordedApproved(None if command is None else _decode_command(command))
        case "refused":
            broken_rules = _decode_list(_get_fields(value, "type", "broken_rules")["broken_rules"])
            return RecordedRefused(tuple(_decode_broken_rule(broken_rule) for broken_rule in broken_rules))
        case _:
            raise ValueError(f"Not a verdict: {value!r}")


def _encode_attempt(attempt: RecordedAttempt) -> Json:
    return [_encode_judged_request(judged) for judged in attempt]


def _decode_attempt(value: object) -> RecordedAttempt:
    return tuple(_decode_judged_request(judged) for judged in _decode_list(value))


def _encode_judged_request(judged: RecordedJudgedRequest) -> Json:
    return {"request": encode_request(judged.request), "verdict": _encode_verdict(judged.verdict)}


def _decode_judged_request(value: object) -> RecordedJudgedRequest:
    fields = _get_fields(value, "request", "verdict")
    return RecordedJudgedRequest(decode_request(fields["request"]), _decode_verdict(fields["verdict"]))


def _decode_phase_end_reason(value: object) -> PhaseEndReason | None:
    if value is None:
        return None
    for reason, name in _PHASE_END_REASONS.items():
        if value == name:
            return reason
    raise ValueError(f"Not a phase end reason: {value!r}")


def _decode_flight_end_reason(value: object) -> FlightEndReason | None:
    if value is None:
        return None
    for reason, name in _FLIGHT_END_REASONS.items():
        if value == name:
            return reason
    raise ValueError(f"Not a flight end reason: {value!r}")


# --- Lines -------------------------------------------------------------------------------


def encode_header(header: RecordingHeader) -> dict[str, Json]:
    code_version = header.code_version
    return {
        "kind": "header",
        "format_version": header.format_version,
        "code_version": {"commit": code_version.commit, "is_tree_clean": code_version.is_tree_clean},
        "program": header.program,
        "adapter": header.adapter,
        "arguments": [argument for argument in header.arguments],
        "tuning": [_encode_tuning_group(group) for group in header.tuning],
        "converted_from": header.converted_from,
    }


def decode_header(value: object) -> RecordingHeader:
    fields = _get_fields(
        value, "kind", "format_version", "code_version", "program", "adapter", "arguments", "tuning", "converted_from"
    )
    converted_from = fields["converted_from"]
    code_version = _get_fields(fields["code_version"], "commit", "is_tree_clean")
    commit = code_version["commit"]
    is_tree_clean = code_version["is_tree_clean"]
    return RecordingHeader(
        format_version=_decode_int(fields["format_version"]),
        code_version=CodeVersion(
            None if commit is None else _decode_str(commit),
            None if is_tree_clean is None else _decode_bool(is_tree_clean),
        ),
        program=_decode_str(fields["program"]),
        adapter=_decode_str(fields["adapter"]),
        arguments=tuple(_decode_str(argument) for argument in _decode_list(fields["arguments"])),
        tuning=tuple(_decode_tuning_group(group) for group in _decode_list(fields["tuning"])),
        converted_from=None if converted_from is None else _decode_str(converted_from),
    )


def _encode_tuning_group(group: TuningGroupRecord) -> Json:
    return {"name": group.name, "values": [[name, _encode_tuning_value(value)] for name, value in group.values]}


def _decode_tuning_group(value: object) -> TuningGroupRecord:
    fields = _get_fields(value, "name", "values")
    return TuningGroupRecord(
        _decode_str(fields["name"]), tuple(_decode_named_value(pair) for pair in _decode_list(fields["values"]))
    )


def _decode_named_value(value: object) -> tuple[str, float | int]:
    pair = _decode_list(value)
    if len(pair) != 2:
        raise ValueError(f"Not a name and a value: {value!r}")
    return _decode_str(pair[0]), _decode_tuning_value(pair[1])


def _encode_tuning_value(value: float | int) -> Json:
    """An integer stays an integer, so 43000 reads back as one; a float goes through `encode_float`."""
    return value if isinstance(value, int) else encode_float(value)


def _decode_tuning_value(value: object) -> float | int:
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    return decode_float(value)


def encode_tick(tick: RecordedTick) -> dict[str, Json]:
    phase_end_reason = tick.phase_end_reason
    failsafe_landing = tick.failsafe_landing
    flight_end_reason = tick.flight_end_reason
    return {
        "kind": "tick",
        "tick_number": tick.tick_number,
        "snapshot": None if tick.snapshot is None else encode_snapshot(tick.snapshot),
        "flight_state": None if tick.flight_state is None else encode_flight_state(tick.flight_state),
        "phase_end_reason": None if phase_end_reason is None else _PHASE_END_REASONS[phase_end_reason],
        "attempts": [_encode_attempt(attempt) for attempt in tick.attempts],
        "failsafe_landing": None if failsafe_landing is None else _encode_judged_request(failsafe_landing),
        "pre_check_failures": [_encode_broken_rule(failure) for failure in tick.pre_check_failures],
        "flight_end_reason": None if flight_end_reason is None else _FLIGHT_END_REASONS[flight_end_reason],
        "lateness": encode_float(tick.lateness),
        "work_time": encode_float(tick.work_time),
    }


def decode_tick(value: object) -> RecordedTick:
    fields = _get_fields(
        value,
        "kind",
        "tick_number",
        "snapshot",
        "flight_state",
        "phase_end_reason",
        "attempts",
        "failsafe_landing",
        "pre_check_failures",
        "flight_end_reason",
        "lateness",
        "work_time",
    )
    snapshot = fields["snapshot"]
    flight_state = fields["flight_state"]
    failsafe_landing = fields["failsafe_landing"]
    return RecordedTick(
        tick_number=_decode_int(fields["tick_number"]),
        snapshot=None if snapshot is None else decode_snapshot(snapshot),
        flight_state=None if flight_state is None else decode_flight_state(flight_state),
        phase_end_reason=_decode_phase_end_reason(fields["phase_end_reason"]),
        attempts=tuple(_decode_attempt(attempt) for attempt in _decode_list(fields["attempts"])),
        failsafe_landing=None if failsafe_landing is None else _decode_judged_request(failsafe_landing),
        pre_check_failures=tuple(
            _decode_broken_rule(failure) for failure in _decode_list(fields["pre_check_failures"])
        ),
        flight_end_reason=_decode_flight_end_reason(fields["flight_end_reason"]),
        lateness=decode_float(fields["lateness"]),
        work_time=decode_float(fields["work_time"]),
    )


def encode_last_line(last_line: LastLine) -> dict[str, Json]:
    error = last_line.error
    return {
        "kind": "last_line",
        "error": None if error is None else {"type_name": error.type_name, "message": error.message},
    }


def decode_last_line(value: object) -> LastLine:
    error = _get_fields(value, "kind", "error")["error"]
    if error is None:
        return LastLine(None)
    fields = _get_fields(error, "type_name", "message")
    return LastLine(RecordedError(_decode_str(fields["type_name"]), _decode_str(fields["message"])))


# --- Reading -----------------------------------------------------------------------------


def _refuse_non_standard_constant(constant: str) -> object:
    raise ValueError(f"Not standard JSON: {constant}")


def _parse_line(line: str) -> dict[str, object]:
    value: object = json.loads(line, parse_constant=_refuse_non_standard_constant)
    if not isinstance(value, dict):
        raise ValueError(f"A recording's line is a JSON object: {line[:80]!r}")
    return cast(dict[str, object], value)


def _read_text(path: Path) -> str:
    """A recording's text, through gzip for a path ending `.gz`: a committed recording may be compressed (ADR-0034).

    A damaged or cut-off compressed file raises ValueError, like any bad recording.
    """
    if path.suffix == ".gz":
        try:
            with gzip.open(path, "rt", encoding="utf-8") as file:
                return file.read()
        except (EOFError, gzip.BadGzipFile, zlib.error) as error:
            raise ValueError(f"Not a whole gzip file: {path}") from error
    return path.read_text(encoding="utf-8")


def read_recording(path: Path) -> Recording:
    """Read a recording back, plain or compressed. Raises ValueError for any format version but `FORMAT_VERSION`
    (ADR-0034), a bad line, or a damaged compressed file.

    A plain file's final line that isn't whole JSON was cut off, by a crash or a failed write, and is left out. A
    compressed file that was cut off is refused whole.
    """
    lines = [line for line in _read_text(path).split("\n") if line]
    if not lines:
        raise ValueError(f"No header: {path}")
    first = _parse_line(lines[0])
    if first.get("kind") != "header":
        raise ValueError(f"A recording starts with its header: {path}")
    format_version = _decode_int(first.get("format_version"))
    if format_version != FORMAT_VERSION:
        raise ValueError(f"Format version {format_version} isn't the one this code reads ({FORMAT_VERSION}): {path}")
    header = decode_header(first)
    ticks: list[RecordedTick] = []
    last_line: LastLine | None = None
    for index, line in enumerate(lines[1:], start=1):
        try:
            fields = _parse_line(line)
        except json.JSONDecodeError:
            if index == len(lines) - 1:
                break  # cut off
            raise
        if last_line is not None:
            raise ValueError(f"A line after the last line: {path}")
        kind = fields.get("kind")
        if kind == "tick":
            ticks.append(decode_tick(fields))
        elif kind == "last_line":
            last_line = decode_last_line(fields)
        else:
            raise ValueError(f"Not a recording's line: kind {kind!r} in {path}")
    return Recording(header, tuple(ticks), last_line)
