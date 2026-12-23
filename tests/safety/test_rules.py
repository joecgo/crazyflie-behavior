"""The safety rules (ADR-0124): the safety pre-check and the judging of command requests."""

import math
from collections.abc import Callable
from dataclasses import replace

import pytest
from tests.default_tuning import READING_LIMITS, SAFETY_TUNING
from tests.safety.safety_test_helpers import ARMED, FLYING, ON_THE_FLOOR, snapshot, stamped

from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.safety.requests import (
    Arm,
    Chirp,
    CommandRequest,
    Hover,
    Land,
    MoveTo,
    ResetEstimate,
    SetVelocity,
    Silence,
    TakeOff,
    Tone,
    Verdict,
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


def test_a_fresh_snapshot_with_a_charged_battery_passes() -> None:
    assert get_safety_pre_check_failures(snapshot(FLYING), SAFETY_TUNING, READING_LIMITS) == []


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

    failures = get_safety_pre_check_failures(snapshot_with_age(limit + 0.01), SAFETY_TUNING, READING_LIMITS)

    assert get_safety_pre_check_failures(snapshot_with_age(limit), SAFETY_TUNING, READING_LIMITS) == []
    assert len(failures) == 1
    assert failures[0].startswith(f"{name} is ")


@pytest.mark.parametrize("missing", ["position_estimate", "drone_status", "battery_voltage", "down_range"])
def test_a_value_that_has_not_arrived_fails(missing: str) -> None:
    fresh = snapshot()
    if missing == "down_range":
        incomplete = replace(fresh, range_readings=replace(fresh.range_readings, down=None))
    else:
        incomplete = replace(fresh, **{missing: None})

    assert get_safety_pre_check_failures(incomplete, SAFETY_TUNING, READING_LIMITS) == [
        f"no {missing.replace('_', ' ')} yet"
    ]


@pytest.mark.parametrize(
    "reading", [RangeReading.out_of_range(), RangeReading.invalid()], ids=["out of range", "invalid"]
)
def test_a_down_range_with_no_distance_passes_the_pre_check(reading: RangeReading) -> None:
    """Such a reading has arrived and is fresh, so it doesn't end the flight."""
    over_a_drop = with_down_range(snapshot(FLYING), reading)

    assert get_safety_pre_check_failures(over_a_drop, SAFETY_TUNING, READING_LIMITS) == []


def test_a_failure_says_what_and_by_how_much() -> None:
    assert get_safety_pre_check_failures(snapshot(position_age=0.5), SAFETY_TUNING, READING_LIMITS) == [
        "position estimate is 0.50 s old (stale after 0.25 s)"
    ]


def test_a_battery_below_the_low_battery_limit_fails() -> None:
    assert (
        get_safety_pre_check_failures(
            snapshot(battery_voltage=SAFETY_TUNING.low_battery_voltage), SAFETY_TUNING, READING_LIMITS
        )
        == []
    )
    assert get_safety_pre_check_failures(
        snapshot(battery_voltage=SAFETY_TUNING.low_battery_voltage - 0.01), SAFETY_TUNING, READING_LIMITS
    ) == ["battery at 3.19 V (land below 3.20 V)"]


# A low reading needs a low one before it (ADR-0069). In the test above, the missing previous reading counts
# as low.


def test_two_battery_readings_in_a_row_below_the_low_battery_limit_fail() -> None:
    low_voltage = SAFETY_TUNING.low_battery_voltage - 0.01

    assert get_safety_pre_check_failures(
        snapshot(battery_voltage=low_voltage, previous_battery_voltage=low_voltage), SAFETY_TUNING, READING_LIMITS
    ) == ["battery at 3.19 V (land below 3.20 V)"]


def test_one_low_battery_reading_after_one_at_the_limit_passes() -> None:
    low_voltage = SAFETY_TUNING.low_battery_voltage - 0.01

    assert (
        get_safety_pre_check_failures(
            snapshot(battery_voltage=low_voltage, previous_battery_voltage=SAFETY_TUNING.low_battery_voltage),
            SAFETY_TUNING,
            READING_LIMITS,
        )
        == []
    )


def test_a_battery_reading_at_the_limit_after_a_low_one_passes() -> None:
    previous_low = SAFETY_TUNING.low_battery_voltage - 0.01

    assert (
        get_safety_pre_check_failures(
            snapshot(battery_voltage=SAFETY_TUNING.low_battery_voltage, previous_battery_voltage=previous_low),
            SAFETY_TUNING,
            READING_LIMITS,
        )
        == []
    )


@pytest.mark.parametrize("previous", [math.nan, math.inf])
def test_a_previous_battery_reading_that_isnt_finite_counts_as_low(previous: float) -> None:
    low_voltage = SAFETY_TUNING.low_battery_voltage - 0.01

    assert get_safety_pre_check_failures(
        snapshot(battery_voltage=low_voltage, previous_battery_voltage=previous), SAFETY_TUNING, READING_LIMITS
    ) == ["battery at 3.19 V (land below 3.20 V)"]
    assert (
        get_safety_pre_check_failures(
            snapshot(battery_voltage=SAFETY_TUNING.low_battery_voltage, previous_battery_voltage=previous),
            SAFETY_TUNING,
            READING_LIMITS,
        )
        == []
    )


def test_a_crashed_drone_fails() -> None:
    assert get_safety_pre_check_failures(snapshot(replace(FLYING, is_crashed=True)), SAFETY_TUNING, READING_LIMITS) == [
        "the drone reports a crash"
    ]


def test_a_tumbled_drone_fails() -> None:
    assert get_safety_pre_check_failures(snapshot(replace(FLYING, is_tumbled=True)), SAFETY_TUNING, READING_LIMITS) == [
        "the drone reports it has tumbled"
    ]


def test_every_failure_is_reported_not_just_the_first() -> None:
    failures = get_safety_pre_check_failures(
        snapshot(position_age=1.0, battery_voltage=3.0), SAFETY_TUNING, READING_LIMITS
    )

    assert len(failures) == 2


# --- Judging command requests ------------------------------------------------------


def test_arming_is_approved_on_the_floor_only() -> None:
    assert judge(Arm(), snapshot(ON_THE_FLOOR), SAFETY_TUNING, READING_LIMITS).is_approved
    assert judge(Arm(), snapshot(FLYING), SAFETY_TUNING, READING_LIMITS).message == "the drone is already flying"


def test_taking_off_needs_an_armed_drone_on_the_floor() -> None:
    assert judge(TakeOff(0.5), snapshot(ARMED), SAFETY_TUNING, READING_LIMITS).is_approved
    assert judge(TakeOff(0.5), snapshot(ON_THE_FLOOR), SAFETY_TUNING, READING_LIMITS).message == "the drone isn't armed"
    assert judge(TakeOff(0.5), snapshot(FLYING), SAFETY_TUNING, READING_LIMITS).message == "the drone is already flying"


def test_a_take_off_is_approved_at_the_take_off_voltage_and_refused_below_it() -> None:
    assert judge(
        TakeOff(0.5),
        snapshot(ARMED, battery_voltage=SAFETY_TUNING.take_off_battery_voltage),
        SAFETY_TUNING,
        READING_LIMITS,
    ).is_approved
    assert judge(
        TakeOff(0.5),
        snapshot(ARMED, battery_voltage=SAFETY_TUNING.take_off_battery_voltage - 0.01),
        SAFETY_TUNING,
        READING_LIMITS,
    ).message == ("battery at 3.61 V (take off from 3.62 V)")


def test_a_take_off_is_judged_on_the_latest_battery_reading_alone() -> None:
    voltage_below_take_off = SAFETY_TUNING.take_off_battery_voltage - 0.01
    after_a_low_one = snapshot(
        ARMED, battery_voltage=SAFETY_TUNING.take_off_battery_voltage, previous_battery_voltage=voltage_below_take_off
    )
    after_a_high_one = snapshot(
        ARMED, battery_voltage=voltage_below_take_off, previous_battery_voltage=SAFETY_TUNING.take_off_battery_voltage
    )

    assert judge(TakeOff(0.5), after_a_low_one, SAFETY_TUNING, READING_LIMITS).is_approved
    assert (
        judge(TakeOff(0.5), after_a_high_one, SAFETY_TUNING, READING_LIMITS).message
        == "battery at 3.61 V (take off from 3.62 V)"
    )


def test_a_take_off_is_refused_without_a_battery_voltage() -> None:
    no_battery = replace(snapshot(ARMED), battery_voltage=None)

    assert judge(TakeOff(0.5), no_battery, SAFETY_TUNING, READING_LIMITS).message == "no battery voltage yet"


@pytest.mark.parametrize("voltage", [math.nan, math.inf])
def test_a_take_off_is_refused_on_a_battery_voltage_that_isnt_finite(voltage: float) -> None:
    assert judge(TakeOff(0.5), snapshot(ARMED, battery_voltage=voltage), SAFETY_TUNING, READING_LIMITS).message == (
        f"battery voltage isn't finite: {voltage} V"
    )


@pytest.mark.parametrize("command_request", [Arm(), Hover(), Land()])
def test_only_a_take_off_is_judged_on_the_battery_voltage(command_request: CommandRequest) -> None:
    """A landing must never wait for a charged battery."""
    status = ON_THE_FLOOR if isinstance(command_request, Arm) else FLYING

    assert judge(
        command_request,
        snapshot(status, battery_voltage=SAFETY_TUNING.low_battery_voltage - 0.5),
        SAFETY_TUNING,
        READING_LIMITS,
    ).is_approved


@pytest.mark.parametrize("command_request", [Hover(), Land()])
@pytest.mark.parametrize("status", [ON_THE_FLOOR, ARMED, FLYING], ids=["on the floor", "armed", "flying"])
def test_hovering_and_landing_are_approved_whatever_the_drone_status_says(
    command_request: CommandRequest, status: DroneStatus
) -> None:
    """The adapter decides whether the drone may be flying (ADR-0039): the status lags a take-off."""
    assert judge(command_request, snapshot(status), SAFETY_TUNING, READING_LIMITS).is_approved


@pytest.mark.parametrize(
    ("command_request", "message"),
    [
        (SetVelocity(Vector3(0.1, 0.0, 0.0)), "steering mode waits for its speed envelope (backlog #211)"),
        (MoveTo(Vector3(1.0, 0.0, 0.5), 2.0), "move-to mode waits for its speed envelope (backlog #30)"),
    ],
)
def test_velocity_and_move_to_requests_are_refused_until_their_speed_envelopes_exist(
    command_request: CommandRequest, message: str
) -> None:
    assert judge(command_request, snapshot(FLYING), SAFETY_TUNING, READING_LIMITS) == Verdict.refused(message)


@pytest.mark.parametrize(
    ("command_request", "missing"),
    [
        (Arm(), "drone_status"),
        (TakeOff(0.5), "drone_status"),
        (ResetEstimate(), "drone_status"),
        (TakeOff(0.5), "position_estimate"),
    ],
)
def test_a_request_is_refused_while_a_value_its_rules_need_is_missing(
    command_request: CommandRequest, missing: str
) -> None:
    """Each rule refuses for the missing value itself (ADR-0124). Nothing else here would refuse the request."""
    incomplete = replace(snapshot(ARMED), **{missing: None})

    assert judge(command_request, snapshot(ARMED), SAFETY_TUNING, READING_LIMITS).is_approved
    assert judge(command_request, incomplete, SAFETY_TUNING, READING_LIMITS) == Verdict.refused(
        f"no {missing.replace('_', ' ')} yet"
    )


@pytest.mark.parametrize("command_request", [Hover(), Land()])
def test_hovering_and_landing_are_approved_without_a_drone_status(command_request: CommandRequest) -> None:
    """Approved whatever the status, even a missing one: the adapter decides if the drone may be flying (ADR-0039)."""
    no_status = replace(snapshot(FLYING), drone_status=None)

    assert judge(command_request, no_status, SAFETY_TUNING, READING_LIMITS).is_approved


# --- Judging buzzer requests (ADR-0053) ------------------------------------------------

BUZZER_REQUESTS: list[CommandRequest] = [Chirp(), Tone(440.0), Silence()]


@pytest.mark.parametrize("command_request", BUZZER_REQUESTS)
@pytest.mark.parametrize("status", [ON_THE_FLOOR, ARMED, FLYING], ids=["on the floor", "armed", "flying"])
def test_buzzer_requests_are_approved_whatever_the_drone_status_says(
    command_request: CommandRequest, status: DroneStatus
) -> None:
    """Nothing in the buzzer path moves the drone."""
    assert judge(command_request, snapshot(status), SAFETY_TUNING, READING_LIMITS).is_approved


@pytest.mark.parametrize("command_request", BUZZER_REQUESTS)
def test_buzzer_requests_are_approved_without_a_drone_status_or_a_charged_battery(
    command_request: CommandRequest,
) -> None:
    low_battery_and_no_status = replace(
        snapshot(battery_voltage=SAFETY_TUNING.low_battery_voltage - 0.5), drone_status=None
    )

    assert judge(command_request, low_battery_and_no_status, SAFETY_TUNING, READING_LIMITS).is_approved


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
        get_safety_pre_check_failures(
            replace(at_half_a_meter, velocity_uncertainty=stamped(0.04, 0.0)), SAFETY_TUNING, READING_LIMITS
        )
        == []
    )
    assert (
        get_safety_pre_check_failures(
            replace(at_half_a_meter, velocity_uncertainty=stamped(0.0499, 0.0)), SAFETY_TUNING, READING_LIMITS
        )
        == []
    )
    [at_the_limit] = get_safety_pre_check_failures(
        replace(at_half_a_meter, velocity_uncertainty=stamped(0.05, 0.0)), SAFETY_TUNING, READING_LIMITS
    )
    assert at_the_limit == "velocity uncertainty 0.050 m/s in flight, must be under 0.05 at 0.50 m: no flow"
    [low_down_at_the_limit] = get_safety_pre_check_failures(low_down, SAFETY_TUNING, READING_LIMITS)
    assert low_down_at_the_limit == "velocity uncertainty 0.030 m/s in flight, must be under 0.03 at 0.20 m: no flow"


