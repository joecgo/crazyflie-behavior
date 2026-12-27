"""A recording's format (ADR-0034, ADR-0087): each record to JSON and back, reading a recording, the golden file."""

import dataclasses
import gzip
import json
import math
import typing
from pathlib import Path

import pytest

from crazyflie_behavior.flight_state import (
    FinalDescent,
    FlightState,
    HighLevelClimb,
    HighLevelDescent,
    HighLevelMove,
    InitialClimb,
    LandingApproach,
    LevelSetpoint,
    MovementCommand,
    RelativeHighLevelMove,
    SentMovement,
    TakeOffAndLandingPhase,
    VelocitySetpoint,
)
from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.recording.encoding import (
    FORMAT_VERSION,
    CodeVersion,
    Json,
    LastLine,
    RecordedBrokenRule,
    RecordedError,
    RecordedRefused,
    RecordedTick,
    RecordedVerdict,
    Recording,
    RecordingHeader,
    RequestAndVerdict,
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
    encode_request,
    encode_snapshot,
    encode_tick,
    read_recording,
)
from crazyflie_behavior.recording.recorder import Recorder
from crazyflie_behavior.safety.requests import (
    Approved,
    Arm,
    BrokenRule,
    Chirp,
    Clamped,
    CommandRequest,
    Hover,
    Land,
    MoveTo,
    Refused,
    ResetEstimate,
    SafetyRule,
    SetVelocity,
    Silence,
    TakeOff,
    Tone,
    Verdict,
)
from crazyflie_behavior.safety.safety_layer import FlightEndReason, ReplacedRequest, SafetyEvents
from crazyflie_behavior.snapshot import DroneStatus, RangeReading, RangeReadings, RangeStatus, Snapshot, Stamped
from crazyflie_behavior.take_off_and_landing_events import TakeOffAndLandingEvent, TakeOffAndLandingEventKind

COMMAND_REQUESTS: list[CommandRequest] = [
    Arm(),
    TakeOff(0.4),
    Hover(),
    Land(),
    SetVelocity(Vector3(0.25, -0.5, 0.0)),
    MoveTo(Vector3(1.5, -0.25, 0.4), 2.0),
    Chirp(),
    Tone(440.0),
    Silence(),
    ResetEstimate(),
]
"""One of each command request type."""


def as_line(value: Json) -> str:
    """A value as the recorder writes it: standard JSON only, on one line with no spaces."""
    return json.dumps(value, allow_nan=False, separators=(",", ":"))


def through_json(value: Json) -> object:
    """A value as it comes back from a file."""
    return json.loads(as_line(value))


def full_snapshot() -> Snapshot:
    """A snapshot with every field set, each range status and both kinds of drone time."""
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
        previous_battery_voltage=Stamped(3.93, arrival_time=11.0, drone_time=None),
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
        phase=FinalDescent(is_level=True),
        latest_movement=SentMovement(
            LevelSetpoint(-0.25), first_sent_at=11.0, last_sent_at=12.45, highest_down_distance=0.625
        ),
        down_range_low_since=12.4,
        down_window_started_at=11.75,
        current_highest_down_distance=0.75,
        previous_highest_down_distance=0.875,
        last_down_distance_at=12.49,
    )


def full_tick(flight_end_reason: FlightEndReason | None = FlightEndReason.BEHAVIOR_DONE_IN_FLIGHT) -> RecordedTick:
    """A tick with every field set."""
    return RecordedTick(
        tick_number=7,
        snapshot=full_snapshot(),
        flight_state=full_flight_state(),
        requests=(
            RequestAndVerdict(Hover(), Approved()),
            RequestAndVerdict(
                SetVelocity(Vector3(0.5, 0.0, 0.0)),
                RecordedRefused((RecordedBrokenRule("steering_mode_unavailable", "no speed envelope yet"),)),
            ),
            RequestAndVerdict(MoveTo(Vector3(1.5, 0.5, 0.4)), Clamped(MoveTo(Vector3(1.5, 0.5, 0.4), 2.5))),
        ),
        pre_check_failures=(RecordedBrokenRule("low_battery", "battery at 3.10 V (land below 3.20 V)"),),
        replaced_requests=(ReplacedRequest("movement", Hover(), Land()),),
        take_off_and_landing_events=(
            TakeOffAndLandingEvent(TakeOffAndLandingEventKind.INITIAL_CLIMB_NO_FLOW, down_distance=0.42),
            TakeOffAndLandingEvent(TakeOffAndLandingEventKind.FINAL_DESCENT_STARTED_LEVEL, down_distance=0.42),
        ),
        flight_end_reason=flight_end_reason,
        lateness=0.0005,
        work_time=0.0021,
    )


