"""The safety rules (ADR-0124): the safety pre-check and the judging of command requests."""

import math
from collections.abc import Callable
from dataclasses import replace

import pytest
from tests.default_tuning import READING_LIMITS, SAFETY_TUNING, TAKE_OFF_AND_LANDING_TUNING
from tests.limit_test_helpers import limit_cases
from tests.safety.safety_test_helpers import (
    ARMED,
    FLYING,
    IN_FLIGHT,
    IN_THE_FINAL_DESCENT,
    IN_THE_HIGH_LEVEL_CLIMB,
    IN_THE_INITIAL_CLIMB,
    IN_THE_LANDING_APPROACH,
    JUST_TOOK_OFF,
    NO_FLIGHT,
    ON_THE_FLOOR,
    get_refusing_rules,
    get_rules,
    snapshot,
    stamped,
    tick_context,
)

from crazyflie_behavior.flight_state import FlightState
from crazyflie_behavior.geometry import Vector3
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
)
from crazyflie_behavior.safety.rules import (
    compute_in_flight_velocity_uncertainty_limit,
    get_safety_pre_check_failures,
    judge,
)
from crazyflie_behavior.snapshot import DroneStatus, RangeReading, Snapshot


def with_estimate(base: Snapshot, *, position: Vector3 = Vector3.ZERO, velocity: Vector3 = Vector3.ZERO) -> Snapshot:
    assert base.position_estimate is not None
    assert base.velocity_estimate is not None
    return replace(
        base,
        position_estimate=replace(base.position_estimate, value=position),
        velocity_estimate=replace(base.velocity_estimate, value=velocity),
    )


def with_down_range(base: Snapshot, reading: RangeReading) -> Snapshot:
    down = base.range_readings.down
    assert down is not None
    return replace(base, range_readings=replace(base.range_readings, down=replace(down, value=reading)))


# --- The safety pre-check ---------------------------------------------------------


LOW_BATTERY_FAILURE = (BrokenRule(SafetyRule.LOW_BATTERY, "battery at 3.19 V (land below 3.20 V)"),)
"""What the pre-check says about a battery 0.01 V below the low-battery limit."""


def test_a_fresh_snapshot_with_a_charged_battery_passes() -> None:
    assert get_safety_pre_check_failures(tick_context(snapshot(FLYING))) == ()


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

    failures = get_safety_pre_check_failures(tick_context(snapshot_with_age(limit + 0.01)))

    assert get_safety_pre_check_failures(tick_context(snapshot_with_age(limit))) == ()
    assert get_rules(failures) == [SafetyRule(f"unusable_{name.replace(' ', '_')}")]
    assert failures[0].message.startswith(f"{name} is ")


@pytest.mark.parametrize("missing", ["position_estimate", "drone_status", "battery_voltage", "down_range"])
def test_a_value_that_has_not_arrived_fails(missing: str) -> None:
    fresh = snapshot()
    if missing == "down_range":
        incomplete = replace(fresh, range_readings=replace(fresh.range_readings, down=None))
    else:
        incomplete = replace(fresh, **{missing: None})

    assert get_safety_pre_check_failures(tick_context(incomplete)) == (
        BrokenRule(SafetyRule(f"unusable_{missing}"), f"no {missing.replace('_', ' ')} yet"),
    )


@pytest.mark.parametrize(
    "reading", [RangeReading.out_of_range(), RangeReading.invalid()], ids=["out of range", "invalid"]
)
def test_a_down_range_with_no_distance_passes_the_pre_check(reading: RangeReading) -> None:
    """Such a reading has arrived and is fresh, so it doesn't end the flight."""
    over_a_drop = with_down_range(snapshot(FLYING), reading)

    assert get_safety_pre_check_failures(tick_context(over_a_drop)) == ()


def test_a_battery_below_the_low_battery_limit_fails() -> None:
    assert (
        get_safety_pre_check_failures(tick_context(snapshot(battery_voltage=SAFETY_TUNING.low_battery_voltage))) == ()
    )
    assert (
        get_safety_pre_check_failures(tick_context(snapshot(battery_voltage=SAFETY_TUNING.low_battery_voltage - 0.01)))
        == LOW_BATTERY_FAILURE
    )


