"""The safety rules (ADR-0124): the safety pre-check and the judging of command requests."""

import math
from collections.abc import Callable
from dataclasses import replace
from typing import NamedTuple

import pytest
from tests.command_examples import (
    APPROACH_FLOOR,
    CLIMB_LEVEL,
    DESCEND_BLIND,
    DESCEND_LEVEL,
    HOVER,
    HOVER_BEFORE_LANDING,
    REQUEST_EXAMPLES,
    make_climb_to,
    make_take_off,
)
from tests.default_tuning import DECISION_TUNING, READING_LIMITS, SAFETY_TUNING, TAKE_OFF_AND_LANDING_TUNING
from tests.limit_test_helpers import limit_cases
from tests.safety.safety_test_helpers import (
    ARMED,
    FLYING,
    IN_A_BLIND_DESCENT,
    IN_FLIGHT,
    IN_THE_FINAL_DESCENT,
    IN_THE_HIGH_LEVEL_CLIMB,
    IN_THE_INITIAL_CLIMB,
    IN_THE_LANDING_APPROACH,
    IN_THE_LANDING_HOVER,
    JUST_TOOK_OFF,
    NO_FLIGHT,
    NOW,
    ON_THE_FLOOR,
    get_refusing_rules,
    get_rules,
    is_approved,
    snapshot,
    stamped,
    tick_context,
    with_down_range,
    with_estimate,
)
from tests.type_alias_helpers import classes_in, one_case_per_class_in

from crazyflie_behavior.drone_commands import (
    HighLevelDescent,
    HighLevelMove,
    LevelSetpoint,
    MovementCommand,
    RelativeHighLevelMove,
    StartTakeOff,
)
from crazyflie_behavior.flight_state import (
    FinalDescent,
    FlightPhase,
    FlightState,
    LandingHover,
    SentMovement,
    add_snapshot,
)
from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.safety.requests import (
    ApproachFloorRequest,
    ArmRequest,
    BrokenRule,
    ChirpRequest,
    ClimbLevelRequest,
    ClimbToRequest,
    CommandRequest,
    DescendBlindRequest,
    DescendLevelRequest,
    FlightEndReason,
    HoverBeforeLandingRequest,
    HoverRequest,
    LandingRequest,
    MoveToRequest,
    Refused,
    ResetEstimateRequest,
    SafetyRule,
    SetVelocityRequest,
    SilenceRequest,
    StopMotorsRequest,
    TakeOffRequest,
    Tone,
    ToneRequest,
)
from crazyflie_behavior.safety.rules import (
    compute_in_flight_velocity_uncertainty_limit,
    get_pre_check_failures,
    judge,
    judge_requests,
)
from crazyflie_behavior.safety.tick_context import TickContext
from crazyflie_behavior.snapshot import DroneStatus, RangeReading, RangeReadings, Snapshot, Stamped

# --- The safety pre-check ---------------------------------------------------------


LOW_BATTERY_FAILURE = (BrokenRule(SafetyRule.LOW_BATTERY, "battery at 3.19 V (land below 3.20 V)"),)
"""What the pre-check says about a battery 0.01 V below the low-battery limit."""


SNAPSHOT_WITH_AGE: dict[str, Callable[[float], Snapshot]] = {
    "position estimate": lambda age: snapshot(position_age=age),
    "drone status": lambda age: snapshot(status_age=age),
    "down range": lambda age: snapshot(down_age=age),
    "battery voltage": lambda age: snapshot(battery_age=age),
}
"""A snapshot where only the named value is `age` seconds old, and with the position estimate the velocity estimate."""


@pytest.mark.parametrize(
    ("name", "limit"),
    [
        ("position estimate", READING_LIMITS.stale_after),
        ("drone status", READING_LIMITS.stale_after),
        ("down range", READING_LIMITS.stale_after),
        ("battery voltage", SAFETY_TUNING.battery_stale_after),
    ],
)
def test_a_value_is_fresh_at_its_limit_and_stale_past_it(name: str, limit: float) -> None:
    snapshot_with_age = SNAPSHOT_WITH_AGE[name]

    failures = get_pre_check_failures(tick_context(snapshot_with_age(limit + 0.01)))

    assert get_pre_check_failures(tick_context(snapshot_with_age(limit))) == ()
    assert get_rules(failures) == [SafetyRule(f"unusable_{name.replace(' ', '_')}")]
    assert failures[0].message.startswith(f"{name} is ")


@pytest.mark.parametrize(
    "reading", [RangeReading.out_of_range(), RangeReading.invalid()], ids=["out of range", "invalid"]
)
def test_a_down_range_with_no_distance_passes_the_pre_check(reading: RangeReading) -> None:
    """Such a reading has arrived and is fresh, so it doesn't end the flight."""
    over_a_drop = with_down_range(snapshot(FLYING), reading)

    assert get_pre_check_failures(tick_context(over_a_drop)) == ()


def test_a_battery_below_the_low_battery_limit_fails() -> None:
    assert get_pre_check_failures(tick_context(snapshot(battery_voltage=SAFETY_TUNING.low_battery_voltage))) == ()
    assert (
        get_pre_check_failures(tick_context(snapshot(battery_voltage=SAFETY_TUNING.low_battery_voltage - 0.01)))
        == LOW_BATTERY_FAILURE
    )


CHARGED = SAFETY_TUNING.low_battery_voltage
"""Volts: at the limit, so not low."""
LOW = CHARGED - 0.01


@pytest.mark.parametrize(
    ("voltages", "is_low"),
    [
        ([LOW], True),
        ([CHARGED, LOW], False),
        ([CHARGED, LOW, LOW], True),
        ([LOW, CHARGED], False),
        ([LOW, CHARGED, LOW], False),
        ([CHARGED, math.nan, LOW], True),
        ([CHARGED, math.inf, LOW], True),
        ([CHARGED, math.nan, CHARGED], False),
    ],
    ids=["first", "one", "two", "good again", "one after a good one", "after NaN", "after infinity", "good after NaN"],
)
@pytest.mark.parametrize("snapshots_per_reading", [1, 20])
def test_the_battery_is_low_on_a_second_low_report_or_a_first_one(
    voltages: list[float], is_low: bool, snapshots_per_reading: int
) -> None:
    """One low reading may only be a sag (ADR-0069). A reading comes once a second, so it's in many snapshots and still
    counts once."""
    flight_state = NO_FLIGHT
    failures: tuple[BrokenRule, ...] = ()
    for second, voltage in enumerate(voltages):
        for tick_number in range(snapshots_per_reading):
            time = second + tick_number / snapshots_per_reading
            reading = replace(
                snapshot(), time=time, battery_voltage=Stamped(voltage, arrival_time=float(second), drone_time=None)
            )
            flight_state = add_snapshot(
                flight_state, reading, READING_LIMITS, TAKE_OFF_AND_LANDING_TUNING, SAFETY_TUNING.low_battery_voltage
            )
            failures = get_pre_check_failures(tick_context(reading, flight_state))

    assert (SafetyRule.LOW_BATTERY in get_rules(failures)) == is_low