def classes_in(alias: object) -> set[type]:
    """Every class in a type alias's union, through the aliases inside it."""
    if isinstance(alias, typing.TypeAliasType):
        return classes_in(alias.__value__)
    arguments = typing.get_args(alias)
    if not arguments:
        assert isinstance(alias, type)
        return {alias}
    classes: set[type] = set()
    for argument in arguments:
        classes |= classes_in(argument)
    return classes


def keys_that_arent_field_names(record: object, encoded: object, where: str) -> list[str]:
    """Where a record's JSON keys, but `kind` and `type`, aren't its field names, through every record inside it.

    A take-off and landing event's `kind` is a field too, which its line names under `kind` (ADR-0121)."""
    if dataclasses.is_dataclass(record) and not isinstance(record, type):
        assert isinstance(encoded, dict), where
        encoded_fields = typing.cast(dict[str, object], encoded)
        names = {field.name for field in dataclasses.fields(record)} - {"kind", "type"}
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


def test_every_command_request_type_has_an_example_here() -> None:
    """A new request type fails here until it has an example, so the next test covers its encoding."""
    assert {type(command_request) for command_request in COMMAND_REQUESTS} == classes_in(CommandRequest)


@pytest.mark.parametrize(
    "command_request", COMMAND_REQUESTS, ids=[type(request).__name__ for request in COMMAND_REQUESTS]
)
def test_each_command_request_comes_back_the_same(command_request: CommandRequest) -> None:
    assert decode_request(through_json(encode_request(command_request))) == command_request


def test_a_broken_rule_whose_name_this_code_doesnt_know_reads_back() -> None:
    """So a recording made after a new rule was added needs no new format version (ADR-0131)."""
    new_rule = RecordedBrokenRule("a_rule_added_later", "too close to the ceiling")
    refused = RequestAndVerdict(Hover(), RecordedRefused((new_rule,)))
    tick = dataclasses.replace(full_tick(), requests=(refused,), pre_check_failures=(new_rule,))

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
        *[(command_request, encode_request(command_request)) for command_request in COMMAND_REQUESTS],
        *[(tick, encode_tick(tick)) for tick in GOLDEN_TICKS],  # one of every phase, movement command and verdict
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
        ({"type": "hover", "height": 0.4}, "Expected the fields"),
        (["hover"], "Not a JSON object"),
    ],
    ids=["unknown type", "no type", "missing field", "unknown field", "not an object"],
)
def test_the_decoder_refuses_a_command_request_that_isnt_one(value: object, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        decode_request(value)


def test_the_decoder_refuses_a_clamped_verdict_that_holds_no_move() -> None:
    tick = encode_tick(full_tick())
    clamped = {"type": "clamped", "as_sent": {"type": "hover"}}
    not_a_move = {**tick, "requests": [{"request": {"type": "hover"}, "verdict": clamped}]}

    with pytest.raises(ValueError, match="Not a clamped move"):
        decode_tick(not_a_move)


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
    previous_battery_voltage=Stamped(3.88, arrival_time=30.0, drone_time=None),
    drone_status=Stamped(
        DroneStatus(is_armed=True, is_flying=True, is_crashed=False, is_tumbled=False, can_arm=False, is_locked=False),
        arrival_time=31.2,
        drone_time=18.4,
    ),
)
"""Every field set, each range status and both kinds of drone time."""