def test_in_flight_with_a_missing_stale_or_non_finite_height_the_strictest_limit_applies() -> None:
    """Each of these fails the pre-check anyway; the message shows the limit used (ADR-0064)."""
    hovering = snapshot(FLYING, velocity_uncertainty=0.04)  # under the limit at 0.5 m
    missing = replace(hovering, position_estimate=None)
    stale_snapshot = snapshot(FLYING, velocity_uncertainty=0.04, position_age=READING_LIMITS.stale_after + 0.01)
    not_finite = with_estimate(hovering, position=Vector3(0.0, 0.0, math.nan))

    for unknown_height in (missing, stale_snapshot, not_finite):
        failures = get_safety_pre_check_failures(unknown_height, SAFETY_TUNING, READING_LIMITS)
        assert "velocity uncertainty 0.040 m/s in flight, must be under 0.03 at an unknown height: no flow" in failures
        assert len(failures) == 2  # the position estimate's own failure, too


def test_the_take_off_rule_keeps_its_flow_threshold_whatever_the_height() -> None:
    """Only the in-flight check's limit grows with height (ADR-0064): 0.04 is no flow for a take-off."""
    away_from_the_reset_point = Vector3(0.0, SAFETY_TUNING.take_off_max_distance_from_reset_point + 0.01, 0.5)
    with_flow = with_estimate(
        snapshot(ARMED, velocity_uncertainty=READING_LIMITS.flow_velocity_uncertainty * 0.99),
        position=away_from_the_reset_point,
    )
    without_flow = with_estimate(snapshot(ARMED, velocity_uncertainty=0.04), position=away_from_the_reset_point)

    assert not judge(
        TakeOff(1.0), with_flow, SAFETY_TUNING, READING_LIMITS
    ).is_approved  # with flow, the estimate is checked
    assert judge(TakeOff(1.0), without_flow, SAFETY_TUNING, READING_LIMITS).is_approved  # without, it isn't