def test_a_crashed_drone_fails() -> None:
    assert get_pre_check_failures(tick_context(snapshot(replace(FLYING, is_crashed=True)))) == (
        BrokenRule(SafetyRule.CRASHED, "the drone reports a crash"),
    )


def test_a_tumbled_drone_fails() -> None:
    assert get_pre_check_failures(tick_context(snapshot(replace(FLYING, is_tumbled=True)))) == (
        BrokenRule(SafetyRule.TUMBLED, "the drone reports it has tumbled"),
    )


# --- Judging command requests ------------------------------------------------------


def with_the_floor_below(base: Snapshot) -> Snapshot:
    """The down range reads the floor, so on a drone that says it's flying, only the drone status can refuse."""
    return with_down_range(base, RangeReading.at_distance(0.0))


BEFORE_THE_STATUS_SHOWS_IT = tick_context(snapshot(ARMED), JUST_TOOK_OFF)
"""Right after a take-off was sent: only our own flight state knows the drone may be in the air."""


def test_arming_is_approved_on_the_floor_only() -> None:
    assert is_approved(judge(ArmRequest(), tick_context(snapshot(ON_THE_FLOOR)), None))
    assert judge(ArmRequest(), tick_context(snapshot(FLYING)), None) == Refused(
        (BrokenRule(SafetyRule.ALREADY_FLYING, "the drone is already flying"),)
    )
    assert get_refusing_rules(judge(ArmRequest(), BEFORE_THE_STATUS_SHOWS_IT, None)) == [SafetyRule.ALREADY_FLYING]


def test_taking_off_needs_an_armed_drone_on_the_floor() -> None:
    assert is_approved(judge(make_take_off(0.5), tick_context(snapshot(ARMED)), None))
    assert judge(make_take_off(0.5), tick_context(snapshot(ON_THE_FLOOR)), None) == Refused(
        (BrokenRule(SafetyRule.NOT_ARMED, "the drone isn't armed"),)
    )
    # Our code knows nothing of a flight it didn't start, so there the status decides alone.
    flying = tick_context(with_the_floor_below(snapshot(FLYING)), NO_FLIGHT)
    assert get_refusing_rules(judge(make_take_off(0.5), flying, None)) == [SafetyRule.ALREADY_FLYING]
    assert get_refusing_rules(judge(make_take_off(0.5), BEFORE_THE_STATUS_SHOWS_IT, None)) == [
        SafetyRule.ALREADY_FLYING
    ]


BELOW_THE_TAKE_OFF_LIMIT = Refused(
    (BrokenRule(SafetyRule.BATTERY_BELOW_TAKE_OFF_LIMIT, "battery at 3.61 V (take off from 3.62 V)"),)
)
"""The verdict on a take-off with the battery 0.01 V below the take-off limit."""


def test_a_take_off_is_approved_at_the_take_off_voltage_and_refused_below_it() -> None:
    at_the_limit = snapshot(ARMED, battery_voltage=SAFETY_TUNING.take_off_battery_voltage)
    below_it = snapshot(ARMED, battery_voltage=SAFETY_TUNING.take_off_battery_voltage - 0.01)

    assert is_approved(judge(make_take_off(0.5), tick_context(at_the_limit), None))
    assert judge(make_take_off(0.5), tick_context(below_it), None) == BELOW_THE_TAKE_OFF_LIMIT


@pytest.mark.parametrize("voltage", [math.nan, math.inf])
def test_a_take_off_is_refused_on_a_battery_voltage_that_isnt_finite(voltage: float) -> None:
    assert judge(make_take_off(0.5), tick_context(snapshot(ARMED, battery_voltage=voltage)), None) == Refused(
        (BrokenRule(SafetyRule.UNUSABLE_BATTERY_VOLTAGE, f"battery voltage isn't finite: {voltage} V"),)
    )


@pytest.mark.parametrize("command_request", [ArmRequest(), HOVER])
def test_only_a_take_off_is_judged_on_the_battery_voltage(command_request: CommandRequest) -> None:
    status = ON_THE_FLOOR if isinstance(command_request, ArmRequest) else FLYING
    low_battery = snapshot(status, battery_voltage=SAFETY_TUNING.low_battery_voltage - 0.5)

    assert is_approved(judge(command_request, tick_context(low_battery), None))


def test_a_velocity_request_is_refused_until_steering_mode_has_a_speed_envelope() -> None:
    message = "steering mode waits for its speed envelope (backlog #211)"

    assert judge(SetVelocityRequest(Vector3(0.1, 0.0, 0.0)), tick_context(snapshot(FLYING)), None) == Refused(
        (BrokenRule(SafetyRule.STEERING_MODE_UNAVAILABLE, message),)
    )


@pytest.mark.parametrize(
    ("command_request", "missing"),
    [
        (ArmRequest(), "drone_status"),
        (make_take_off(0.5), "drone_status"),
        (ResetEstimateRequest(), "drone_status"),
        (make_take_off(0.5), "position_estimate"),
        (make_take_off(0.5), "battery_voltage"),
        (MoveToRequest(Vector3(1.0, 0.0, 0.5)), "position_estimate"),
    ],
)
def test_a_request_is_refused_while_a_value_its_rules_need_is_missing(
    command_request: CommandRequest, missing: str
) -> None:
    """The refusal names the missing value itself, once, whichever rules need it (ADR-0124)."""
    is_move = isinstance(command_request, MoveToRequest)
    complete = snapshot(FLYING if is_move else ARMED)
    incomplete = replace(complete, **{missing: None})
    flight_state = IN_FLIGHT if is_move else NO_FLIGHT

    assert get_refusing_rules(judge(command_request, tick_context(complete, flight_state), None)) == []
    assert judge(command_request, tick_context(incomplete, flight_state), None) == Refused(
        (BrokenRule(SafetyRule(f"unusable_{missing}"), f"no {missing.replace('_', ' ')} yet"),)
    )


def test_a_nan_position_estimate_is_reported_as_unusable_not_as_off_the_reset_point() -> None:
    not_a_number = with_estimate(snapshot(ARMED), position=Vector3(math.nan, 0.0, 0.0))

    verdict = judge(make_take_off(0.5), tick_context(not_a_number), None)

    assert get_refusing_rules(verdict) == [SafetyRule.UNUSABLE_POSITION_ESTIMATE]


OUTSIDE_THE_FLIGHT_BOX = Vector3(SAFETY_TUNING.flight_box_max_x + 0.5, 0.0, 0.5)


@pytest.mark.parametrize(
    ("command_request", "status", "flight_state", "rules"),
    [
        (
            make_take_off(0.5),
            replace(ON_THE_FLOOR, is_flying=True),
            IN_FLIGHT,
            [SafetyRule.NOT_ARMED, SafetyRule.ALREADY_FLYING, SafetyRule.NO_FLOOR_READING],
        ),
        (
            MoveToRequest(OUTSIDE_THE_FLIGHT_BOX),
            FLYING,
            IN_THE_INITIAL_CLIMB,
            [SafetyRule.TAKING_OFF, SafetyRule.OUTSIDE_FLIGHT_BOX],
        ),
    ],
    ids=["a take-off", "a move"],
)
def test_a_refusal_gives_every_rule_the_request_breaks(
    command_request: CommandRequest, status: DroneStatus, flight_state: FlightState, rules: list[SafetyRule]
) -> None:
    """So a behavior can tell whether asking for something else would help."""
    verdict = judge(command_request, tick_context(snapshot(status), flight_state), None)

    assert get_refusing_rules(verdict) == rules