GOLDEN_SNAPSHOT_MISSING_OR_NON_FINITE = Snapshot(
    time=31.3,
    dt=0.05,
    position_estimate=Stamped(Vector3(math.nan, 0.25, 0.5), arrival_time=31.28, drone_time=18.55),
    velocity_estimate=Stamped(Vector3(0.0, 0.0, -math.inf), arrival_time=31.28, drone_time=18.55),
    velocity_uncertainty=Stamped(math.inf, arrival_time=31.27, drone_time=None),
    range_readings=RangeReadings(front=None, back=None, left=None, right=None, up=None, down=None),
    battery_voltage=None,
    previous_battery_voltage=None,
    drone_status=None,
)
"""Missing values, and each float that isn't finite."""

GOLDEN_FLIGHT_STATE = FlightState(
    flight_started_at=24.5,
    was_taken_over=True,
    motor_stop_sent_at=12.75,
    phase=HighLevelClimb(ends_at=31.5),
    latest_movement=SentMovement(
        HighLevelMove(Vector3(0.25, -0.125, 0.5), duration=2.5),
        first_sent_at=29.0,
        last_sent_at=31.2,
        highest_down_distance=0.625,
    ),
    down_range_low_since=31.0,
    down_window_started_at=30.5,
    current_highest_down_distance=0.75,
    previous_highest_down_distance=0.875,
    last_down_distance_at=31.24,
)
"""Every field set."""


def golden_flight_state_after(command: MovementCommand, phase: TakeOffAndLandingPhase = None) -> FlightState:
    """In a flight whose down range was never usable, after one movement command."""
    return FlightState(flight_started_at=24.5, phase=phase, latest_movement=SentMovement(command, 30.5, 31.0, None))


def refused(rule: str, message: str) -> RecordedRefused:
    return RecordedRefused((RecordedBrokenRule(rule, message),))