def test_a_velocity_uncertainty_at_exactly_the_flow_threshold_is_no_flow_for_a_take_off() -> None:
    away_from_the_reset_point = Vector3(0.0, SAFETY_TUNING.take_off_max_distance_from_reset_point + 0.01, 0.0)
    at_the_threshold = with_estimate(
        snapshot(ARMED, velocity_uncertainty=READING_LIMITS.flow_velocity_uncertainty),
        position=away_from_the_reset_point,
    )

    assert judge(
        TakeOff(1.0), at_the_threshold, SAFETY_TUNING, READING_LIMITS
    ).is_approved  # no flow: the estimate isn't checked


def test_in_flight_a_missing_or_stale_velocity_uncertainty_fails() -> None:
    missing = replace(snapshot(FLYING), velocity_uncertainty=None)
    stale_snapshot = snapshot(FLYING, velocity_uncertainty_age=READING_LIMITS.stale_after + 0.01)

    assert get_safety_pre_check_failures(missing, SAFETY_TUNING, READING_LIMITS) == ["no velocity uncertainty yet"]
    assert "velocity uncertainty is" in get_safety_pre_check_failures(stale_snapshot, SAFETY_TUNING, READING_LIMITS)[0]


def test_on_the_floor_the_pre_check_ignores_the_velocity_uncertainty() -> None:
    dark_floor = snapshot(ARMED, velocity_uncertainty=NO_FLOW)

    assert get_safety_pre_check_failures(dark_floor, SAFETY_TUNING, READING_LIMITS) == []
    assert (
        get_safety_pre_check_failures(replace(dark_floor, velocity_uncertainty=None), SAFETY_TUNING, READING_LIMITS)
        == []
    )