# A low reading needs a low one before it (ADR-0069). In the test above, the missing previous reading counts
# as low.


def test_two_battery_readings_in_a_row_below_the_low_battery_limit_fail() -> None:
    low_voltage = SAFETY_TUNING.low_battery_voltage - 0.01

    assert (
        get_safety_pre_check_failures(
            tick_context(snapshot(battery_voltage=low_voltage, previous_battery_voltage=low_voltage))
        )
        == LOW_BATTERY_FAILURE
    )


def test_one_low_battery_reading_after_one_at_the_limit_passes() -> None:
    low_voltage = SAFETY_TUNING.low_battery_voltage - 0.01

    assert (
        get_safety_pre_check_failures(
            tick_context(
                snapshot(battery_voltage=low_voltage, previous_battery_voltage=SAFETY_TUNING.low_battery_voltage)
            )
        )
        == ()
    )


def test_a_battery_reading_at_the_limit_after_a_low_one_passes() -> None:
    previous_low = SAFETY_TUNING.low_battery_voltage - 0.01

    assert (
        get_safety_pre_check_failures(
            tick_context(
                snapshot(battery_voltage=SAFETY_TUNING.low_battery_voltage, previous_battery_voltage=previous_low)
            )
        )
        == ()
    )


@pytest.mark.parametrize("previous", [math.nan, math.inf])
def test_a_previous_battery_reading_that_isnt_finite_counts_as_low(previous: float) -> None:
    low_voltage = SAFETY_TUNING.low_battery_voltage - 0.01

    assert (
        get_safety_pre_check_failures(
            tick_context(snapshot(battery_voltage=low_voltage, previous_battery_voltage=previous))
        )
        == LOW_BATTERY_FAILURE
    )
    assert (
        get_safety_pre_check_failures(
            tick_context(snapshot(battery_voltage=SAFETY_TUNING.low_battery_voltage, previous_battery_voltage=previous))
        )
        == ()
    )


def test_a_crashed_drone_fails() -> None:
    assert get_safety_pre_check_failures(tick_context(snapshot(replace(FLYING, is_crashed=True)))) == (
        BrokenRule(SafetyRule.CRASHED, "the drone reports a crash"),
    )


def test_a_tumbled_drone_fails() -> None:
    assert get_safety_pre_check_failures(tick_context(snapshot(replace(FLYING, is_tumbled=True)))) == (
        BrokenRule(SafetyRule.TUMBLED, "the drone reports it has tumbled"),
    )


# --- Judging command requests ------------------------------------------------------


def with_the_floor_below(base: Snapshot) -> Snapshot:
    """The down range reads the floor, so on a drone that says it's flying, only the drone status can refuse."""
    return with_down_range(base, RangeReading.at_distance(0.0))


def test_arming_is_approved_on_the_floor_only() -> None:
    assert judge(Arm(), tick_context(snapshot(ON_THE_FLOOR))) == Approved()
    assert judge(Arm(), tick_context(snapshot(FLYING))) == Refused(
        (BrokenRule(SafetyRule.ALREADY_FLYING, "the drone is already flying"),)
    )


def test_taking_off_needs_an_armed_drone_on_the_floor() -> None:
    assert judge(TakeOff(0.5), tick_context(snapshot(ARMED))) == Approved()
    assert judge(TakeOff(0.5), tick_context(snapshot(ON_THE_FLOOR))) == Refused(
        (BrokenRule(SafetyRule.NOT_ARMED, "the drone isn't armed"),)
    )
    flying = with_the_floor_below(snapshot(FLYING))
    assert get_refusing_rules(judge(TakeOff(0.5), tick_context(flying))) == [SafetyRule.ALREADY_FLYING]


