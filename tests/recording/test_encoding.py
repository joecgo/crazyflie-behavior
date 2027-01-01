"""A recording's format (ADR-0034, ADR-0087): each record to JSON and back, reading a recording, the golden file."""

import dataclasses
import gzip
import json
import math
import typing
from collections.abc import Callable
from pathlib import Path

import pytest
from tests.type_alias_helpers import classes_in

from crazyflie_behavior.drone_commands import (
    Arm,
    Chirp,
    DroneCommand,
    HighLevelDescent,
    HighLevelMove,
    LevelSetpoint,
    MovementCommand,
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
from crazyflie_behavior.recording.encoding import (
    FORMAT_VERSION,
    CodeVersion,
    Json,
    LastLine,
    RecordedApproved,
    RecordedAttempt,
    RecordedBrokenRule,
    RecordedError,
    RecordedJudgedRequest,
    RecordedLand,
    RecordedRefused,
    RecordedTakeOff,
    RecordedTick,
    RecordedVerdict,
    Recording,
    RecordingHeader,
    TuningGroupRecord,
    decode_float,
    decode_header,
    decode_last_line,
    decode_request,
    decode_snapshot,
    decode_tick,
    encode_float,
    encode_header,
    encode_last_line,
    encode_snapshot,
    encode_tick,
    read_recording,
)
from crazyflie_behavior.recording.recorder import Recorder, TickStepRecord
from crazyflie_behavior.safety.approved_commands import (
    ApprovedFlightCommand,
    ApprovedPlainCommand,
    Attempt,
    JudgedRequest,
    Verdict,
)
from crazyflie_behavior.safety.requests import (
    ApproachFloorRequest,
    ArmRequest,
    BrokenRule,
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
    Refused,
    ResetEstimateRequest,
    SafetyRule,
    SetVelocityRequest,
    SilenceRequest,
    StopMotorsRequest,
    TakeOffRequest,
    ToneRequest,
)
from crazyflie_behavior.snapshot import DroneStatus, RangeReading, RangeReadings, RangeStatus, Snapshot, Stamped


def as_line(value: Json) -> str:
    """A value as the recorder writes it: standard JSON only, on one line with no spaces."""
    return json.dumps(value, allow_nan=False, separators=(",", ":"))


def through_json(value: Json) -> object:
    """A value as it comes back from a file."""
    return json.loads(as_line(value))


def full_snapshot() -> Snapshot:
    """A snapshot with each range status, one range that never arrived, and values with and without a drone time."""
    return Snapshot(
        time=12.5,
        dt=0.05,
        position_estimate=Stamped(Vector3(0.125, -0.5, 0.4), arrival_time=12.48, drone_time=4.25),
        velocity_estimate=Stamped(Vector3(0.01, 0.02, -0.03), arrival_time=12.48, drone_time=4.25),
        velocity_uncertainty=Stamped(0.012, arrival_time=12.47, drone_time=None),
        range_readings=RangeReadings(
            front=Stamped(RangeReading.at_distance(1.25), arrival_time=12.46, drone_time=4.2),
            back=Stamped(RangeReading.out_of_range(), arrival_time=12.46, drone_time=4.2),
            left=Stamped(RangeReading.invalid(), arrival_time=12.46, drone_time=4.2),
            right=None,
            up=Stamped(RangeReading.at_distance(0.0), arrival_time=12.46, drone_time=None),
            down=Stamped(RangeReading.at_distance(0.41), arrival_time=12.49, drone_time=4.3),
        ),
        battery_voltage=Stamped(3.92, arrival_time=12.0, drone_time=None),
        drone_status=Stamped(
            DroneStatus(
                is_armed=True, is_flying=True, is_crashed=False, is_tumbled=False, can_arm=False, is_locked=False
            ),
            arrival_time=12.45,
            drone_time=4.2,
        ),
    )


def full_flight_state() -> FlightState:
    """A flight state with every field set."""
    return FlightState(
        flight_started_at=8.25,
        was_taken_over=True,
        motor_stop_sent_at=3.5,
        phase=LandingApproach(ends_at=13.25, brakes_until=11.25),
        # Belongs to another phase than the one under way, as after a send that raised.
        latest_movement=SentMovement(
            LevelSetpoint(-0.25),
            FinalDescent(is_level=True),
            first_sent_at=11.0,
            last_sent_at=12.45,
            highest_down_distance=0.625,
        ),
        down_range_low_since=12.4,
        down_window_started_at=11.75,
        current_highest_down_distance=0.75,
        previous_highest_down_distance=0.875,
        last_down_distance_at=12.49,
        battery_low_since=11.5,
    )


def full_tick(flight_end_reason: FlightEndReason | None = FlightEndReason.BEHAVIOR_DONE_IN_FLIGHT) -> RecordedTick:
    """A tick with every field set."""
    move = HighLevelMove(Vector3(1.5, 0.5, 0.4), 2.5)
    return RecordedTick(
        tick_number=7,
        snapshot=full_snapshot(),
        flight_state=full_flight_state(),
        phase_end_reason=PhaseEndReason.TOUCHDOWN_CONFIRMED,
        attempts=(
            (
                RecordedJudgedRequest(
                    SetVelocityRequest(Vector3(0.5, 0.0, 0.0)),
                    RecordedRefused((RecordedBrokenRule("steering_mode_unavailable", "no speed envelope yet"),)),
                ),
                RecordedJudgedRequest(ChirpRequest(), RecordedApproved(Chirp())),
            ),
            (RecordedJudgedRequest(MoveToRequest(Vector3(1.5, 0.5, 0.4)), RecordedApproved(move)),),
        ),
        failsafe_landing=RecordedJudgedRequest(
            DescendLevelRequest(LevelSetpoint(-0.25)), RecordedApproved(LevelSetpoint(-0.25))
        ),
        pre_check_failures=(RecordedBrokenRule("low_battery", "battery at 3.10 V (land below 3.20 V)"),),
        flight_end_reason=flight_end_reason,
        lateness=0.0005,
        work_time=0.0021,
    )


def keys_that_arent_field_names(record: object, encoded: object, where: str) -> list[str]:
    """Each place, in a record and the ones inside it, whose JSON keys aren't its field names. `kind` and `type` don't
    count."""
    if dataclasses.is_dataclass(record) and not isinstance(record, type):
        assert isinstance(encoded, dict), where
        encoded_fields = typing.cast(dict[str, object], encoded)
        names = {field.name for field in dataclasses.fields(record)}
        keys = set(encoded_fields) - {"kind", "type"}
        problems = [] if keys == names else [f"{where}: keys {sorted(keys)}, fields {sorted(names)}"]
        for name in sorted(names & keys):
            problems += keys_that_arent_field_names(getattr(record, name), encoded_fields[name], f"{where}.{name}")
        return problems
    if isinstance(record, tuple):
        assert isinstance(encoded, list), where
        items = typing.cast(list[object], encoded)
        record_items = typing.cast(tuple[object, ...], record)
        return [
            problem
            for index, (item, encoded_item) in enumerate(zip(record_items, items, strict=True))
            for problem in keys_that_arent_field_names(item, encoded_item, f"{where}[{index}]")
        ]
    return []


def write_lines(path: Path, *lines: str) -> Path:
    path.write_text("".join(line + "\n" for line in lines), encoding="utf-8", newline="\n")
    return path


HEADER = RecordingHeader(
    FORMAT_VERSION,
    CodeVersion("0123abc", True),
    "hover",
    "mock",
    ("--chirp",),
    (TuningGroupRecord("safety", (("low_battery_voltage", 3.2),)),),
    converted_from=None,
)
HEADER_LINE = as_line(encode_header(HEADER))
TICK_LINE = as_line(encode_tick(full_tick()))
LAST_LINE = as_line(encode_last_line(LastLine(None)))


# --- Each record, to JSON and back ---------------------------------------------------


def test_a_snapshot_with_every_field_set_comes_back_the_same() -> None:
    snapshot = full_snapshot()

    assert decode_snapshot(through_json(encode_snapshot(snapshot))) == snapshot


@pytest.mark.parametrize(("value", "text"), [(math.nan, "nan"), (math.inf, "inf"), (-math.inf, "-inf")])
def test_a_float_that_isnt_finite_is_written_as_a_string(value: float, text: str) -> None:
    """Standard JSON has no such numbers, and null means missing (ADR-0087)."""
    assert encode_float(value) == text


@pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf], ids=["nan", "inf", "-inf"])
def test_a_float_that_isnt_finite_comes_back_as_that_float_not_as_missing(value: float) -> None:
    snapshot = dataclasses.replace(full_snapshot(), battery_voltage=Stamped(value, arrival_time=12.0, drone_time=None))

    battery_voltage = decode_snapshot(through_json(encode_snapshot(snapshot))).battery_voltage

    assert battery_voltage is not None
    if math.isnan(value):
        assert math.isnan(battery_voltage.value)
    else:
        assert battery_voltage.value == value