# --- Judging a move (ADR-0123, ADR-0126) ----------------------------------------------

TARGET = Vector3(0.4, 0.4, 0.7)
"""Inside the flight box."""


@pytest.mark.parametrize(
    ("flight_state", "target", "rule"),
    [
        (NO_FLIGHT, TARGET, SafetyRule.NOT_FLYING),
        (IN_THE_INITIAL_CLIMB, TARGET, SafetyRule.TAKING_OFF),
        (IN_THE_HIGH_LEVEL_CLIMB, TARGET, SafetyRule.TAKING_OFF),
        (IN_FLIGHT, replace(TARGET, x=math.nan), SafetyRule.TARGET_NOT_FINITE),
        (IN_FLIGHT, replace(TARGET, z=math.inf), SafetyRule.TARGET_NOT_FINITE),
    ],
    ids=[
        "on the floor",
        "initial climb",
        "high-level climb",
        "NaN target",
        "infinite target",
    ],
)
def test_a_move_is_refused_with_the_one_rule_it_breaks(
    flight_state: FlightState, target: Vector3, rule: SafetyRule
) -> None:
    """The drone status says flying in every case, as it does for 2 s after the motors stop, so on the floor it can't
    decide alone."""
    verdict = judge(MoveToRequest(target), tick_context(snapshot(FLYING), flight_state), None)

    assert get_refusing_rules(verdict) == [rule]


@pytest.mark.parametrize(("past_the_edge", "is_outside"), limit_cases(0.0, step=0.01))
@pytest.mark.parametrize(
    ("axis", "edge", "outward"),
    [
        ("x", SAFETY_TUNING.flight_box_min_x, -1.0),
        ("x", SAFETY_TUNING.flight_box_max_x, 1.0),
        ("y", SAFETY_TUNING.flight_box_min_y, -1.0),
        ("y", SAFETY_TUNING.flight_box_max_y, 1.0),
        ("z", SAFETY_TUNING.flight_box_min_height, -1.0),
        ("z", SAFETY_TUNING.flight_box_max_height, 1.0),
    ],
    ids=["min x", "max x", "min y", "max y", "min height", "max height"],
)
def test_a_move_is_refused_past_each_edge_of_the_flight_box(
    axis: str, edge: float, outward: float, past_the_edge: float, is_outside: bool
) -> None:
    target = replace(TARGET, **{axis: edge + outward * past_the_edge})

    verdict = judge(MoveToRequest(target), tick_context(snapshot(FLYING)), None)

    assert get_refusing_rules(verdict) == ([SafetyRule.OUTSIDE_FLIGHT_BOX] if is_outside else [])


# --- Judging the steps of a climb and a landing -----------------------------------------

IN_THE_BAD_FLOW_ZONE = with_down_range(snapshot(FLYING), RangeReading.at_distance(0.1))
HIGH_ENOUGH = snapshot(FLYING)
"""High enough to end an initial climb, with flow."""
LONG_AGO = NOW - 60.0
"""Past every time limit of a flight phase."""


def with_latest_movement(
    flight_state: FlightState, command: MovementCommand, sent_for: FlightPhase, sent_at: float
) -> FlightState:
    movement = SentMovement(command, sent_for, sent_at, sent_at, highest_down_distance=None)
    return replace(flight_state, latest_movement=movement)


LEVEL_DESCENT = LevelSetpoint(-TAKE_OFF_AND_LANDING_TUNING.final_descent_speed)
DESCENDING = with_latest_movement(IN_THE_FINAL_DESCENT, LEVEL_DESCENT, FinalDescent(is_level=True), NOW - 1.0)
OUT_OF_TIME = with_latest_movement(IN_THE_FINAL_DESCENT, LEVEL_DESCENT, FinalDescent(is_level=True), LONG_AGO)


@pytest.mark.parametrize(
    ("command_request", "flight_state", "tick_snapshot", "rule"),
    [
        (CLIMB_LEVEL, IN_THE_LANDING_APPROACH, IN_THE_BAD_FLOW_ZONE, SafetyRule.NOT_IN_INITIAL_CLIMB),
        (CLIMB_LEVEL, IN_THE_INITIAL_CLIMB, HIGH_ENOUGH, SafetyRule.CLIMB_OVER),
        (
            CLIMB_LEVEL,
            replace(IN_THE_INITIAL_CLIMB, flight_started_at=LONG_AGO),
            IN_THE_BAD_FLOW_ZONE,
            SafetyRule.CLIMB_OVER,
        ),
        (make_climb_to(0.5), IN_THE_HIGH_LEVEL_CLIMB, HIGH_ENOUGH, SafetyRule.NOT_IN_INITIAL_CLIMB),
        (make_climb_to(0.5), IN_THE_INITIAL_CLIMB, IN_THE_BAD_FLOW_ZONE, SafetyRule.CLIMB_NOT_DONE),
        (
            make_climb_to(0.5),
            replace(IN_THE_INITIAL_CLIMB, flight_started_at=LONG_AGO),
            HIGH_ENOUGH,
            SafetyRule.CLIMB_NOT_DONE,
        ),
        (APPROACH_FLOOR, IN_THE_INITIAL_CLIMB, IN_THE_BAD_FLOW_ZONE, SafetyRule.IN_INITIAL_CLIMB),
        (DESCEND_BLIND, IN_A_BLIND_DESCENT, HIGH_ENOUGH, SafetyRule.ALREADY_DESCENDING),
        (HOVER, IN_THE_INITIAL_CLIMB, IN_THE_BAD_FLOW_ZONE, SafetyRule.TAKING_OFF),
        (HOVER_BEFORE_LANDING, IN_THE_HIGH_LEVEL_CLIMB, HIGH_ENOUGH, SafetyRule.TAKING_OFF),
        # The drone status says flying, as it does for 2 s after the motors stop.
        *(
            (request, NO_FLIGHT, HIGH_ENOUGH, SafetyRule.NOT_FLYING)
            for request in (HOVER, HOVER_BEFORE_LANDING, APPROACH_FLOOR, DESCEND_LEVEL, DESCEND_BLIND)
        ),
    ],
    ids=str,
)
def test_each_step_of_a_climb_or_a_descent_is_refused_outside_its_phase(
    command_request: CommandRequest, flight_state: FlightState, tick_snapshot: Snapshot, rule: SafetyRule
) -> None:
    """Where each one is approved is in `test_approved_commands.py`."""
    verdict = judge(command_request, tick_context(tick_snapshot, flight_state), None)

    assert get_refusing_rules(verdict) == [rule]