BELOW_THE_TAKE_OFF_LIMIT = Refused(
    (BrokenRule(SafetyRule.BATTERY_BELOW_TAKE_OFF_LIMIT, "battery at 3.61 V (take off from 3.62 V)"),)
)
"""The verdict on a take-off with the battery 0.01 V below the take-off limit."""


def test_a_take_off_is_approved_at_the_take_off_voltage_and_refused_below_it() -> None:
    at_the_limit = snapshot(ARMED, battery_voltage=SAFETY_TUNING.take_off_battery_voltage)
    below_it = snapshot(ARMED, battery_voltage=SAFETY_TUNING.take_off_battery_voltage - 0.01)

    assert judge(TakeOff(0.5), tick_context(at_the_limit)) == Approved()
    assert judge(TakeOff(0.5), tick_context(below_it)) == BELOW_THE_TAKE_OFF_LIMIT


def test_a_take_off_is_judged_on_the_latest_battery_reading_alone() -> None:
    voltage_below_take_off = SAFETY_TUNING.take_off_battery_voltage - 0.01
    after_a_low_one = snapshot(
        ARMED, battery_voltage=SAFETY_TUNING.take_off_battery_voltage, previous_battery_voltage=voltage_below_take_off
    )
    after_a_high_one = snapshot(
        ARMED, battery_voltage=voltage_below_take_off, previous_battery_voltage=SAFETY_TUNING.take_off_battery_voltage
    )

    assert judge(TakeOff(0.5), tick_context(after_a_low_one)) == Approved()
    assert judge(TakeOff(0.5), tick_context(after_a_high_one)) == BELOW_THE_TAKE_OFF_LIMIT


@pytest.mark.parametrize("voltage", [math.nan, math.inf])
def test_a_take_off_is_refused_on_a_battery_voltage_that_isnt_finite(voltage: float) -> None:
    assert judge(TakeOff(0.5), tick_context(snapshot(ARMED, battery_voltage=voltage))) == Refused(
        (BrokenRule(SafetyRule.UNUSABLE_BATTERY_VOLTAGE, f"battery voltage isn't finite: {voltage} V"),)
    )


@pytest.mark.parametrize("command_request", [Arm(), Hover(), Land()])
def test_only_a_take_off_is_judged_on_the_battery_voltage(command_request: CommandRequest) -> None:
    """A landing must never wait for a charged battery."""
    status = ON_THE_FLOOR if isinstance(command_request, Arm) else FLYING
    low_battery = snapshot(status, battery_voltage=SAFETY_TUNING.low_battery_voltage - 0.5)

    assert judge(command_request, tick_context(low_battery)) == Approved()


@pytest.mark.parametrize("command_request", [Hover(), Land()])
@pytest.mark.parametrize("status", [ON_THE_FLOOR, ARMED, FLYING], ids=["on the floor", "armed", "flying"])
def test_hovering_and_landing_are_approved_whatever_the_drone_status_says(
    command_request: CommandRequest, status: DroneStatus
) -> None:
    """The adapter decides whether the drone is possibly flying (ADR-0039): the status lags a take-off."""
    assert judge(command_request, tick_context(snapshot(status))) == Approved()


def test_a_velocity_request_is_refused_until_steering_mode_has_a_speed_envelope() -> None:
    message = "steering mode waits for its speed envelope (backlog #211)"

    assert judge(SetVelocity(Vector3(0.1, 0.0, 0.0)), tick_context(snapshot(FLYING))) == Refused(
        (BrokenRule(SafetyRule.STEERING_MODE_UNAVAILABLE, message),)
    )


@pytest.mark.parametrize(
    ("command_request", "status", "missing"),
    [
        (Arm(), ARMED, "drone_status"),
        (TakeOff(0.5), ARMED, "drone_status"),
        (ResetEstimate(), ARMED, "drone_status"),
        (TakeOff(0.5), ARMED, "position_estimate"),
        (TakeOff(0.5), ARMED, "battery_voltage"),
        (MoveTo(Vector3(1.0, 0.0, 0.5)), FLYING, "position_estimate"),
    ],
)
def test_a_request_is_refused_while_a_value_its_rules_need_is_missing(
    command_request: CommandRequest, status: DroneStatus, missing: str
) -> None:
    """The refusal names the missing value itself, once, whichever rules need it (ADR-0124)."""
    incomplete = replace(snapshot(status), **{missing: None})

    assert get_refusing_rules(judge(command_request, tick_context(snapshot(status)))) == []
    assert judge(command_request, tick_context(incomplete)) == Refused(
        (BrokenRule(SafetyRule(f"unusable_{missing}"), f"no {missing.replace('_', ' ')} yet"),)
    )


