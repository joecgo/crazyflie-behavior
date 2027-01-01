"""The tick plan: what one tick does, worked out without a drone."""

from dataclasses import replace

import pytest
from tests.command_examples import APPROACH_FLOOR, CLIMB_LEVEL, HOVER, make_take_off
from tests.default_tuning import DECISION_TUNING, TAKE_OFF_AND_LANDING_TUNING, TICK_TUNING
from tests.limit_test_helpers import limit_cases_in_seconds
from tests.safety.safety_test_helpers import (
    ARMED,
    FLYING,
    IN_A_BLIND_DESCENT,
    IN_FLIGHT,
    IN_THE_FINAL_DESCENT,
    IN_THE_INITIAL_CLIMB,
    IN_THE_LANDING_APPROACH,
    IN_THE_STEADY_CLIMB,
    JUST_TOOK_OFF,
    NO_FLIGHT,
    NOW,
    get_rules,
    snapshot,
    with_down_range,
)
from tests.type_alias_helpers import one_case_per_class_in

from crazyflie_behavior.behaviors.behavior import Behavior, BehaviorStatus, Decision, LogMessage
from crazyflie_behavior.drone_commands import HighLevelDescent
from crazyflie_behavior.flight_state import (
    Cruise,
    FinalDescent,
    FlightPhase,
    FlightState,
    InitialClimb,
    LandingApproach,
    SentMovement,
    SteadyClimb,
)
from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.loop.tick_plan import (
    FlightEnd,
    TickPlan,
    TickStepState,
    is_run_done,
    plan_tick,
    request_flight_end,
)
from crazyflie_behavior.safety.limits import DecisionTuning
from crazyflie_behavior.safety.requests import (
    ApproachFloorRequest,
    ArmRequest,
    BuzzerRequest,
    ChirpRequest,
    FlightEndReason,
    MovementRequest,
    MoveToRequest,
    Refusal,
    SafetyRule,
    StopMotorsRequest,
)
from crazyflie_behavior.safety.tick_context import TickContext
from crazyflie_behavior.snapshot import RangeReading, Snapshot

HIGH = snapshot(FLYING)
"""At 0.5 m by the down range, with flow and a charged battery."""
LOW = with_down_range(snapshot(FLYING), RangeReading.at_distance(0.1))
"""Under the final descent height."""
LOW_BATTERY = snapshot(FLYING, battery_voltage=3.1)
OUTSIDE = MoveToRequest(Vector3(50.0, 0.0, 0.5))
"""Refused: outside the flight box."""


def asking_for(
    movement: MovementRequest | None = None,
    buzzer: BuzzerRequest | None = None,
    status: BehaviorStatus = BehaviorStatus.RUNNING,
    log_messages: tuple[LogMessage, ...] = (),
) -> Behavior[int]:
    """A behavior that asks for the same on every tick, and counts its ticks in its state. It raises once it's
    refused."""

    def decide(state: int, tick: TickContext, refusals: tuple[Refusal, ...]) -> Decision[int]:
        if refusals:
            raise RuntimeError("the behavior broke")
        return Decision(status, state + 1, movement, buzzer, log_messages=log_messages)

    return Behavior(0, decide)


def plan(
    flight_state: FlightState,
    tick_snapshot: Snapshot,
    behavior: Behavior[int],
    decision_tuning: DecisionTuning = DECISION_TUNING,
) -> TickPlan[int]:
    return plan_tick(TickStepState(flight_state, 0), tick_snapshot, False, behavior, decision_tuning, TICK_TUNING)


def test_the_same_values_give_the_same_plan() -> None:
    """Also after planning other ticks: nothing is kept between them."""
    ticks = [
        (NO_FLIGHT, snapshot(ARMED), asking_for()),
        (IN_THE_INITIAL_CLIMB, LOW, asking_for(CLIMB_LEVEL)),
        (IN_FLIGHT, HIGH, asking_for(HOVER, ChirpRequest())),
        (IN_FLIGHT, HIGH, asking_for(status=BehaviorStatus.FAILED)),
        (IN_FLIGHT, LOW_BATTERY, asking_for(HOVER)),
        (IN_THE_FINAL_DESCENT, LOW, asking_for()),
    ]

    plans = [plan(*tick) for tick in ticks]
    again = [plan(*tick) for tick in reversed(ticks)]

    assert again[::-1] == plans


def test_a_run_isnt_done_before_the_behavior_has_finished_a_tick() -> None:
    assert not is_run_done(TickStepState(NO_FLIGHT, 0))


# --- An error -----------------------------------------------------------------------------