def test_after_the_motors_stop_the_pre_check_ignores_the_velocity_uncertainty() -> None:
    # The drone status says flying for 2 s after the motors stop; "may be flying" doesn't (ADR-0060).
    landed_on_a_dark_floor = snapshot(FLYING, velocity_uncertainty=NO_FLOW, may_be_flying=False)

    assert get_safety_pre_check_failures(landed_on_a_dark_floor, SAFETY_TUNING, READING_LIMITS) == []


def test_while_the_drone_may_be_flying_the_pre_check_checks_the_velocity_uncertainty_whatever_the_status() -> None:
    assert (
        get_safety_pre_check_failures(
            snapshot(ARMED, velocity_uncertainty=NO_FLOW, may_be_flying=True), SAFETY_TUNING, READING_LIMITS
        )
        != []
    )


def test_during_the_initial_climb_the_pre_check_ignores_the_velocity_uncertainty() -> None:
    climbing_without_flow = snapshot(FLYING, velocity_uncertainty=NO_FLOW, is_in_initial_climb=True)

    assert get_safety_pre_check_failures(climbing_without_flow, SAFETY_TUNING, READING_LIMITS) == []


def test_a_take_off_is_refused_unless_the_down_range_reads_the_floor() -> None:
    above_the_floor = with_down_range(
        snapshot(ARMED), RangeReading.at_distance(READING_LIMITS.touchdown_down_range + 0.01)
    )
    no_distance = with_down_range(snapshot(ARMED), RangeReading.out_of_range())
    not_finite = with_down_range(snapshot(ARMED), RangeReading.at_distance(math.nan))
    missing = replace(snapshot(ARMED), range_readings=replace(snapshot(ARMED).range_readings, down=None))

    assert judge(
        TakeOff(1.0),
        with_down_range(snapshot(ARMED), RangeReading.at_distance(READING_LIMITS.touchdown_down_range)),
        SAFETY_TUNING,
        READING_LIMITS,
    ).is_approved
    for refused in (above_the_floor, no_distance, not_finite, missing):
        verdict = judge(TakeOff(1.0), refused, SAFETY_TUNING, READING_LIMITS)
        assert not verdict.is_approved
        assert "doesn't read the floor" in verdict.message