@pytest.mark.parametrize(
    "command_request", [HOVER, HOVER_BEFORE_LANDING, MoveToRequest(TARGET), APPROACH_FLOOR], ids=str
)
@pytest.mark.parametrize(
    ("flight_state", "is_hover_done"),
    [
        (IN_THE_LANDING_HOVER, False),
        (replace(IN_THE_LANDING_HOVER, phase=LandingHover(ends_at=NOW)), True),
        (IN_THE_LANDING_APPROACH, False),
        (IN_THE_FINAL_DESCENT, False),
    ],
    ids=["landing hover", "a landing hover that's done", "landing approach", "final descent"],
)
def test_during_a_landing_a_hover_a_move_and_a_second_approach_are_refused(
    command_request: CommandRequest, flight_state: FlightState, is_hover_done: bool
) -> None:
    """A hover or a move would end the landing, and a second landing hover could follow the first for good. Only the
    approach may follow a hover that's done."""
    verdict = judge(command_request, tick_context(snapshot(FLYING), flight_state), None)

    is_next_step = is_hover_done and isinstance(command_request, ApproachFloorRequest)
    assert get_refusing_rules(verdict) == ([] if is_next_step else [SafetyRule.LANDING])


@pytest.mark.parametrize(
    ("flight_state", "status", "may_stop"),
    [
        (NO_FLIGHT, FLYING, True),
        (IN_FLIGHT, ARMED, True),
        (JUST_TOOK_OFF, ARMED, False),
        (IN_FLIGHT, FLYING, False),
        (IN_THE_INITIAL_CLIMB, FLYING, False),
        (IN_THE_LANDING_APPROACH, FLYING, False),
        (DESCENDING, FLYING, False),
        (OUT_OF_TIME, FLYING, True),
        (replace(DESCENDING, down_range_low_since=NOW - 1.0), FLYING, True),
        # The descent's send raised, so the phase never became the final descent: it may never have started.
        (
            with_latest_movement(
                IN_THE_LANDING_APPROACH,
                HighLevelDescent(distance=2.0, duration=5.0),
                FinalDescent(is_level=False),
                LONG_AGO,
            ),
            FLYING,
            False,
        ),
    ],
    ids=[
        "no flight",
        "came down by itself",
        "take-off grace",
        "cruise",
        "initial climb",
        "landing approach",
        "still descending",
        "out of time",
        "touchdown",
        "a blind descent whose send raised",
    ],
)
def test_a_motor_stop_is_refused_in_flight_until_touchdown_or_the_time_limit(
    flight_state: FlightState, status: DroneStatus, may_stop: bool
) -> None:
    verdict = judge(StopMotorsRequest(), tick_context(snapshot(status), flight_state), None)

    assert get_refusing_rules(verdict) == ([] if may_stop else [SafetyRule.TOUCHDOWN_NOT_CONFIRMED])


NOTHING_ARRIVED = Snapshot(
    time=NOW,
    dt=0.05,
    position_estimate=None,
    velocity_estimate=None,
    velocity_uncertainty=None,
    range_readings=RangeReadings(None, None, None, None, None, None),
    battery_voltage=None,
    drone_status=None,
)
EVERYTHING_IS_STALE = snapshot(
    ARMED, position_age=60.0, status_age=60.0, down_age=60.0, battery_age=60.0, velocity_uncertainty_age=60.0
)


@pytest.mark.parametrize("step_type", one_case_per_class_in(LandingRequest))
@pytest.mark.parametrize("unusable", [NOTHING_ARRIVED, EVERYTHING_IS_STALE], ids=["missing", "stale"])
def test_each_landing_step_is_approved_with_a_missing_or_stale_value(step_type: type, unusable: Snapshot) -> None:
    """The failsafe landing starts because a value is unusable, so no landing step may need one."""
    flight_state = OUT_OF_TIME if step_type is StopMotorsRequest else IN_FLIGHT

    verdict = judge(REQUEST_EXAMPLES[step_type], tick_context(unusable, flight_state), FlightEndReason.PRE_CHECK_FAILED)

    assert get_refusing_rules(verdict) == []


def test_the_landing_requests_are_the_steps_of_a_landing_and_the_motor_stop() -> None:
    """After a flight end the safety rules approve exactly these, so one that's added by mistake could keep the drone in
    the air."""
    assert classes_in(LandingRequest) == {
        HoverBeforeLandingRequest,
        ApproachFloorRequest,
        DescendLevelRequest,
        DescendBlindRequest,
        StopMotorsRequest,
    }


@pytest.mark.parametrize("request_type", one_case_per_class_in(CommandRequest))
def test_after_a_flight_end_only_a_landing_step_or_the_motor_stop_is_approved(request_type: type) -> None:
    command_request = REQUEST_EXAMPLES[request_type]
    tick = tick_context(snapshot(FLYING))
    during_the_flight = get_refusing_rules(judge(command_request, tick, None))

    after_the_flight = get_refusing_rules(judge(command_request, tick, FlightEndReason.STOP_REQUEST))

    is_landing_step = request_type in classes_in(LandingRequest)
    assert after_the_flight == ([] if is_landing_step else [SafetyRule.FLIGHT_OVER]) + during_the_flight


# --- The flight box and a climb ---------------------------------------------------------


@pytest.mark.parametrize(("past_the_edge", "is_outside"), limit_cases(0.0, step=0.01))
@pytest.mark.parametrize(
    ("edge", "outward"),
    [(SAFETY_TUNING.flight_box_min_height, -1.0), (SAFETY_TUNING.flight_box_max_height, 1.0)],
    ids=["min height", "max height"],
)
@pytest.mark.parametrize(
    ("make_request", "tick"),
    [(make_take_off, tick_context(snapshot(ARMED))), (make_climb_to, tick_context(HIGH_ENOUGH, IN_THE_INITIAL_CLIMB))],
    ids=["take-off", "climb"],
)
def test_a_take_off_and_a_climb_stay_inside_the_flight_boxs_height_range(
    make_request: Callable[[float], CommandRequest],
    tick: TickContext,
    edge: float,
    outward: float,
    past_the_edge: float,
    is_outside: bool,
) -> None:
    verdict = judge(make_request(edge + outward * past_the_edge), tick, None)

    assert get_refusing_rules(verdict) == ([SafetyRule.OUTSIDE_FLIGHT_BOX] if is_outside else [])


@pytest.mark.parametrize("offset", [Vector3(-0.01, 0.0, 0.0), Vector3(0.0, -0.01, 0.0)], ids=["behind", "beside"])
def test_a_climb_is_approved_a_little_behind_or_beside_the_launch_point(offset: Vector3) -> None:
    """The launch point is a corner of the flight box, so a small drift puts the drone outside it."""
    beside_the_box = with_estimate(HIGH_ENOUGH, position=Vector3(0.0, 0.0, 0.15) + offset)

    assert is_approved(judge(make_climb_to(0.5, offset), tick_context(beside_the_box, IN_THE_INITIAL_CLIMB), None))


# --- The command in a hover or in a step of a climb or a landing -------------------------