def test_a_missing_value_comes_back_missing() -> None:
    snapshot = dataclasses.replace(full_snapshot(), battery_voltage=None, position_estimate=None)

    assert decode_snapshot(through_json(encode_snapshot(snapshot))) == snapshot


def test_a_broken_rule_whose_name_this_code_doesnt_know_reads_back() -> None:
    """So a recording made after a new rule was added needs no new format version (ADR-0131)."""
    new_rule = RecordedBrokenRule("a_rule_added_later", "too close to the ceiling")
    refused = RecordedJudgedRequest(
        HoverRequest(RelativeHighLevelMove(Vector3.ZERO, 1.0)), RecordedRefused((new_rule,))
    )
    tick = dataclasses.replace(full_tick(), attempts=((refused,),), pre_check_failures=(new_rule,))

    assert decode_tick(through_json(encode_tick(tick))) == tick


@pytest.mark.parametrize("flight_end_reason", [*FlightEndReason, None], ids=str)
def test_a_tick_with_every_field_set_comes_back_the_same_whatever_its_flight_end_reason(
    flight_end_reason: FlightEndReason | None,
) -> None:
    tick = full_tick(flight_end_reason)

    assert decode_tick(through_json(encode_tick(tick))) == tick


@pytest.mark.parametrize(
    "header",
    [
        HEADER,
        RecordingHeader(FORMAT_VERSION, CodeVersion(None, None), "bench", "crazyflie", (), (), converted_from=None),
        dataclasses.replace(HEADER, converted_from="format version 2"),
    ],
    ids=["with a commit", "without git", "converted"],
)
def test_a_header_comes_back_the_same(header: RecordingHeader) -> None:
    assert decode_header(through_json(encode_header(header))) == header