def test_with_flow_a_take_off_is_refused_when_the_estimate_moves() -> None:
    moving = Vector3(
        READING_LIMITS.floor_max_speed * 0.6, READING_LIMITS.floor_max_speed * 0.8, 0.0
    )  # exactly the limit
    nearly = Vector3(READING_LIMITS.floor_max_speed * 0.9, 0.0, 0.0)

    assert judge(
        TakeOff(1.0), with_estimate(snapshot(ARMED), velocity=nearly), SAFETY_TUNING, READING_LIMITS
    ).is_approved
    verdict = judge(TakeOff(1.0), with_estimate(snapshot(ARMED), velocity=moving), SAFETY_TUNING, READING_LIMITS)
    assert not verdict.is_approved
    assert "moving" in verdict.message


def test_with_flow_a_take_off_is_refused_away_from_the_reset_point() -> None:
    limit = SAFETY_TUNING.take_off_max_distance_from_reset_point
    at_the_limit = Vector3(limit * 0.6, -limit * 0.8, 0.02)

    assert judge(
        TakeOff(1.0), with_estimate(snapshot(ARMED), position=at_the_limit), SAFETY_TUNING, READING_LIMITS
    ).is_approved
    for past_it in (Vector3(limit + 0.01, 0.0, 0.0), Vector3(0.0, limit + 0.01, 0.0)):
        verdict = judge(TakeOff(1.0), with_estimate(snapshot(ARMED), position=past_it), SAFETY_TUNING, READING_LIMITS)
        assert not verdict.is_approved
        assert "reset point" in verdict.message