TUNING = TAKE_OFF_AND_LANDING_TUNING
ON_ITS_WAY_UP = tick_context(IN_THE_BAD_FLOW_ZONE, IN_THE_INITIAL_CLIMB)
END_OF_THE_INITIAL_CLIMB = tick_context(HIGH_ENOUGH, IN_THE_INITIAL_CLIMB)
CRUISING = tick_context(HIGH_ENOUGH, IN_FLIGHT)
"""At (0, 0, 0.5)."""
TIME_LIMIT_WHEN_UNKNOWN = TUNING.height_if_unknown / TUNING.final_descent_speed + TUNING.final_descent_time_margin
"""Seconds: the final descent's time limit when no down range distance says how high the drone is."""


def take_off_at(speed: float) -> TakeOffRequest:
    return TakeOffRequest(0.5, StartTakeOff(speed))


def climb_level_at(speed: float) -> ClimbLevelRequest:
    return ClimbLevelRequest(LevelSetpoint(speed))


@pytest.mark.parametrize(
    ("make_request", "tick"),
    [
        (take_off_at, tick_context(snapshot(ARMED))),
        (climb_level_at, ON_ITS_WAY_UP),
    ],
    ids=["take-off", "level climb"],
)
@pytest.mark.parametrize(
    ("speed", "is_wrong"),
    [
        *limit_cases(TUNING.initial_climb_speed, step=0.01),
        pytest.param(0.0, True, id="not moving"),
        pytest.param(-0.1, True, id="down"),
        pytest.param(math.nan, True, id="NaN"),
    ],
)
def test_the_initial_climb_goes_up_no_faster_than_its_tuning_value(
    make_request: Callable[[float], CommandRequest], tick: TickContext, speed: float, is_wrong: bool
) -> None:
    rules = get_refusing_rules(judge(make_request(speed), tick, None))

    assert rules == ([SafetyRule.WRONG_CLIMB_SPEED] if is_wrong else [])


@pytest.mark.parametrize("change", [-0.01, 0.0, 0.01, math.nan], ids=["faster", "exact", "slower", "NaN"])
def test_the_final_descent_goes_at_exactly_its_speed(change: float) -> None:
    """The time limit that stops the motors depends on it, so a slower one could stop them in the air."""
    speed = -TUNING.final_descent_speed + change
    in_an_approach = tick_context(IN_THE_BAD_FLOW_ZONE, IN_THE_LANDING_APPROACH)

    level = judge(DescendLevelRequest(LevelSetpoint(speed)), in_an_approach, None)
    blind = judge(DescendBlindRequest(HighLevelDescent(-speed * 10.0, 10.0)), in_an_approach, None)

    expected = [] if change == 0.0 else [SafetyRule.WRONG_DESCENT_SPEED]
    assert get_refusing_rules(level) == expected
    assert get_refusing_rules(blind) == expected


@pytest.mark.parametrize(
    ("duration", "is_refused"),
    [
        # The height is unknown, so the time limit is from `height_if_unknown`.
        pytest.param(TIME_LIMIT_WHEN_UNKNOWN - 0.01, True, id="just under"),
        pytest.param(TIME_LIMIT_WHEN_UNKNOWN, False, id="at the limit"),
        pytest.param(TIME_LIMIT_WHEN_UNKNOWN + 0.01, False, id="just over"),
        pytest.param(math.inf, True, id="for ever"),
    ],
)
def test_a_blind_descent_lasts_until_the_final_descents_time_limit(duration: float, is_refused: bool) -> None:
    descent = HighLevelDescent(TUNING.final_descent_speed * duration, duration)

    rules = get_refusing_rules(judge(DescendBlindRequest(descent), CRUISING, None))

    assert rules == ([SafetyRule.BLIND_DESCENT_TOO_SHORT] if is_refused else [])


type _Move = HighLevelMove | RelativeHighLevelMove


class Step(NamedTuple):
    make_request: Callable[[_Move], CommandRequest]
    tick: TickContext
    direction: float
    """1 for up, -1 for down."""


CLIMB = Step(ClimbToRequest, END_OF_THE_INITIAL_CLIMB, 1.0)
APPROACH = Step(ApproachFloorRequest, CRUISING, -1.0)


def move_by(x: float, y: float, z: float, duration: float | None = None) -> HighLevelMove:
    """From (0, 0, 0.5), where the drone is in `CLIMB` and `APPROACH`. Without a `duration`, at the climb's and the
    approach's top speed."""
    if duration is None:
        duration = max(abs(z) / TUNING.landing_approach_speed, TUNING.min_move_duration)
    return HighLevelMove(Vector3(x, y, 0.5 + z), duration)


@pytest.mark.parametrize(
    ("step", "move", "rules"),
    [
        (CLIMB, move_by(0.0, 0.0, 0.25), []),
        (CLIMB, move_by(0.0, 0.0, -0.05), []),  # the estimate may read above the take-off height
        (CLIMB, move_by(0.01, 0.0, 0.25), [SafetyRule.MOVES_SIDEWAYS]),
        (CLIMB, move_by(0.0, -0.01, 0.25), [SafetyRule.MOVES_SIDEWAYS]),
        (CLIMB, move_by(math.nan, 0.0, 0.25), [SafetyRule.TARGET_NOT_FINITE]),
        (CLIMB, RelativeHighLevelMove(Vector3.ZERO, 1.0), []),
        (CLIMB, RelativeHighLevelMove(Vector3(0.0, 0.0, 0.25), 10.0), [SafetyRule.NOT_A_HOVER]),
        (APPROACH, move_by(0.0, 0.0, -0.25), []),
        (APPROACH, move_by(0.0, 0.0, 0.0), []),
        (APPROACH, move_by(0.0, 0.0, 0.01), [SafetyRule.LANDING_GOES_UP]),
        (APPROACH, move_by(0.01, 0.0, -0.25), [SafetyRule.MOVES_SIDEWAYS]),
        (APPROACH, move_by(0.0, 0.0, -math.inf), [SafetyRule.TARGET_NOT_FINITE]),
        (APPROACH, RelativeHighLevelMove(Vector3(0.0, 0.0, -0.3), 1.0), []),
        (APPROACH, RelativeHighLevelMove(Vector3(0.0, 0.0, 0.01), 0.5), [SafetyRule.LANDING_GOES_UP]),
        (APPROACH, RelativeHighLevelMove(Vector3(0.0, 0.01, -0.3), 1.0), [SafetyRule.MOVES_SIDEWAYS]),
    ],
)
def test_a_climb_and_a_landing_approach_go_straight_and_an_approach_never_up(
    step: Step, move: _Move, rules: list[SafetyRule]
) -> None:
    make_request, tick, _ = step

    assert get_refusing_rules(judge(make_request(move), tick, None)) == rules


@pytest.mark.parametrize("step", [CLIMB, APPROACH], ids=["climb", "approach"])
@pytest.mark.parametrize(
    "estimate", [None, stamped(Vector3(0.0, 0.0, math.nan), 0.0)], ids=["no estimate", "NaN estimate"]
)
def test_a_step_to_a_height_is_refused_when_nothing_says_where_the_drone_is(
    step: Step, estimate: Stamped[Vector3] | None
) -> None:
    """It could go sideways or up. `get_next_landing_request` then asks for a distance down."""
    make_request, tick, direction = step
    lost = replace(tick, snapshot=replace(tick.snapshot, position_estimate=estimate))

    rules = get_refusing_rules(judge(make_request(move_by(0.0, 0.0, direction * 0.25)), lost, None))

    assert rules == [SafetyRule.UNUSABLE_POSITION_ESTIMATE]