@pytest.mark.parametrize(
    "last_line",
    [LastLine(None), LastLine(RecordedError("ConnectionError", "the link is lost"))],
    ids=["normal end", "error"],
)
def test_a_last_line_comes_back_the_same(last_line: LastLine) -> None:
    assert decode_last_line(through_json(encode_last_line(last_line))) == last_line


def test_each_lines_json_keys_are_its_records_field_names() -> None:
    """So a field added to a record, even one with a default, can't be left out of its recording."""
    last_line = LastLine(RecordedError("ConnectionError", "the link is lost"))
    lines: list[tuple[object, Json]] = [
        (HEADER, encode_header(HEADER)),
        (full_tick(), encode_tick(full_tick())),
        (last_line, encode_last_line(last_line)),
        *[(tick, encode_tick(tick)) for tick in GOLDEN_TICKS],  # one of every request, verdict, command and phase
    ]

    problems = [problem for record, encoded in lines for problem in keys_that_arent_field_names(record, encoded, "")]

    assert problems == []


# --- What the decoder refuses ---------------------------------------------------------


@pytest.mark.parametrize(
    "value", [True, None, "1.0", "NaN", [1.0]], ids=["bool", "null", "number as text", "NaN", "list"]
)
def test_a_float_must_be_a_number_or_one_of_the_three_strings(value: object) -> None:
    with pytest.raises(ValueError, match="Not a float"):
        decode_float(value)