def test_without_flow_a_take_off_goes_ahead_whatever_the_estimate() -> None:
    runaway = with_estimate(
        snapshot(ARMED, velocity_uncertainty=NO_FLOW), position=Vector3(-87.0, 3.0, 0.0), velocity=Vector3(1.0, 0, 0)
    )

    assert judge(TakeOff(1.0), runaway, SAFETY_TUNING, READING_LIMITS).is_approved


def test_a_take_off_is_refused_without_a_fresh_velocity_uncertainty() -> None:
    missing = replace(snapshot(ARMED), velocity_uncertainty=None)
    stale_snapshot = snapshot(ARMED, velocity_uncertainty_age=READING_LIMITS.stale_after + 0.01)
    not_a_number = snapshot(ARMED, velocity_uncertainty=math.nan)

    assert judge(TakeOff(1.0), missing, SAFETY_TUNING, READING_LIMITS) == Verdict.refused("no velocity uncertainty yet")
    assert judge(TakeOff(1.0), stale_snapshot, SAFETY_TUNING, READING_LIMITS) == Verdict.refused(
        f"velocity uncertainty is {READING_LIMITS.stale_after + 0.01:.2f} s old "
        f"(stale after {READING_LIMITS.stale_after:g} s)"
    )
    assert judge(TakeOff(1.0), not_a_number, SAFETY_TUNING, READING_LIMITS) == Verdict.refused(
        "velocity uncertainty isn't finite: nan m/s"
    )


def test_a_take_off_is_approved_on_a_velocity_uncertainty_exactly_at_its_age_limit() -> None:
    assert judge(
        TakeOff(1.0),
        snapshot(ARMED, velocity_uncertainty_age=READING_LIMITS.stale_after),
        SAFETY_TUNING,
        READING_LIMITS,
    ).is_approved


@pytest.mark.parametrize("velocity_uncertainty", [0.01, NO_FLOW], ids=["with flow", "without flow"])
def test_a_take_off_is_refused_without_a_fresh_finite_velocity_estimate(velocity_uncertainty: float) -> None:
    """A velocity estimate that isn't finite isn't written, so the last finite one can go stale
    while the position estimate stays fresh (ADR-0101)."""
    base = snapshot(ARMED, velocity_uncertainty=velocity_uncertainty)
    missing = replace(base, velocity_estimate=None)
    stale_snapshot = replace(base, velocity_estimate=stamped(Vector3.ZERO, READING_LIMITS.stale_after + 0.01))
    not_finite = with_estimate(base, velocity=Vector3(0.0, 0.0, math.inf))

    assert (
        get_safety_pre_check_failures(stale_snapshot, SAFETY_TUNING, READING_LIMITS) == []
    )  # the safety pre-check doesn't check the velocity estimate
    assert judge(TakeOff(1.0), missing, SAFETY_TUNING, READING_LIMITS) == Verdict.refused("no velocity estimate yet")
    assert judge(TakeOff(1.0), stale_snapshot, SAFETY_TUNING, READING_LIMITS) == Verdict.refused(
        f"velocity estimate is {READING_LIMITS.stale_after + 0.01:.2f} s old "
        f"(stale after {READING_LIMITS.stale_after:g} s)"
    )
    assert judge(TakeOff(1.0), not_finite, SAFETY_TUNING, READING_LIMITS) == Verdict.refused(
        "velocity estimate isn't finite: (0.00, 0.00, inf) m/s"
    )


def test_a_take_off_is_approved_on_a_velocity_estimate_exactly_at_its_age_limit() -> None:
    at_the_limit = replace(snapshot(ARMED), velocity_estimate=stamped(Vector3.ZERO, READING_LIMITS.stale_after))

    assert judge(TakeOff(1.0), at_the_limit, SAFETY_TUNING, READING_LIMITS).is_approved


def test_an_estimate_reset_is_approved_only_on_the_floor() -> None:
    assert judge(
        ResetEstimate(), snapshot(ARMED, velocity_uncertainty=NO_FLOW), SAFETY_TUNING, READING_LIMITS
    ).is_approved
    # Reading the floor, so only the drone status can refuse it.
    flying = with_down_range(snapshot(FLYING), RangeReading.at_distance(0.0))
    assert not judge(ResetEstimate(), flying, SAFETY_TUNING, READING_LIMITS).is_approved
    lifted = with_down_range(snapshot(ON_THE_FLOOR), RangeReading.at_distance(0.3))
    assert not judge(ResetEstimate(), lifted, SAFETY_TUNING, READING_LIMITS).is_approved