@pytest.mark.parametrize("step", [CLIMB, APPROACH], ids=["climb", "approach"])
@pytest.mark.parametrize(
    ("distance", "duration", "is_refused"),
    [
        # 0.3 m at 0.3 m/s, then no distance at all in the shortest duration.
        pytest.param(0.3, 0.99, True, id="just too fast"),
        pytest.param(0.3, 1.0, False, id="at the fastest"),
        pytest.param(0.0, TUNING.min_move_duration - 0.01, True, id="just too short"),
        pytest.param(0.0, TUNING.min_move_duration, False, id="at the shortest"),
        pytest.param(0.3, -1.0, True, id="negative"),
        pytest.param(0.3, math.nan, True, id="NaN"),
        pytest.param(0.3, math.inf, True, id="never ends"),
    ],
)
def test_a_climb_and_a_landing_approach_have_a_top_speed_and_a_shortest_duration(
    step: Step, distance: float, duration: float, is_refused: bool
) -> None:
    make_request, tick, direction = step

    rules = get_refusing_rules(judge(make_request(move_by(0.0, 0.0, direction * distance, duration)), tick, None))

    assert rules == ([SafetyRule.MOVE_TOO_FAST] if is_refused else [])


def test_a_climb_and_a_landing_approach_each_have_their_own_top_speed() -> None:
    one_speed_each = replace(TUNING, take_off_height_speed=0.2, landing_approach_speed=0.4)
    tuning = replace(DECISION_TUNING, take_off_and_landing=one_speed_each)
    climb = judge(
        ClimbToRequest(move_by(0.0, 0.0, 0.3, duration=0.75)), replace(END_OF_THE_INITIAL_CLIMB, tuning=tuning), None
    )
    approach = judge(
        ApproachFloorRequest(move_by(0.0, 0.0, -0.3, duration=0.75)), replace(CRUISING, tuning=tuning), None
    )

    assert get_refusing_rules(climb) == [SafetyRule.MOVE_TOO_FAST]
    assert is_approved(approach)


@pytest.mark.parametrize("make_request", [HoverRequest, HoverBeforeLandingRequest], ids=["hover", "landing hover"])
@pytest.mark.parametrize(
    ("offset", "duration", "is_refused"),
    [
        (Vector3.ZERO, TUNING.hover_settle_duration - 0.01, True),
        (Vector3.ZERO, TUNING.hover_settle_duration, False),
        (Vector3.ZERO, math.nan, True),
        (Vector3.ZERO, math.inf, True),
        (Vector3(0.01, 0.0, 0.0), 1.0, True),
        (Vector3(0.0, 0.0, -0.01), 1.0, True),
        (Vector3(0.0, math.nan, 0.0), 1.0, True),
    ],
    ids=["just too short", "at the shortest", "NaN", "never ends", "sideways", "down", "NaN offset"],
)
def test_a_hover_goes_nowhere_and_lasts_long_enough_to_settle(
    make_request: Callable[[RelativeHighLevelMove], CommandRequest], offset: Vector3, duration: float, is_refused: bool
) -> None:
    rules = get_refusing_rules(judge(make_request(RelativeHighLevelMove(offset, duration)), CRUISING, None))

    assert rules == ([SafetyRule.NOT_A_HOVER] if is_refused else [])


def hover_before_landing_for(duration: float) -> CommandRequest:
    return HoverBeforeLandingRequest(RelativeHighLevelMove(Vector3.ZERO, duration))


def approach_by(distance: float) -> Callable[[float], CommandRequest]:
    return lambda duration: ApproachFloorRequest(move_by(0.0, 0.0, -distance, duration))


def approach_without_an_estimate(duration: float) -> CommandRequest:
    return ApproachFloorRequest(RelativeHighLevelMove(Vector3(0.0, 0.0, -0.3), duration))


@pytest.mark.parametrize(
    ("make_request", "longest"),
    [
        (hover_before_landing_for, TUNING.hover_settle_duration),
        (approach_by(0.4), 0.4 / TUNING.landing_approach_speed),
        (approach_by(0.03), TUNING.min_move_duration),
        (approach_without_an_estimate, 0.3 / TUNING.landing_approach_speed),
    ],
    ids=["landing hover", "approach", "short approach", "approach without an estimate"],
)
def test_a_landing_hover_and_a_landing_approach_have_a_longest_duration(
    make_request: Callable[[float], CommandRequest], longest: float
) -> None:
    """The failsafe landing waits for one that's under way, so a long one would keep the drone in the air."""
    for duration, is_refused in ((longest, False), (longest + 0.01, True), (600.0, True)):
        rules = get_refusing_rules(judge(make_request(duration), CRUISING, None))
        assert rules == ([SafetyRule.LANDING_STEP_TOO_LONG] if is_refused else [])


def test_a_hover_and_a_climb_may_take_longer() -> None:
    """A landing doesn't wait for either."""
    hover = judge(HoverRequest(RelativeHighLevelMove(Vector3.ZERO, 600.0)), CRUISING, None)
    climb = judge(ClimbToRequest(move_by(0.0, 0.0, 0.3, duration=10.0)), END_OF_THE_INITIAL_CLIMB, None)

    assert is_approved(hover)
    assert is_approved(climb)


BLIND_DESCENT = HighLevelDescent(distance=3.0, duration=10.0)
DESCENDING_BLIND = with_latest_movement(IN_A_BLIND_DESCENT, BLIND_DESCENT, FinalDescent(is_level=False), NOW - 1.0)


@pytest.mark.parametrize(
    ("flight_state", "level_rules", "blind_rules"),
    [
        (DESCENDING, [], []),
        (replace(DESCENDING, down_range_low_since=NOW - 1.0), [SafetyRule.DESCENT_OVER], [SafetyRule.DESCENT_OVER]),
        (OUT_OF_TIME, [SafetyRule.DESCENT_OVER], [SafetyRule.DESCENT_OVER]),
        (DESCENDING_BLIND, [], [SafetyRule.ALREADY_DESCENDING]),
        (
            with_latest_movement(IN_A_BLIND_DESCENT, BLIND_DESCENT, FinalDescent(is_level=False), LONG_AGO),
            [SafetyRule.DESCENT_OVER],
            [SafetyRule.ALREADY_DESCENDING, SafetyRule.DESCENT_OVER],
        ),
    ],
    ids=["level", "level, touched down", "level, out of time", "blind", "blind, out of time"],
)
def test_a_final_descent_thats_over_doesnt_go_on(
    flight_state: FlightState, level_rules: list[SafetyRule], blind_rules: list[SafetyRule]
) -> None:
    """Only the motor stop comes next. A level descent may still take over from a blind one that isn't over."""
    tick = tick_context(snapshot(FLYING), flight_state)

    assert get_refusing_rules(judge(DESCEND_LEVEL, tick, None)) == level_rules
    assert get_refusing_rules(judge(DESCEND_BLIND, tick, None)) == blind_rules