def test_an_error_keeps_the_flight_end_and_the_attempts_before_it_and_sends_nothing() -> None:
    """They explain the error in the log and the recording. The tick step raises it."""
    no_speed = replace(TAKE_OFF_AND_LANDING_TUNING, landing_approach_speed=0.0)
    no_landing_works = replace(DECISION_TUNING, take_off_and_landing=no_speed)

    refused_then_broke = plan(IN_FLIGHT, HIGH, asking_for(OUTSIDE, ChirpRequest()))
    broke_the_landing = plan(IN_FLIGHT, LOW_BATTERY, asking_for(HOVER), no_landing_works)
    broke_it_after_the_behavior = plan(
        IN_FLIGHT, HIGH, asking_for(HOVER, ChirpRequest(), BehaviorStatus.FAILED), no_landing_works
    )

    assert str(refused_then_broke.error) == "the behavior broke"
    [attempt] = refused_then_broke.attempts
    assert [refusal.request for refusal in attempt.refusals] == [OUTSIDE]
    assert refused_then_broke.requests_to_send == ()
    assert str(broke_the_landing.error) == "Speed must be positive: 0.0"
    flight_end = broke_the_landing.next_state.flight_end
    assert flight_end is not None
    assert flight_end.reason is FlightEndReason.PRE_CHECK_FAILED
    assert get_rules(flight_end.pre_check_failures) == [SafetyRule.LOW_BATTERY]
    assert broke_the_landing.requests_to_send == ()
    assert str(broke_it_after_the_behavior.error) == "Speed must be positive: 0.0"
    assert broke_it_after_the_behavior.requests_to_send == ()  # not the chirp either


@pytest.mark.parametrize("status", [BehaviorStatus.SUCCEEDED, BehaviorStatus.FAILED], ids=lambda status: status.value)
def test_a_behavior_done_on_the_tick_of_its_take_off_is_an_error(status: BehaviorStatus) -> None:
    """The run would end with the drone climbing. The behavior's own reason still reaches the log."""
    reason = LogMessage.error("no room to hide")

    done = plan(NO_FLIGHT, snapshot(ARMED), asking_for(make_take_off(0.5), status=status, log_messages=(reason,)))

    assert f"reported {status.value} on the tick it asked for a take-off" in str(done.error)
    assert done.requests_to_send == ()
    assert done.log_messages == (reason,)


@pytest.mark.parametrize(
    ("seconds_since_the_flight_end", "is_an_error"),
    limit_cases_in_seconds(TICK_TUNING.flight_end_time_limit, crossed_at_the_limit=True),
)
def test_a_drone_still_flying_at_the_flight_ends_time_limit_is_an_error(
    seconds_since_the_flight_end: float, is_an_error: bool
) -> None:
    """A landing that never ends: the program then sends the last-resort landing."""
    over = TickStepState(
        IN_FLIGHT,
        0,
        flight_end=FlightEnd(FlightEndReason.STOP_REQUEST, NOW - seconds_since_the_flight_end),
    )
    on_the_floor = replace(over, flight_state=NO_FLIGHT)

    tick_plan = plan_tick(over, HIGH, False, asking_for(), DECISION_TUNING, TICK_TUNING)
    floor_plan = plan_tick(on_the_floor, snapshot(ARMED), False, asking_for(), DECISION_TUNING, TICK_TUNING)

    assert isinstance(tick_plan.error, TimeoutError) == is_an_error
    assert floor_plan.error is None


# --- The flight end (ADR-0083) --------------------------------------------------------------

BLIND_DESCENT_STARTED = SentMovement(
    HighLevelDescent(2.6, 8.7), FinalDescent(is_level=False), NOW - 60.0, NOW - 60.0, highest_down_distance=None
)
NEEDS_A_COMMAND: dict[type, list[tuple[FlightState, Snapshot, bool]]] = {
    type(None): [(NO_FLIGHT, snapshot(ARMED), False), (JUST_TOOK_OFF, LOW, False)],
    InitialClimb: [(IN_THE_INITIAL_CLIMB, LOW, True), (IN_THE_INITIAL_CLIMB, HIGH, True)],
    SteadyClimb: [(IN_THE_STEADY_CLIMB, HIGH, True)],
    Cruise: [(IN_FLIGHT, HIGH, False)],
    LandingApproach: [(IN_THE_LANDING_APPROACH, HIGH, True), (IN_THE_LANDING_APPROACH, LOW, True)],
    FinalDescent: [
        (IN_THE_FINAL_DESCENT, LOW, True),
        (IN_A_BLIND_DESCENT, LOW, False),
        (replace(IN_A_BLIND_DESCENT, latest_movement=BLIND_DESCENT_STARTED), LOW, True),
    ],
}
"""By phase: whether the drone needs a command on that tick, so a behavior that only chirps ends the flight."""


@pytest.mark.parametrize("phase_type", one_case_per_class_in(FlightPhase))
def test_a_phase_that_needed_a_command_and_got_none_ends_the_flight_and_lands_on_that_tick(phase_type: type) -> None:
    """The firmware cuts the motors once a setpoint stream has stopped for 2 s."""
    for flight_state, tick_snapshot, is_flight_request_needed in NEEDS_A_COMMAND[phase_type]:
        only_chirps = plan(flight_state, tick_snapshot, asking_for(buzzer=ChirpRequest()))

        landing = only_chirps.failsafe_landing_request
        assert only_chirps.error is None
        assert (landing is not None) == is_flight_request_needed
        expected_end = FlightEnd(FlightEndReason.NO_COMMAND, NOW) if is_flight_request_needed else None
        assert only_chirps.next_state.flight_end == expected_end
        chirp = only_chirps.attempts[0].judged_requests[0]
        sent = [(approved.request, approved.verdict) for approved in only_chirps.requests_to_send]
        expected = [chirp] if landing is None else [landing, chirp]
        assert sent == [(judged.request, judged.verdict) for judged in expected]