@pytest.mark.parametrize(
    ("value", "message"),
    [
        ({"type": "fly_away"}, "Not a command request"),
        ({"height": 0.4}, "Not a command request"),
        ({"type": "take_off"}, "Expected the fields"),
        ({"type": "take_off", "height": 0.4, "command": {"type": "arm"}}, "Not a command this request can hold"),
        ({"type": "hover", "command": {"type": "arm"}}, "Not a command this request can hold"),
        ({"type": "stop_motors", "height": 0.4}, "Expected the fields"),
        (["hover"], "Not a JSON object"),
    ],
    ids=[
        "unknown type",
        "no type",
        "missing field",
        "a take-off's command",
        "a hover's command",
        "unknown field",
        "not an object",
    ],
)
def test_the_decoder_refuses_a_command_request_that_isnt_one(value: object, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        decode_request(value)


def test_the_decoder_refuses_a_snapshot_with_a_field_missing_or_unknown() -> None:
    encoded = encode_snapshot(full_snapshot())
    missing = {key: value for key, value in encoded.items() if key != "dt"}
    unknown = {**encoded, "altitude": 0.4}

    for value in (missing, unknown):
        with pytest.raises(ValueError, match="Expected the fields"):
            decode_snapshot(value)


# --- Reading a recording ----------------------------------------------------------------


def test_a_recording_reads_back_line_by_line(tmp_path: Path) -> None:
    path = write_lines(tmp_path / "run.jsonl", HEADER_LINE, TICK_LINE, TICK_LINE, LAST_LINE)

    recording = read_recording(path)

    assert recording.header == HEADER
    assert recording.ticks == (full_tick(), full_tick())
    assert recording.last_line == LastLine(None)


def test_a_converted_recording_reads_back_with_its_whole_take_off_and_landing(
    tmp_path: Path,
) -> None:
    """The old format had no flight state, and one request each for a whole take-off and a whole landing."""
    header = dataclasses.replace(HEADER, converted_from="format version 3")
    take_off = RecordedJudgedRequest(RecordedTakeOff(0.5), RecordedApproved(None))
    landing = RecordedJudgedRequest(RecordedLand(), RecordedApproved(None))
    tick = dataclasses.replace(
        full_tick(), flight_state=None, phase_end_reason=None, attempts=((take_off,), (landing,)), failsafe_landing=None
    )
    path = write_lines(tmp_path / "run.jsonl", as_line(encode_header(header)), as_line(encode_tick(tick)), LAST_LINE)

    recording = read_recording(path)

    assert recording.header == header
    assert recording.ticks == (tick,)


def test_a_cut_off_final_line_is_left_out_and_the_rest_reads_back(tmp_path: Path) -> None:
    """As after a crash or a failed write: the recording has no last line."""
    path = write_lines(tmp_path / "run.jsonl", HEADER_LINE, TICK_LINE, TICK_LINE[: len(TICK_LINE) // 2])

    recording = read_recording(path)

    assert recording.ticks == (full_tick(),)
    assert recording.last_line is None


@pytest.mark.parametrize("format_version", [FORMAT_VERSION + 1, FORMAT_VERSION - 1], ids=["newer", "older"])
def test_a_recording_with_another_format_version_is_refused(format_version: int, tmp_path: Path) -> None:
    """The error names the version, so an older recording doesn't look damaged."""
    other = dataclasses.replace(HEADER, format_version=format_version)
    path = write_lines(tmp_path / "run.jsonl", as_line(encode_header(other)), LAST_LINE)

    with pytest.raises(ValueError, match=f"Format version {format_version} isn't the one this code reads"):
        read_recording(path)


@pytest.mark.parametrize(
    ("lines", "message"),
    [
        ((), "No header"),
        ((TICK_LINE, LAST_LINE), "starts with its header"),
        ((HEADER_LINE, TICK_LINE[:40], TICK_LINE, LAST_LINE), None),
        ((HEADER_LINE, TICK_LINE.replace('"lateness":0.0005', '"lateness":NaN'), LAST_LINE), "Not standard JSON"),
        ((HEADER_LINE, TICK_LINE.replace('"work_time":0.0021', '"work_time":Infinity')), "Not standard JSON"),
        ((HEADER_LINE, LAST_LINE, TICK_LINE), "after the last line"),
        ((HEADER_LINE, '{"kind":"event"}', LAST_LINE), "Not a recording's line"),
    ],
    ids=[
        "empty",
        "no header",
        "a cut-off line before the end",
        "a bare NaN",
        "a bare Infinity, even on the final line",
        "a line after the last line",
        "an unknown kind of line",
    ],
)
def test_a_recording_that_breaks_the_format_is_refused(
    tmp_path: Path, lines: tuple[str, ...], message: str | None
) -> None:
    path = write_lines(tmp_path / "run.jsonl", *lines)

    with pytest.raises(ValueError, match=message):
        read_recording(path)


# --- The golden file (ADR-0089) -------------------------------------------------------

GOLDEN_FOLDER = Path(__file__).parent / "golden"
GOLDEN_FILE = GOLDEN_FOLDER / f"format_v{FORMAT_VERSION}.jsonl"

GOLDEN_HEADER = RecordingHeader(
    format_version=FORMAT_VERSION,
    code_version=CodeVersion("5d41402abc4b2a76b9719d911017c592ab3f00d1", is_tree_clean=False),
    program="hover",
    adapter="crazyflie",
    arguments=("--crazyflie", "--hover-seconds", "2.5"),
    tuning=(
        TuningGroupRecord("safety", (("low_battery_voltage", 3.2), ("battery_stale_after", 3.0))),
        TuningGroupRecord("drone_profile", (("thrust_base", 43_000),)),
    ),
    converted_from=None,
)
"""Its tuning values include a whole-number float and an integer, so a change in how either is written shows."""

GOLDEN_SNAPSHOT = Snapshot(
    time=31.25,
    dt=0.05,
    position_estimate=Stamped(Vector3(0.25, -0.125, 0.5), arrival_time=31.23, drone_time=18.5),
    velocity_estimate=Stamped(Vector3(0.03, -0.01, 0.002), arrival_time=31.23, drone_time=18.5),
    velocity_uncertainty=Stamped(0.0125, arrival_time=31.22, drone_time=None),
    range_readings=RangeReadings(
        front=Stamped(RangeReading.at_distance(1.75), arrival_time=31.21, drone_time=18.45),
        back=Stamped(RangeReading.out_of_range(), arrival_time=31.21, drone_time=18.45),
        left=Stamped(RangeReading.invalid(), arrival_time=31.21, drone_time=18.45),
        right=None,
        up=Stamped(RangeReading.at_distance(0.0), arrival_time=31.21, drone_time=None),
        down=Stamped(RangeReading.at_distance(0.5), arrival_time=31.24, drone_time=18.55),
    ),
    battery_voltage=Stamped(3.87, arrival_time=31.0, drone_time=None),
    drone_status=Stamped(
        DroneStatus(is_armed=True, is_flying=True, is_crashed=False, is_tumbled=False, can_arm=False, is_locked=False),
        arrival_time=31.2,
        drone_time=18.4,
    ),
)
"""Each range status, one range that never arrived, and values with and without a drone time."""

GOLDEN_SNAPSHOT_MISSING_OR_NON_FINITE = Snapshot(
    time=31.3,
    dt=0.05,
    position_estimate=Stamped(Vector3(math.nan, 0.25, 0.5), arrival_time=31.28, drone_time=18.55),
    velocity_estimate=Stamped(Vector3(0.0, 0.0, -math.inf), arrival_time=31.28, drone_time=18.55),
    velocity_uncertainty=Stamped(math.inf, arrival_time=31.27, drone_time=None),
    range_readings=RangeReadings(front=None, back=None, left=None, right=None, up=None, down=None),
    battery_voltage=None,
    drone_status=None,
)
"""Missing values, and each float that isn't finite."""

GOLDEN_FLIGHT_STATE = FlightState(
    flight_started_at=24.5,
    was_taken_over=True,
    motor_stop_sent_at=12.75,
    phase=SteadyClimb(height=0.75, ends_at=31.5),
    latest_movement=SentMovement(
        VelocitySetpoint(Vector3(0.0, 0.0, 0.375), yaw_rate_rad_per_s=0.0),
        SteadyClimb(height=0.75, ends_at=31.5),
        first_sent_at=29.0,
        last_sent_at=31.2,
        highest_down_distance=0.625,
    ),
    down_range_low_since=31.0,
    down_window_started_at=30.5,
    current_highest_down_distance=0.75,
    previous_highest_down_distance=0.875,
    last_down_distance_at=31.24,
    battery_low_since=30.25,
)
"""Every field set."""


def golden_flight_state_after(command: MovementCommand, phase: FlightPhase) -> FlightState:
    """In a flight whose down range was never usable, after one movement command."""
    sent = SentMovement(command, phase, 30.5, 31.0, None)
    return FlightState(flight_started_at=24.5, phase=phase, latest_movement=sent, battery_low_since=None)


def approved(request: CommandRequest, command: DroneCommand) -> RecordedJudgedRequest:
    return RecordedJudgedRequest(request, RecordedApproved(command))


def approved_step[T: DroneCommand](step: Callable[[T], CommandRequest], command: T) -> RecordedJudgedRequest:
    """A request made of only its command."""
    return approved(step(command), command)


def refused(request: CommandRequest, *broken_rules: tuple[str, str]) -> RecordedJudgedRequest:
    broken = tuple(RecordedBrokenRule(rule, message) for rule, message in broken_rules)
    return RecordedJudgedRequest(request, RecordedRefused(broken))


GOLDEN_TARGET = Vector3(1.0, -0.5, 0.5)

GOLDEN_ATTEMPTS: tuple[RecordedAttempt, ...] = (
    (
        refused(SetVelocityRequest(Vector3(0.25, 0.0, -0.125)), ("steering_mode_unavailable", "no speed envelope yet")),
        approved(ChirpRequest(), Chirp()),
    ),
    (
        refused(
            MoveToRequest(GOLDEN_TARGET, 4.0),
            ("taking_off", "the drone is taking off"),
            ("outside_flight_box", "the target is outside the flight box"),
        ),
        approved(ToneRequest(Tone(523.25)), Tone(523.25)),
    ),
    (
        approved(ArmRequest(), Arm()),
        approved(SilenceRequest(), Silence()),
        refused(ResetEstimateRequest(), ("already_flying", "may be flying: tilted 35°")),
    ),
    (
        approved(TakeOffRequest(0.5, StartTakeOff(0.375)), StartTakeOff(0.375)),
        approved(ResetEstimateRequest(), ResetEstimate()),
    ),
    (approved_step(ClimbLevelRequest, LevelSetpoint(0.375)),),
    (
        approved(
            ClimbSteadyRequest(0.75, VelocitySetpoint(Vector3(0.0, 0.0, 0.375), 0.0)),
            VelocitySetpoint(Vector3(0.0, 0.0, 0.375), 0.0),
        ),
    ),
    (approved_step(ClimbToRequest, HighLevelMove(Vector3(0.25, -0.125, 0.75), 0.0)),),
    (approved_step(ApproachFloorRequest, VelocitySetpoint(Vector3(0.0, 0.0, -0.25), 0.0)),),
    (approved_step(DescendLevelRequest, LevelSetpoint(-0.25)),),
    (approved_step(DescendBlindRequest, HighLevelDescent(2.0, 8.0)),),
    (approved(StopMotorsRequest(), StopMotors()),),
    (approved_step(HoverRequest, RelativeHighLevelMove(Vector3.ZERO, 1.0)),),
    (approved(SetVelocityRequest(Vector3(0.25, 0.0, 0.0)), VelocitySetpoint(Vector3(0.25, 0.0, 0.0), 0.0)),),
    (approved(MoveToRequest(GOLDEN_TARGET), HighLevelMove(GOLDEN_TARGET, 2.5)),),
    (approved(MoveToRequest(GOLDEN_TARGET, math.nan), HighLevelMove(GOLDEN_TARGET, 2.5)),),
)
"""One of every command request and command, and both kinds of verdict."""


def golden_tick(
    tick_number: int,
    command: MovementCommand,
    phase: FlightPhase,
    phase_end_reason: PhaseEndReason | None,
    flight_end_reason: FlightEndReason | None = None,
) -> RecordedTick:
    """A tick that decided nothing, in a flight whose latest movement was `command`."""
    return RecordedTick(
        tick_number=tick_number,
        snapshot=GOLDEN_SNAPSHOT_MISSING_OR_NON_FINITE,
        flight_state=golden_flight_state_after(command, phase),
        phase_end_reason=phase_end_reason,
        attempts=(),
        failsafe_landing=None,
        pre_check_failures=(),
        flight_end_reason=flight_end_reason,
        lateness=0.0,
        work_time=0.0022,
    )


CLIMB = LevelSetpoint(0.375)
STEADY_CLIMB = VelocitySetpoint(Vector3(0.0, 0.0, 0.375), 0.0)
APPROACH = VelocitySetpoint(Vector3(0.0, 0.0, -0.25), 0.0)

GOLDEN_TICKS = (
    RecordedTick(
        tick_number=0,
        snapshot=None,
        flight_state=None,
        phase_end_reason=None,
        attempts=(),
        failsafe_landing=None,
        pre_check_failures=(),
        flight_end_reason=None,
        lateness=0.0,
        work_time=0.0031,
    ),
    RecordedTick(
        tick_number=1,
        snapshot=GOLDEN_SNAPSHOT,
        flight_state=GOLDEN_FLIGHT_STATE,
        phase_end_reason=None,
        attempts=GOLDEN_ATTEMPTS,
        failsafe_landing=None,
        pre_check_failures=(),
        flight_end_reason=None,
        lateness=0.0004,
        work_time=0.0027,
    ),
    RecordedTick(
        tick_number=2,
        snapshot=GOLDEN_SNAPSHOT_MISSING_OR_NON_FINITE,
        flight_state=golden_flight_state_after(LevelSetpoint(-0.25), FinalDescent(is_level=True)),
        phase_end_reason=PhaseEndReason.TOUCHDOWN_CONFIRMED,
        attempts=(),
        failsafe_landing=approved(StopMotorsRequest(), StopMotors()),
        pre_check_failures=(
            RecordedBrokenRule("unusable_drone_status", "no drone status yet"),
            RecordedBrokenRule("unusable_position_estimate", "the position estimate isn't finite"),
        ),
        flight_end_reason=FlightEndReason.PRE_CHECK_FAILED,
        lateness=0.0125,
        work_time=0.0019,
    ),
    golden_tick(3, CLIMB, InitialClimb(), PhaseEndReason.CLIMB_DONE, FlightEndReason.STOP_REQUEST),
    golden_tick(4, CLIMB, InitialClimb(), PhaseEndReason.CLIMB_TIME_LIMIT_UP, FlightEndReason.BEHAVIOR_DONE_IN_FLIGHT),
    golden_tick(5, CLIMB, InitialClimb(), PhaseEndReason.CLIMB_WITHOUT_FLOW, FlightEndReason.NO_COMMAND),
    golden_tick(6, CLIMB, InitialClimb(), PhaseEndReason.CLIMB_STALE_VELOCITY_UNCERTAINTY, FlightEndReason.ERROR),
    golden_tick(7, VelocitySetpoint(Vector3(0.25, 0.0, -0.125), yaw_rate_rad_per_s=0.5), Cruise(), None),
    golden_tick(8, STEADY_CLIMB, SteadyClimb(0.75, ends_at=31.5), PhaseEndReason.STEADY_CLIMB_DONE),
    golden_tick(9, STEADY_CLIMB, SteadyClimb(0.75, ends_at=31.25), PhaseEndReason.STEADY_CLIMB_BACKUP_TIME_UP),
    golden_tick(10, APPROACH, LandingApproach(32.5, brakes_until=30.5), PhaseEndReason.APPROACH_DONE),
    golden_tick(11, APPROACH, LandingApproach(31.25, brakes_until=30.5), PhaseEndReason.APPROACH_BACKUP_TIME_UP),
    golden_tick(12, APPROACH, LandingApproach(32.5, brakes_until=31.25), PhaseEndReason.APPROACH_WITHOUT_FLOW),
    golden_tick(
        13, APPROACH, LandingApproach(32.5, brakes_until=30.5), PhaseEndReason.APPROACH_WITHOUT_DOWN_RANGE_DISTANCE
    ),
    golden_tick(14, HighLevelMove(Vector3(0.25, -0.125, 0.75), duration=0.0), Cruise(), None),
    golden_tick(15, RelativeHighLevelMove(Vector3.ZERO, 0.5), Cruise(), None),
    golden_tick(
        16,
        HighLevelDescent(distance=1.25, duration=5.0),
        FinalDescent(is_level=False),
        PhaseEndReason.DESCENT_TIME_LIMIT_UP,
    ),
    RecordedTick(
        tick_number=17,
        snapshot=GOLDEN_SNAPSHOT,
        flight_state=FlightState(),
        phase_end_reason=None,
        attempts=((),),
        failsafe_landing=None,
        pre_check_failures=(),
        flight_end_reason=None,
        lateness=0.0,
        work_time=0.0021,
    ),
)
"""Every kind of tick line. Not a real run: that has one flight end reason, where this has each one. It also asks again
only after a refusal, where this may ask again without one."""

GOLDEN_LAST_LINE = LastLine(RecordedError("ConnectionError", "the link is lost"))

GOLDEN_RECORDING = Recording(GOLDEN_HEADER, GOLDEN_TICKS, GOLDEN_LAST_LINE)
"""The golden file's data (glossary: Golden file)."""


def golden_text() -> str:
    """The golden file's data as today's code writes it: a new format version's golden file is this, written once."""
    lines = [
        encode_header(GOLDEN_HEADER),
        *(encode_tick(tick) for tick in GOLDEN_TICKS),
        encode_last_line(GOLDEN_LAST_LINE),
    ]
    return "".join(as_line(line) + "\n" for line in lines)


def golden_lines() -> list[str]:
    return GOLDEN_FILE.read_bytes().decode("utf-8").split("\n")


def test_the_only_golden_file_is_the_current_format_versions() -> None:
    """After a format change, a golden file the new code writes replaces the old one (ADR-0089)."""
    assert sorted(path.name for path in GOLDEN_FOLDER.iterdir()) == [GOLDEN_FILE.name]


def test_the_golden_file_reads_back_as_its_data() -> None:
    # NaN never equals itself, so the records are compared by their repr, which writes it as nan.
    assert repr(read_recording(GOLDEN_FILE)) == repr(GOLDEN_RECORDING)


def test_a_compressed_recording_reads_back_as_its_data(tmp_path: Path) -> None:
    """A committed recording may be compressed with gzip (ADR-0034), and analysis scripts read it (ADR-0092)."""
    path = tmp_path / "run.jsonl.gz"
    path.write_bytes(gzip.compress(GOLDEN_FILE.read_bytes()))

    assert repr(read_recording(path)) == repr(GOLDEN_RECORDING)


@pytest.mark.parametrize("damage", ["cut off", "an invalid block", "not gzip"])
def test_a_damaged_compressed_recording_is_refused(tmp_path: Path, damage: str) -> None:
    """gzip's EOFError, BadGzipFile and zlib.error come out as ValueError, as for any bad recording."""
    data = gzip.compress(GOLDEN_FILE.read_bytes())
    damaged = {
        "cut off": data[:-12],
        "an invalid block": data[:10] + b"\x07" + data[11:],  # the first block's type set to the reserved one
        "not gzip": GOLDEN_FILE.read_bytes(),
    }[damage]
    path = tmp_path / "run.jsonl.gz"
    path.write_bytes(damaged)

    with pytest.raises(ValueError, match="Not a whole gzip file"):
        read_recording(path)


def test_todays_code_writes_the_golden_files_data_byte_for_byte() -> None:
    """A failure here is a format change: bump FORMAT_VERSION, and replace the golden file (ADR-0089)."""
    assert golden_lines() == golden_text().split("\n")


def as_the_tick_step_gives_it(recorded: RecordedJudgedRequest) -> JudgedRequest:
    """The judged request a recorded one came from."""
    assert not isinstance(recorded.request, RecordedTakeOff | RecordedLand)
    return JudgedRequest(recorded.request, as_judged(recorded.verdict))


def as_judged(verdict: RecordedVerdict) -> Verdict:
    """The verdict a recorded one came from. The recording doesn't have the phase a movement starts."""
    if isinstance(verdict, RecordedRefused):
        return Refused(as_broken_rules(verdict.broken_rules))
    match verdict.command:
        case Arm() | StopMotors() | ResetEstimate() | Chirp() | Tone() | Silence():
            return ApprovedPlainCommand(verdict.command)
        case None:
            raise AssertionError("only a converted recording has no command")
        case _:
            return ApprovedFlightCommand(verdict.command, phase=None)


def as_broken_rules(broken_rules: tuple[RecordedBrokenRule, ...]) -> tuple[BrokenRule, ...]:
    return tuple(BrokenRule(SafetyRule(broken_rule.rule), broken_rule.message) for broken_rule in broken_rules)


def test_the_recorder_writes_the_golden_files_lines_byte_for_byte(tmp_path: Path) -> None:
    """Only ticks 0 to 2, since a run records only its first flight end reason."""
    path = tmp_path / "run.jsonl"
    recorder = Recorder(GOLDEN_HEADER.adapter, GOLDEN_HEADER.arguments)
    recorder.start(path, GOLDEN_HEADER.program, GOLDEN_HEADER.code_version, GOLDEN_HEADER.tuning)
    for tick in GOLDEN_TICKS[:3]:
        if tick.snapshot is not None and tick.flight_state is not None:
            landing = tick.failsafe_landing
            recorder.record_tick(
                TickStepRecord(
                    tick.snapshot,
                    tick.flight_state,
                    tick.phase_end_reason,
                    tuple(Attempt(tuple(map(as_the_tick_step_gives_it, attempt))) for attempt in tick.attempts),
                    None if landing is None else as_the_tick_step_gives_it(landing),
                    as_broken_rules(tick.pre_check_failures),
                    tick.flight_end_reason,
                )
            )
        recorder.write_tick(tick.lateness, tick.work_time)
    recorder.finish(ConnectionError("the link is lost"))

    lines = golden_lines()
    assert path.read_bytes().decode("utf-8").split("\n") == lines[:4] + lines[-2:]


def test_the_golden_files_data_has_one_of_every_kind_a_run_can_record() -> None:
    """Each command request, verdict, command, movement command and phase type, phase and flight end reason, and range
    status, so a new one can't be left out of the golden file."""
    range_readings = [tick.snapshot.range_readings for tick in GOLDEN_TICKS if tick.snapshot is not None]
    range_statuses = {
        reading.value.status
        for readings in range_readings
        for reading in (readings.front, readings.back, readings.left, readings.right, readings.up, readings.down)
        if reading is not None
    }

    judged_requests = [judged for tick in GOLDEN_TICKS for attempt in tick.attempts for judged in attempt]
    verdicts = [judged.verdict for judged in judged_requests]
    flight_states = [tick.flight_state for tick in GOLDEN_TICKS if tick.flight_state is not None]
    latest_movements = [state.latest_movement for state in flight_states if state.latest_movement is not None]

    assert {type(judged.request) for judged in judged_requests} == classes_in(CommandRequest)
    assert {type(verdict) for verdict in verdicts} == classes_in(RecordedVerdict)
    commands = {type(verdict.command) for verdict in verdicts if isinstance(verdict, RecordedApproved)}
    assert commands == classes_in(DroneCommand)
    assert {type(movement.command) for movement in latest_movements} == classes_in(MovementCommand)
    assert {type(flight_state.phase) for flight_state in flight_states} == classes_in(FlightPhase)
    assert {tick.phase_end_reason for tick in GOLDEN_TICKS} == {*PhaseEndReason, None}
    assert {tick.flight_end_reason for tick in GOLDEN_TICKS} == {*FlightEndReason, None}
    assert range_statuses == set(RangeStatus)