def test_a_nan_position_estimate_is_reported_as_unusable_not_as_off_the_reset_point() -> None:
    not_a_number = with_estimate(snapshot(ARMED), position=Vector3(math.nan, 0.0, 0.0))

    verdict = judge(TakeOff(0.5), tick_context(not_a_number))

    assert get_refusing_rules(verdict) == [SafetyRule.UNUSABLE_POSITION_ESTIMATE]


OUTSIDE_THE_FLIGHT_BOX = Vector3(SAFETY_TUNING.flight_box_max_x + 0.5, 0.0, 0.5)


@pytest.mark.parametrize(
    ("command_request", "status", "flight_state", "rules"),
    [
        (
            TakeOff(0.5),
            replace(ON_THE_FLOOR, is_flying=True),
            IN_FLIGHT,
            [SafetyRule.NOT_ARMED, SafetyRule.ALREADY_FLYING, SafetyRule.NO_FLOOR_READING],
        ),
        (
            MoveTo(OUTSIDE_THE_FLIGHT_BOX),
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
    verdict = judge(command_request, tick_context(snapshot(status), flight_state))

    assert get_refusing_rules(verdict) == rules


@pytest.mark.parametrize("command_request", [Hover(), Land()])
def test_hovering_and_landing_are_approved_without_a_drone_status(command_request: CommandRequest) -> None:
    """Approved whatever the status, even a missing one: the adapter decides if the drone is possibly flying
    (ADR-0039)."""
    no_status = replace(snapshot(FLYING), drone_status=None)

    assert judge(command_request, tick_context(no_status)) == Approved()


# --- Judging a move (ADR-0123, ADR-0126) ----------------------------------------------

HERE = Vector3(0.0, 0.0, 0.5)
"""Where the drone is in every `snapshot(FLYING)`. It's inside the flight box, on two of its edges."""
TARGET = Vector3(0.4, 0.4, 0.7)
"""Inside the flight box, 0.6 m from `HERE` with every axis counted."""
OWN_DURATION = 3.0
"""Seconds: the safety layer's own duration for that move, 2.5 x 0.6 m / 0.5 m/s."""


@pytest.mark.parametrize(
    ("flight_state", "target", "rule"),
    [
        (NO_FLIGHT, TARGET, SafetyRule.NOT_FLYING),
        (IN_THE_INITIAL_CLIMB, TARGET, SafetyRule.TAKING_OFF),
        (IN_THE_HIGH_LEVEL_CLIMB, TARGET, SafetyRule.TAKING_OFF),
        (IN_THE_LANDING_APPROACH, TARGET, SafetyRule.LANDING),
        (IN_THE_FINAL_DESCENT, TARGET, SafetyRule.LANDING),
        (IN_FLIGHT, replace(TARGET, x=math.nan), SafetyRule.TARGET_NOT_FINITE),
        (IN_FLIGHT, replace(TARGET, z=math.inf), SafetyRule.TARGET_NOT_FINITE),
    ],
    ids=[
        "on the floor",
        "initial climb",
        "high-level climb",
        "landing approach",
        "final descent",
        "NaN target",
        "infinite target",
    ],
)
def test_a_move_is_refused_with_the_one_rule_it_breaks(
    flight_state: FlightState, target: Vector3, rule: SafetyRule
) -> None:
    """The drone status says flying in every case, as it does for 2 s after the motors stop, so on the floor it can't
    decide alone."""
    verdict = judge(MoveTo(target), tick_context(snapshot(FLYING), flight_state))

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

    verdict = judge(MoveTo(target), tick_context(snapshot(FLYING)))

    assert get_refusing_rules(verdict) == ([SafetyRule.OUTSIDE_FLIGHT_BOX] if is_outside else [])


@pytest.mark.parametrize(
    ("target", "asked", "sent"),
    [
        (TARGET, None, OWN_DURATION),
        (HERE, None, TAKE_OFF_AND_LANDING_TUNING.min_move_duration),
        (TARGET, OWN_DURATION + 1.0, OWN_DURATION + 1.0),
        (TARGET, OWN_DURATION - 1.0, OWN_DURATION),
        (TARGET, 0.0, OWN_DURATION),
        (TARGET, -OWN_DURATION, OWN_DURATION),
        (TARGET, math.nan, OWN_DURATION),
        (TARGET, math.inf, OWN_DURATION),
    ],
    ids=["none", "no distance", "longer", "shorter", "zero", "negative", "NaN", "infinite"],
)
def test_a_move_gets_the_safety_layers_own_duration_unless_it_asks_for_a_longer_one(
    target: Vector3, asked: float | None, sent: float
) -> None:
    """A bad duration never refuses the move and never raises: either would end in a landing."""
    verdict = judge(MoveTo(target, asked), tick_context(snapshot(FLYING)))

    assert isinstance(verdict, Clamped)
    assert verdict.as_sent.position == target
    assert verdict.as_sent.duration == pytest.approx(sent)


# --- Judging buzzer requests (ADR-0053) ------------------------------------------------

BUZZER_REQUESTS: list[CommandRequest] = [Chirp(), Tone(440.0), Silence()]


@pytest.mark.parametrize("command_request", BUZZER_REQUESTS)
@pytest.mark.parametrize("status", [ON_THE_FLOOR, ARMED, FLYING], ids=["on the floor", "armed", "flying"])
def test_buzzer_requests_are_approved_whatever_the_drone_status_says(
    command_request: CommandRequest, status: DroneStatus
) -> None:
    """Nothing in the buzzer path moves the drone."""
    assert judge(command_request, tick_context(snapshot(status))) == Approved()


@pytest.mark.parametrize("command_request", BUZZER_REQUESTS)
def test_buzzer_requests_are_approved_without_a_drone_status_or_a_charged_battery(
    command_request: CommandRequest,
) -> None:
    low_battery_and_no_status = replace(
        snapshot(battery_voltage=SAFETY_TUNING.low_battery_voltage - 0.5), drone_status=None
    )

    assert judge(command_request, tick_context(low_battery_and_no_status)) == Approved()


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

    assert (
        get_safety_pre_check_failures(tick_context(replace(at_half_a_meter, velocity_uncertainty=stamped(0.04, 0.0))))
        == ()
    )
    assert (
        get_safety_pre_check_failures(tick_context(replace(at_half_a_meter, velocity_uncertainty=stamped(0.0499, 0.0))))
        == ()
    )
    assert get_safety_pre_check_failures(
        tick_context(replace(at_half_a_meter, velocity_uncertainty=stamped(0.05, 0.0)))
    ) == (
        BrokenRule(
            SafetyRule.NO_FLOW, "velocity uncertainty 0.050 m/s in flight, must be under 0.05 at 0.50 m: no flow"
        ),
    )
    assert get_safety_pre_check_failures(tick_context(low_down)) == (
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
        failures = get_safety_pre_check_failures(tick_context(unknown_height))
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
    assert get_refusing_rules(judge(TakeOff(1.0), tick_context(with_flow))) == [SafetyRule.ESTIMATE_OFF_RESET_POINT]
    assert judge(TakeOff(1.0), tick_context(without_flow)) == Approved()


def test_a_velocity_uncertainty_at_exactly_the_flow_threshold_is_no_flow_for_a_take_off() -> None:
    away_from_the_reset_point = Vector3(0.0, SAFETY_TUNING.take_off_max_distance_from_reset_point + 0.01, 0.0)
    at_the_threshold = with_estimate(
        snapshot(ARMED, velocity_uncertainty=READING_LIMITS.flow_velocity_uncertainty),
        position=away_from_the_reset_point,
    )

    assert judge(TakeOff(1.0), tick_context(at_the_threshold)) == Approved()  # no flow: the estimate isn't checked


def test_in_flight_a_missing_or_stale_velocity_uncertainty_fails() -> None:
    missing = replace(snapshot(FLYING), velocity_uncertainty=None)
    stale_snapshot = snapshot(FLYING, velocity_uncertainty_age=READING_LIMITS.stale_after + 0.01)

    for unusable in (missing, stale_snapshot):
        failures = get_safety_pre_check_failures(tick_context(unusable))
        assert get_rules(failures) == [SafetyRule.UNUSABLE_VELOCITY_UNCERTAINTY]


def test_on_the_floor_the_pre_check_ignores_the_velocity_uncertainty() -> None:
    dark_floor = snapshot(ARMED, velocity_uncertainty=NO_FLOW)

    assert get_safety_pre_check_failures(tick_context(dark_floor)) == ()
    assert get_safety_pre_check_failures(tick_context(replace(dark_floor, velocity_uncertainty=None))) == ()


def test_after_the_motors_stop_the_pre_check_ignores_the_velocity_uncertainty() -> None:
    # The drone status says flying for 2 s after the motors stop; "possibly flying" doesn't (ADR-0060).
    landed_on_a_dark_floor = snapshot(FLYING, velocity_uncertainty=NO_FLOW)

    assert get_safety_pre_check_failures(tick_context(landed_on_a_dark_floor, NO_FLIGHT)) == ()


def test_while_the_drone_is_possibly_flying_the_pre_check_checks_the_velocity_uncertainty_whatever_the_status() -> None:
    failures = get_safety_pre_check_failures(tick_context(snapshot(ARMED, velocity_uncertainty=NO_FLOW), JUST_TOOK_OFF))

    assert get_rules(failures) == [SafetyRule.NO_FLOW]


def test_during_the_initial_climb_the_pre_check_ignores_the_velocity_uncertainty() -> None:
    climbing_without_flow = snapshot(FLYING, velocity_uncertainty=NO_FLOW)

    assert get_safety_pre_check_failures(tick_context(climbing_without_flow, IN_THE_INITIAL_CLIMB)) == ()


def test_a_take_off_is_refused_unless_the_down_range_reads_the_floor() -> None:
    above_the_floor = with_down_range(
        snapshot(ARMED), RangeReading.at_distance(READING_LIMITS.touchdown_down_range + 0.01)
    )
    no_distance = with_down_range(snapshot(ARMED), RangeReading.out_of_range())
    not_finite = with_down_range(snapshot(ARMED), RangeReading.at_distance(math.nan))
    missing = replace(snapshot(ARMED), range_readings=replace(snapshot(ARMED).range_readings, down=None))

    at_the_limit = with_down_range(snapshot(ARMED), RangeReading.at_distance(READING_LIMITS.touchdown_down_range))

    assert judge(TakeOff(1.0), tick_context(at_the_limit)) == Approved()
    for refused in (above_the_floor, no_distance, not_finite, missing):
        assert get_refusing_rules(judge(TakeOff(1.0), tick_context(refused))) == [SafetyRule.NO_FLOOR_READING]


def test_with_flow_a_take_off_is_refused_when_the_estimate_moves() -> None:
    moving = Vector3(
        READING_LIMITS.floor_max_speed * 0.6, READING_LIMITS.floor_max_speed * 0.8, 0.0
    )  # exactly the limit
    nearly = Vector3(READING_LIMITS.floor_max_speed * 0.9, 0.0, 0.0)

    assert judge(TakeOff(1.0), tick_context(with_estimate(snapshot(ARMED), velocity=nearly))) == Approved()
    verdict = judge(TakeOff(1.0), tick_context(with_estimate(snapshot(ARMED), velocity=moving)))
    assert get_refusing_rules(verdict) == [SafetyRule.ESTIMATE_MOVING]


def test_with_flow_a_take_off_is_refused_away_from_the_reset_point() -> None:
    limit = SAFETY_TUNING.take_off_max_distance_from_reset_point
    at_the_limit = Vector3(limit * 0.6, -limit * 0.8, 0.02)

    assert judge(TakeOff(1.0), tick_context(with_estimate(snapshot(ARMED), position=at_the_limit))) == Approved()
    for past_it in (Vector3(limit + 0.01, 0.0, 0.0), Vector3(0.0, limit + 0.01, 0.0)):
        verdict = judge(TakeOff(1.0), tick_context(with_estimate(snapshot(ARMED), position=past_it)))
        assert get_refusing_rules(verdict) == [SafetyRule.ESTIMATE_OFF_RESET_POINT]


def test_without_flow_a_take_off_goes_ahead_whatever_the_estimate() -> None:
    runaway = with_estimate(
        snapshot(ARMED, velocity_uncertainty=NO_FLOW), position=Vector3(-87.0, 3.0, 0.0), velocity=Vector3(1.0, 0, 0)
    )

    assert judge(TakeOff(1.0), tick_context(runaway)) == Approved()


def test_a_take_off_is_refused_without_a_fresh_velocity_uncertainty() -> None:
    missing = replace(snapshot(ARMED), velocity_uncertainty=None)
    stale_snapshot = snapshot(ARMED, velocity_uncertainty_age=READING_LIMITS.stale_after + 0.01)
    not_a_number = snapshot(ARMED, velocity_uncertainty=math.nan)

    for unusable, message in [
        (missing, "no velocity uncertainty yet"),
        (stale_snapshot, "velocity uncertainty is 0.26 s old (stale after 0.25 s)"),
        (not_a_number, "velocity uncertainty isn't finite: nan m/s"),
    ]:
        assert judge(TakeOff(1.0), tick_context(unusable)) == Refused(
            (BrokenRule(SafetyRule.UNUSABLE_VELOCITY_UNCERTAINTY, message),)
        )


def test_a_take_off_is_approved_on_a_velocity_uncertainty_exactly_at_its_age_limit() -> None:
    at_the_limit = snapshot(ARMED, velocity_uncertainty_age=READING_LIMITS.stale_after)

    assert judge(TakeOff(1.0), tick_context(at_the_limit)) == Approved()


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
    assert get_safety_pre_check_failures(tick_context(stale_snapshot)) == ()
    for unusable, message in [
        (missing, "no velocity estimate yet"),
        (stale_snapshot, "velocity estimate is 0.26 s old (stale after 0.25 s)"),
        (infinite_up, "velocity estimate isn't finite: (0.00, 0.00, inf) m/s"),
        (not_a_number, "velocity estimate isn't finite: (nan, 0.00, 0.00) m/s"),
    ]:
        assert judge(TakeOff(1.0), tick_context(unusable)) == Refused(
            (BrokenRule(SafetyRule.UNUSABLE_VELOCITY_ESTIMATE, message),)
        )


def test_a_take_off_is_approved_on_a_velocity_estimate_exactly_at_its_age_limit() -> None:
    at_the_limit = replace(snapshot(ARMED), velocity_estimate=stamped(Vector3.ZERO, READING_LIMITS.stale_after))

    assert judge(TakeOff(1.0), tick_context(at_the_limit)) == Approved()


def test_an_estimate_reset_is_approved_only_on_the_floor() -> None:
    assert judge(ResetEstimate(), tick_context(snapshot(ARMED, velocity_uncertainty=NO_FLOW))) == Approved()
    flying = with_the_floor_below(snapshot(FLYING))
    assert get_refusing_rules(judge(ResetEstimate(), tick_context(flying))) == [SafetyRule.ALREADY_FLYING]
    lifted = with_down_range(snapshot(ON_THE_FLOOR), RangeReading.at_distance(0.3))
    assert get_refusing_rules(judge(ResetEstimate(), tick_context(lifted))) == [SafetyRule.NO_FLOOR_READING]