def test_arming_isnt_the_command_a_phase_needs() -> None:
    """It takes the movement slot, but feeds no setpoint stream. It's only approved once the drone status says the
    climb never lifted."""
    never_lifted = replace(IN_THE_INITIAL_CLIMB, flight_started_at=NOW - 10.0)

    only_arms = plan(never_lifted, snapshot(ARMED), asking_for(ArmRequest()))

    assert [refusal.request for refusal in only_arms.attempts[0].refusals] == []
    assert only_arms.next_state.flight_end == FlightEnd(FlightEndReason.NO_COMMAND, NOW)


@pytest.mark.parametrize("movement", [HOVER, APPROACH_FLOOR], ids=lambda movement: type(movement).__name__)
def test_a_flight_ends_landing_takes_the_place_of_the_movement(movement: MovementRequest) -> None:
    """A behavior done in the air may ask for a move or a landing step on the same tick (ADR-0133)."""
    done_in_the_air = plan(IN_FLIGHT, HIGH, asking_for(movement, ChirpRequest(), BehaviorStatus.SUCCEEDED))

    assert [type(judged.request) for judged in done_in_the_air.requests_to_send] == [ApproachFloorRequest, ChirpRequest]


@pytest.mark.parametrize(
    ("flight_state", "tick_snapshot", "landing_step"),
    [
        (IN_FLIGHT, HIGH, ApproachFloorRequest),
        (IN_FLIGHT, LOW_BATTERY, ApproachFloorRequest),
        (NO_FLIGHT, snapshot(ARMED), StopMotorsRequest),
    ],
    ids=["in flight", "in flight with a low battery", "on the floor"],
)
def test_a_stop_request_ends_the_flight_and_starts_the_landing_instead_of_the_behavior(
    flight_state: FlightState, tick_snapshot: Snapshot, landing_step: type
) -> None:
    """It comes before that tick's safety pre-check, so a low battery can't count as the failsafe, which the failsafe
    program's pass needs (ADR-0041)."""
    state = TickStepState(flight_state, 0)

    landing = plan_tick(state, tick_snapshot, True, asking_for(HOVER), DECISION_TUNING, TICK_TUNING)

    assert landing.next_state.flight_end == FlightEnd(FlightEndReason.STOP_REQUEST, tick_snapshot.time)
    assert landing.attempts == ()
    assert [type(approved.request) for approved in landing.requests_to_send] == [landing_step]


def test_a_flight_end_asked_for_between_ticks_starts_on_the_next_one() -> None:
    """After an error that ended the tick loop. It comes before that tick's safety pre-check, and the landing's time
    limit counts from that tick."""
    asked = request_flight_end(TickStepState(IN_FLIGHT, 0), FlightEndReason.ERROR)

    landing = plan_tick(asked, LOW_BATTERY, False, asking_for(HOVER), DECISION_TUNING, TICK_TUNING)

    assert landing.next_state.flight_end == FlightEnd(FlightEndReason.ERROR, LOW_BATTERY.time)
    assert [type(approved.request) for approved in landing.requests_to_send] == [ApproachFloorRequest]


@pytest.mark.parametrize("first_reason", FlightEndReason, ids=lambda reason: reason.name)
def test_a_flight_end_never_clears_and_keeps_its_first_reason(first_reason: FlightEndReason) -> None:
    """Whatever comes after it, and the behavior never runs again. So a low battery after a stop request can't count as
    the failsafe, which the failsafe program's pass needs (ADR-0041)."""
    first = FlightEnd(first_reason, NOW - 1.0)
    state = TickStepState(IN_FLIGHT, 0, behavior_status=BehaviorStatus.RUNNING, flight_end=first)
    not_over_yet = plan(IN_FLIGHT, LOW_BATTERY, asking_for(HOVER))
    assert not_over_yet.next_state.flight_end is not None  # this snapshot can end a flight, so the loop can too

    for tick_snapshot in (LOW_BATTERY, HIGH, HIGH):
        for other_reason in FlightEndReason:
            state = request_flight_end(state, other_reason)
        tick_plan = plan_tick(state, tick_snapshot, True, asking_for(HOVER), DECISION_TUNING, TICK_TUNING)
        state = tick_plan.next_state

        assert state.flight_end == first
        assert state.behavior_status is BehaviorStatus.INTERRUPTED
        assert tick_plan.attempts == ()
        assert [type(judged.request) for judged in tick_plan.requests_to_send] == [ApproachFloorRequest]