GOLDEN_TICKS = (
    RecordedTick(
        tick_number=0,
        snapshot=None,
        flight_state=None,
        requests=(),
        pre_check_failures=(),
        replaced_requests=(),
        take_off_and_landing_events=(),
        flight_end_reason=None,
        lateness=0.0,
        work_time=0.0031,
    ),
    RecordedTick(
        tick_number=1,
        snapshot=GOLDEN_SNAPSHOT,
        flight_state=GOLDEN_FLIGHT_STATE,
        requests=(
            RequestAndVerdict(Arm(), Approved()),
            RequestAndVerdict(TakeOff(0.5), Approved()),
            RequestAndVerdict(Hover(), Approved()),
            RequestAndVerdict(
                SetVelocity(Vector3(0.25, 0.0, -0.125)), refused("steering_mode_unavailable", "no speed envelope yet")
            ),
            RequestAndVerdict(MoveTo(Vector3(1.0, 0.5, 0.5)), Clamped(MoveTo(Vector3(1.0, 0.5, 0.5), 2.5))),
            RequestAndVerdict(MoveTo(Vector3(1.0, 0.5, 0.5), math.nan), Clamped(MoveTo(Vector3(1.0, 0.5, 0.5), 2.5))),
            RequestAndVerdict(
                MoveTo(Vector3(1.0, -0.5, 0.5), 4.0),
                RecordedRefused(
                    (
                        RecordedBrokenRule("taking_off", "the drone is taking off"),
                        RecordedBrokenRule("outside_flight_box", "the target is outside the flight box"),
                    )
                ),
            ),
            RequestAndVerdict(Land(), Approved()),
            RequestAndVerdict(Chirp(), Approved()),
            RequestAndVerdict(Tone(523.25), Approved()),
            RequestAndVerdict(Silence(), Approved()),
            RequestAndVerdict(ResetEstimate(), refused("already_flying", "may be flying: tilted 35°")),
        ),
        pre_check_failures=(),
        replaced_requests=(
            ReplacedRequest("movement", Hover(), MoveTo(Vector3(1.0, 0.5, 0.5), 2.5)),
            ReplacedRequest("buzzer", Chirp(), Tone(523.25)),
        ),
        take_off_and_landing_events=(
            TakeOffAndLandingEvent(TakeOffAndLandingEventKind.INITIAL_CLIMB_STARTED),
            TakeOffAndLandingEvent(
                TakeOffAndLandingEventKind.INITIAL_CLIMB_HANDED_OVER, down_distance=0.375, height=0.5
            ),
            TakeOffAndLandingEvent(TakeOffAndLandingEventKind.INITIAL_CLIMB_TIME_LIMIT_UP),
            TakeOffAndLandingEvent(
                TakeOffAndLandingEventKind.INITIAL_CLIMB_STALE_VELOCITY_UNCERTAINTY, velocity_uncertainty_age=0.375
            ),
            TakeOffAndLandingEvent(
                TakeOffAndLandingEventKind.INITIAL_CLIMB_NO_FLOW, down_distance=0.25, velocity_uncertainty=0.0625
            ),
            TakeOffAndLandingEvent(TakeOffAndLandingEventKind.INITIAL_CLIMB_NO_FLOW, down_distance=0.25),
            TakeOffAndLandingEvent(TakeOffAndLandingEventKind.LANDING_APPROACH_STARTED, height=0.25, duration=1.5),
            TakeOffAndLandingEvent(TakeOffAndLandingEventKind.LANDING_APPROACH_STARTED, duration=2.5),
            TakeOffAndLandingEvent(TakeOffAndLandingEventKind.LANDING_APPROACH_BACKUP_TIME_UP),
        ),
        flight_end_reason=None,
        lateness=0.0004,
        work_time=0.0027,
    ),
    RecordedTick(
        tick_number=2,
        snapshot=GOLDEN_SNAPSHOT_MISSING_OR_NON_FINITE,
        flight_state=golden_flight_state_after(LevelSetpoint(-0.25), FinalDescent(is_level=True)),
        requests=(),
        pre_check_failures=(
            RecordedBrokenRule("unusable_drone_status", "no drone status yet"),
            RecordedBrokenRule("unusable_position_estimate", "the position estimate isn't finite"),
        ),
        replaced_requests=(ReplacedRequest("movement", Hover(), Land()),),
        take_off_and_landing_events=(
            TakeOffAndLandingEvent(TakeOffAndLandingEventKind.FINAL_DESCENT_STARTED_LEVEL, down_distance=0.3125),
            TakeOffAndLandingEvent(TakeOffAndLandingEventKind.FINAL_DESCENT_STARTED_HIGH_LEVEL, duration=4.75),
            TakeOffAndLandingEvent(TakeOffAndLandingEventKind.TOUCHDOWN_CONFIRMED),
            TakeOffAndLandingEvent(TakeOffAndLandingEventKind.FINAL_DESCENT_TIME_LIMIT_UP),
            TakeOffAndLandingEvent(TakeOffAndLandingEventKind.LANDING_CANCELLED),
            TakeOffAndLandingEvent(TakeOffAndLandingEventKind.MOTOR_STOP_ENDED_PHASE),
            TakeOffAndLandingEvent(TakeOffAndLandingEventKind.EMERGENCY_STOP_ENDED_PHASE),
        ),
        flight_end_reason=FlightEndReason.PRE_CHECK_FAILED,
        lateness=0.0125,
        work_time=0.0019,
    ),
    RecordedTick(
        3,
        GOLDEN_SNAPSHOT,
        golden_flight_state_after(
            VelocitySetpoint(Vector3(0.25, 0.0, -0.125), yaw_rate_rad_per_s=0.5), InitialClimb(take_off_height=0.75)
        ),
        (),
        (),
        (),
        (),
        FlightEndReason.STOP_REQUEST,
        lateness=0.0,
        work_time=0.0022,
    ),
    RecordedTick(
        4,
        GOLDEN_SNAPSHOT,
        golden_flight_state_after(
            RelativeHighLevelMove(Vector3(0.0, 0.0, -0.5), duration=1.5), LandingApproach(ends_at=32.5)
        ),
        (),
        (),
        (),
        (),
        FlightEndReason.BEHAVIOR_DONE_IN_FLIGHT,
        lateness=0.0,
        work_time=0.0024,
    ),
    RecordedTick(
        5,
        GOLDEN_SNAPSHOT,
        golden_flight_state_after(HighLevelDescent(distance=1.25, duration=5.0), FinalDescent(is_level=False)),
        (),
        (),
        (),
        (),
        None,
        lateness=0.0,
        work_time=0.0023,
    ),
    RecordedTick(6, GOLDEN_SNAPSHOT, FlightState(), (), (), (), (), None, lateness=0.0, work_time=0.0021),
)
"""Every kind of tick line. Not a real run: a run records one flight end reason, and this holds each one. A phase may
stand beside a movement command it never sends."""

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