# --- Judging buzzer requests (ADR-0053) ------------------------------------------------

BUZZER_REQUESTS: list[CommandRequest] = [ChirpRequest(), ToneRequest(Tone(440.0)), SilenceRequest()]


@pytest.mark.parametrize("command_request", BUZZER_REQUESTS)
@pytest.mark.parametrize("status", [ON_THE_FLOOR, ARMED, FLYING], ids=["on the floor", "armed", "flying"])
def test_buzzer_requests_are_approved_whatever_the_drone_status_says(
    command_request: CommandRequest, status: DroneStatus
) -> None:
    """Nothing in the buzzer path moves the drone."""
    assert is_approved(judge(command_request, tick_context(snapshot(status)), None))


@pytest.mark.parametrize("command_request", BUZZER_REQUESTS)
def test_buzzer_requests_are_approved_without_a_drone_status_or_a_charged_battery(
    command_request: CommandRequest,
) -> None:
    low_battery_and_no_status = replace(
        snapshot(battery_voltage=SAFETY_TUNING.low_battery_voltage - 0.5), drone_status=None
    )

    assert is_approved(judge(command_request, tick_context(low_battery_and_no_status), None))


# --- The velocity uncertainty and the estimate reset (ADR-0054) -----------------------

NO_FLOW = READING_LIMITS.flow_velocity_uncertainty * 3
"""Meters per second: a velocity uncertainty without flow."""


@pytest.mark.parametrize(
    ("height", "limit"),
    [(-0.1, 0.03), (0.0, 0.03), (0.2, 0.03), (0.3, 0.03), (0.4, 0.04), (0.5, 0.05), (1.0, 0.1), (3.0, 0.1)],
)
def test_the_in_flight_limit_is_0_03_up_to_0_3_m_then_grows_with_height_to_0_1_at_1_m(
    height: float, limit: float
) -> None:
    """ADR-0064."""
    assert compute_in_flight_velocity_uncertainty_limit(height, SAFETY_TUNING, READING_LIMITS) == pytest.approx(limit)


@pytest.mark.parametrize("height", [None, math.nan, math.inf, -math.inf])
def test_an_unknown_height_gets_the_strictest_in_flight_limit(height: float | None) -> None:
    assert compute_in_flight_velocity_uncertainty_limit(height, SAFETY_TUNING, READING_LIMITS) == 0.03


def test_in_flight_a_velocity_uncertainty_not_under_the_limit_at_its_height_fails() -> None:
    at_half_a_meter = snapshot(FLYING)  # the limit is 0.05 here
    low_down = with_estimate(snapshot(FLYING, velocity_uncertainty=0.03), position=Vector3(0.0, 0.0, 0.2))

    assert get_pre_check_failures(tick_context(replace(at_half_a_meter, velocity_uncertainty=stamped(0.04, 0.0)))) == ()
    assert (
        get_pre_check_failures(tick_context(replace(at_half_a_meter, velocity_uncertainty=stamped(0.0499, 0.0)))) == ()
    )
    assert get_pre_check_failures(tick_context(replace(at_half_a_meter, velocity_uncertainty=stamped(0.05, 0.0)))) == (
        BrokenRule(
            SafetyRule.NO_FLOW, "velocity uncertainty 0.050 m/s in flight, must be under 0.05 at 0.50 m: no flow"
        ),
    )
    assert get_pre_check_failures(tick_context(low_down)) == (
        BrokenRule(
            SafetyRule.NO_FLOW, "velocity uncertainty 0.030 m/s in flight, must be under 0.03 at 0.20 m: no flow"
        ),
    )


def test_in_flight_with_a_missing_stale_or_non_finite_height_the_strictest_limit_applies() -> None:
    """Each of these fails the pre-check anyway; the message shows the limit used (ADR-0064)."""
    hovering = snapshot(FLYING, velocity_uncertainty=0.04)  # under the limit at 0.5 m
    missing = replace(hovering, position_estimate=None)
    stale_snapshot = snapshot(FLYING, velocity_uncertainty=0.04, position_age=READING_LIMITS.stale_after + 0.01)
    not_finite = with_estimate(hovering, position=Vector3(0.0, 0.0, math.nan))

    for unknown_height in (missing, stale_snapshot, not_finite):
        failures = get_pre_check_failures(tick_context(unknown_height))
        assert get_rules(failures) == [SafetyRule.UNUSABLE_POSITION_ESTIMATE, SafetyRule.NO_FLOW]
        assert failures[1].message == (
            "velocity uncertainty 0.040 m/s in flight, must be under 0.03 at an unknown height: no flow"
        )


def test_the_take_off_rule_keeps_its_flow_threshold_whatever_the_height() -> None:
    """Only the in-flight check's limit grows with height (ADR-0064): 0.04 is no flow for a take-off."""
    away_from_the_reset_point = Vector3(0.0, SAFETY_TUNING.take_off_max_distance_from_reset_point + 0.01, 0.5)
    with_flow = with_estimate(
        snapshot(ARMED, velocity_uncertainty=READING_LIMITS.flow_velocity_uncertainty * 0.99),
        position=away_from_the_reset_point,
    )
    without_flow = with_estimate(snapshot(ARMED, velocity_uncertainty=0.04), position=away_from_the_reset_point)

    # With flow, the estimate is checked; without, it isn't.
    verdict = judge(make_take_off(1.0), tick_context(with_flow), None)
    assert get_refusing_rules(verdict) == [SafetyRule.ESTIMATE_OFF_RESET_POINT]
    assert is_approved(judge(make_take_off(1.0), tick_context(without_flow), None))


def test_a_velocity_uncertainty_at_exactly_the_flow_threshold_is_no_flow_for_a_take_off() -> None:
    away_from_the_reset_point = Vector3(0.0, SAFETY_TUNING.take_off_max_distance_from_reset_point + 0.01, 0.0)
    at_the_threshold = with_estimate(
        snapshot(ARMED, velocity_uncertainty=READING_LIMITS.flow_velocity_uncertainty),
        position=away_from_the_reset_point,
    )

    assert is_approved(
        judge(make_take_off(1.0), tick_context(at_the_threshold), None)
    )  # no flow: the estimate isn't checked


def test_after_the_motors_stop_the_pre_check_ignores_the_velocity_uncertainty() -> None:
    # The drone status says flying for 2 s after the motors stop; "possibly flying" doesn't (ADR-0060).
    landed_on_a_dark_floor = snapshot(FLYING, velocity_uncertainty=NO_FLOW)

    assert get_pre_check_failures(tick_context(landed_on_a_dark_floor, NO_FLIGHT)) == ()


def test_while_the_drone_is_possibly_flying_the_pre_check_checks_the_velocity_uncertainty_whatever_the_status() -> None:
    failures = get_pre_check_failures(tick_context(snapshot(ARMED, velocity_uncertainty=NO_FLOW), JUST_TOOK_OFF))

    assert get_rules(failures) == [SafetyRule.NO_FLOW]


def test_during_the_initial_climb_the_pre_check_ignores_the_velocity_uncertainty() -> None:
    climbing_without_flow = snapshot(FLYING, velocity_uncertainty=NO_FLOW)

    assert get_pre_check_failures(tick_context(climbing_without_flow, IN_THE_INITIAL_CLIMB)) == ()