def as_the_safety_layer_gives_it(verdict: RecordedVerdict) -> Verdict:
    """The verdict a recorded one came from."""
    if isinstance(verdict, RecordedRefused):
        return Refused(as_broken_rules(verdict.broken_rules))
    return verdict


def as_broken_rules(broken_rules: tuple[RecordedBrokenRule, ...]) -> tuple[BrokenRule, ...]:
    return tuple(BrokenRule(SafetyRule(broken_rule.rule), broken_rule.message) for broken_rule in broken_rules)


def test_the_recorder_writes_the_golden_files_lines_byte_for_byte(tmp_path: Path) -> None:
    """Only ticks 0 to 2, since a run records only its first flight end reason."""
    path = tmp_path / "run.jsonl"
    recorder = Recorder(GOLDEN_HEADER.adapter, GOLDEN_HEADER.arguments)
    recorder.start(path, GOLDEN_HEADER.program, GOLDEN_HEADER.code_version, GOLDEN_HEADER.tuning)
    for tick in GOLDEN_TICKS[:3]:
        for answered in tick.requests:
            recorder.record_request(answered.request, as_the_safety_layer_gives_it(answered.verdict))
        if tick.snapshot is not None and tick.flight_state is not None:
            events = SafetyEvents(as_broken_rules(tick.pre_check_failures), tick.replaced_requests)
            recorder.record_tick(
                tick.snapshot, tick.flight_state, events, tick.take_off_and_landing_events, tick.flight_end_reason
            )
        recorder.write_tick(tick.lateness, tick.work_time)
    recorder.finish(ConnectionError("the link is lost"))

    lines = golden_lines()
    assert path.read_bytes().decode("utf-8").split("\n") == lines[:4] + lines[-2:]


def test_the_golden_files_data_has_one_of_every_kind_a_recording_can_hold() -> None:
    """Each command request, verdict, movement command and phase type, flight end reason, range status and event kind,
    so a new one can't be left out of the golden file."""
    range_readings = [tick.snapshot.range_readings for tick in GOLDEN_TICKS if tick.snapshot is not None]
    range_statuses = {
        reading.value.status
        for readings in range_readings
        for reading in (readings.front, readings.back, readings.left, readings.right, readings.up, readings.down)
        if reading is not None
    }

    answered_requests = [answered for tick in GOLDEN_TICKS for answered in tick.requests]
    flight_states = [tick.flight_state for tick in GOLDEN_TICKS if tick.flight_state is not None]

    assert {type(answered.request) for answered in answered_requests} == classes_in(CommandRequest)
    assert {type(answered.verdict) for answered in answered_requests} == classes_in(RecordedVerdict)
    assert {type(flight_state.phase) for flight_state in flight_states} == classes_in(TakeOffAndLandingPhase)
    assert {
        type(flight_state.latest_movement.command)
        for flight_state in flight_states
        if flight_state.latest_movement is not None
    } == classes_in(MovementCommand)
    assert {tick.flight_end_reason for tick in GOLDEN_TICKS} == {*FlightEndReason, None}
    assert range_statuses == set(RangeStatus)
    assert {event.kind for tick in GOLDEN_TICKS for event in tick.take_off_and_landing_events} == set(
        TakeOffAndLandingEventKind
    )