def test_a_take_off_is_refused_unless_the_down_range_reads_the_floor() -> None:
    above_the_floor = with_down_range(
        snapshot(ARMED), RangeReading.at_distance(READING_LIMITS.touchdown_down_range + 0.01)
    )
    no_distance = with_down_range(snapshot(ARMED), RangeReading.out_of_range())
    not_finite = with_down_range(snapshot(ARMED), RangeReading.at_distance(math.nan))
    missing = replace(snapshot(ARMED), range_readings=replace(snapshot(ARMED).range_readings, down=None))

    at_the_limit = with_down_range(snapshot(ARMED), RangeReading.at_distance(READING_LIMITS.touchdown_down_range))

    assert is_approved(judge(make_take_off(1.0), tick_context(at_the_limit), None))
    for refused in (above_the_floor, no_distance, not_finite, missing):
        assert get_refusing_rules(judge(make_take_off(1.0), tick_context(refused), None)) == [
            SafetyRule.NO_FLOOR_READING
        ]


def test_with_flow_a_take_off_is_refused_when_the_estimate_moves() -> None:
    moving = Vector3(
        READING_LIMITS.floor_max_speed * 0.6, READING_LIMITS.floor_max_speed * 0.8, 0.0
    )  # exactly the limit
    nearly = Vector3(READING_LIMITS.floor_max_speed * 0.9, 0.0, 0.0)

    assert is_approved(judge(make_take_off(1.0), tick_context(with_estimate(snapshot(ARMED), velocity=nearly)), None))
    verdict = judge(make_take_off(1.0), tick_context(with_estimate(snapshot(ARMED), velocity=moving)), None)
    assert get_refusing_rules(verdict) == [SafetyRule.ESTIMATE_MOVING]


def test_with_flow_a_take_off_is_refused_away_from_the_reset_point() -> None:
    limit = SAFETY_TUNING.take_off_max_distance_from_reset_point
    at_the_limit = Vector3(limit * 0.6, -limit * 0.8, 0.02)

    assert is_approved(
        judge(make_take_off(1.0), tick_context(with_estimate(snapshot(ARMED), position=at_the_limit)), None)
    )
    for past_it in (Vector3(limit + 0.01, 0.0, 0.0), Vector3(0.0, limit + 0.01, 0.0)):
        verdict = judge(make_take_off(1.0), tick_context(with_estimate(snapshot(ARMED), position=past_it)), None)
        assert get_refusing_rules(verdict) == [SafetyRule.ESTIMATE_OFF_RESET_POINT]


def test_without_flow_a_take_off_goes_ahead_whatever_the_estimate() -> None:
    runaway = with_estimate(
        snapshot(ARMED, velocity_uncertainty=NO_FLOW), position=Vector3(-87.0, 3.0, 0.0), velocity=Vector3(1.0, 0, 0)
    )

    assert is_approved(judge(make_take_off(1.0), tick_context(runaway), None))


def test_a_take_off_is_refused_without_a_fresh_velocity_uncertainty() -> None:
    missing = replace(snapshot(ARMED), velocity_uncertainty=None)
    stale_snapshot = snapshot(ARMED, velocity_uncertainty_age=READING_LIMITS.stale_after + 0.01)
    not_a_number = snapshot(ARMED, velocity_uncertainty=math.nan)

    for unusable, message in [
        (missing, "no velocity uncertainty yet"),
        (stale_snapshot, "velocity uncertainty is 0.26 s old (stale after 0.25 s)"),
        (not_a_number, "velocity uncertainty isn't finite: nan m/s"),
    ]:
        assert judge(make_take_off(1.0), tick_context(unusable), None) == Refused(
            (BrokenRule(SafetyRule.UNUSABLE_VELOCITY_UNCERTAINTY, message),)
        )


@pytest.mark.parametrize("velocity_uncertainty", [0.01, NO_FLOW], ids=["with flow", "without flow"])
def test_a_take_off_is_refused_without_a_fresh_finite_velocity_estimate(velocity_uncertainty: float) -> None:
    """A velocity estimate that isn't finite isn't written, so the last finite one can go stale
    while the position estimate stays fresh (ADR-0101). With flow, a second rule needs it too, but it's reported once,
    and a NaN one never as moving."""
    base = snapshot(ARMED, velocity_uncertainty=velocity_uncertainty)
    missing = replace(base, velocity_estimate=None)
    stale_snapshot = replace(base, velocity_estimate=stamped(Vector3.ZERO, READING_LIMITS.stale_after + 0.01))
    infinite_up = with_estimate(base, velocity=Vector3(0.0, 0.0, math.inf))
    not_a_number = with_estimate(base, velocity=Vector3(math.nan, 0.0, 0.0))

    # The safety pre-check doesn't check the velocity estimate.
    assert get_pre_check_failures(tick_context(stale_snapshot)) == ()
    for unusable, message in [
        (missing, "no velocity estimate yet"),
        (stale_snapshot, "velocity estimate is 0.26 s old (stale after 0.25 s)"),
        (infinite_up, "velocity estimate isn't finite: (0.00, 0.00, inf) m/s"),
        (not_a_number, "velocity estimate isn't finite: (nan, 0.00, 0.00) m/s"),
    ]:
        assert judge(make_take_off(1.0), tick_context(unusable), None) == Refused(
            (BrokenRule(SafetyRule.UNUSABLE_VELOCITY_ESTIMATE, message),)
        )


def test_an_estimate_reset_is_approved_only_on_the_floor() -> None:
    assert is_approved(judge(ResetEstimateRequest(), tick_context(snapshot(ARMED, velocity_uncertainty=NO_FLOW)), None))
    flying = tick_context(with_the_floor_below(snapshot(FLYING)), NO_FLIGHT)
    assert get_refusing_rules(judge(ResetEstimateRequest(), flying, None)) == [SafetyRule.ALREADY_FLYING]
    assert get_refusing_rules(judge(ResetEstimateRequest(), BEFORE_THE_STATUS_SHOWS_IT, None)) == [
        SafetyRule.ALREADY_FLYING
    ]
    lifted = with_down_range(snapshot(ON_THE_FLOOR), RangeReading.at_distance(0.3))
    assert get_refusing_rules(judge(ResetEstimateRequest(), tick_context(lifted), None)) == [
        SafetyRule.NO_FLOOR_READING
    ]


def test_an_estimate_reset_beside_a_take_off_is_refused() -> None:
    """On the floor each is fine alone. Together, the estimate would jump while the drone lifts off (ADR-0132)."""
    on_the_floor = tick_context(snapshot(ARMED), NO_FLIGHT)

    beside_it = judge_requests((make_take_off(0.5), ResetEstimateRequest()), on_the_floor)
    alone = judge_requests((ResetEstimateRequest(),), on_the_floor)

    refused = [(refusal.request, get_rules(refusal.broken_rules)) for refusal in beside_it.refusals]
    assert refused == [(ResetEstimateRequest(), [SafetyRule.TAKING_OFF])]
    assert alone.refusals == ()
