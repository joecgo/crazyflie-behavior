"""The tick step for flying: its order, what it sends, the flight end, and whole flights on the mock adapter."""

import itertools
import logging
from collections.abc import Callable
from dataclasses import replace
from typing import Any

import pytest
from tests.command_examples import HOVER, REQUEST_EXAMPLES, make_take_off_step
from tests.default_tuning import DECISION_TUNING, HOVER_TEST_TUNING, RESCUE_LANDING_TUNING, TICK_TUNING
from tests.loop.flight_test_helpers import (
    LANDING,
    TICK_PERIOD,
    WHOLE_FLIGHT,
    FakeRecorder,
    WatchedDrone,
    connect,
    fly,
    fly_through_an_error,
    get_steps,
    tick_until,
)
from tests.safety.safety_test_helpers import ARMED, ON_THE_FLOOR, get_refusing_rules, get_rules
from tests.type_alias_helpers import one_case_per_class_in

from crazyflie_behavior.behaviors.behavior import Behavior, BehaviorStatus, Decision, LogMessage
from crazyflie_behavior.behaviors.hover_test import make_hover_test
from crazyflie_behavior.behaviors.rescue_landing import make_rescue_landing
from crazyflie_behavior.drone.connection_helpers import LinkClosure
from crazyflie_behavior.drone.mock_adapter import MockAdapter
from crazyflie_behavior.drone_commands import (
    Arm,
    Chirp,
    DroneCommand,
    HighLevelDescent,
    HighLevelMove,
    LevelSetpoint,
    ResetEstimate,
    StartTakeOff,
    StopMotors,
    VelocitySetpoint,
)
from crazyflie_behavior.flight_state import FlightState, PhaseEndReason
from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.loop import tick_logger
from crazyflie_behavior.loop.tick_step import BehaviorTickStep
from crazyflie_behavior.recording.recorder import TickStepRecord
from crazyflie_behavior.safety.approved_commands import ApprovedPlainCommand, JudgedRequest
from crazyflie_behavior.safety.requests import (
    ArmRequest,
    BrokenRule,
    BuzzerRequest,
    ChirpRequest,
    CommandRequest,
    FlightEndReason,
    MovementRequest,
    MoveToRequest,
    Refusal,
    Refused,
    ResetEstimateRequest,
    SafetyRule,
    SetVelocityRequest,
    SilenceRequest,
    StopMotorsRequest,
    ToneRequest,
)
from crazyflie_behavior.safety.rules import judge
from crazyflie_behavior.safety.tick_context import TickContext
from crazyflie_behavior.snapshot import DroneStatus, RangeReading, Snapshot, Stamped
from crazyflie_behavior.timing.clock import SimClock

HOVER_TEST = make_hover_test(replace(HOVER_TEST_TUNING, hover_duration=2.0))
RESCUE_LANDING = make_rescue_landing(RESCUE_LANDING_TUNING)
STEERING = SetVelocityRequest(Vector3(0.5, 0.0, 0.0))
"""Always refused: steering mode has no speed envelope yet."""


def asking_once(*movements: MovementRequest) -> Behavior[bool]:
    """A behavior that asks for a chirp and for each of `movements` in turn on its first tick, until one isn't refused.
    Then for nothing. Its state is whether it has asked."""

    def decide(has_asked: bool, tick: TickContext, refusals: tuple[Refusal, ...]) -> Decision[bool]:
        if has_asked:
            return Decision(BehaviorStatus.RUNNING, has_asked)
        return Decision(BehaviorStatus.RUNNING, True, movement=movements[len(refusals)], buzzer=ChirpRequest())

    return Behavior(False, decide)


def taking_off(
    *,
    status_when_up: BehaviorStatus = BehaviorStatus.RUNNING,
    buzzer: BuzzerRequest | None = None,
    states: list[str] | None = None,
) -> Behavior[str]:
    """A behavior that arms, takes off to 0.5 m and goes on until it's done, which is never by default. It asks for
    `buzzer` beside every step of the climb, and adds the state each decision started from to `states`."""

    def decide(state: str, tick: TickContext, refusals: tuple[Refusal, ...]) -> Decision[str]:
        if states is not None:
            states.append(state)
        status, position = tick.snapshot.drone_status, tick.snapshot.position_estimate
        assert status is not None
        assert position is not None
        if not status.value.is_armed:
            movement = ArmRequest() if state == "on the floor" else None
            return Decision(BehaviorStatus.RUNNING, "arming", movement=movement)
        step = make_take_off_step(tick, 0.5)
        if step is not None:
            return Decision(BehaviorStatus.RUNNING, "climbing", movement=step, buzzer=buzzer)
        is_up = position.value.z >= 0.5
        return Decision(status_when_up if is_up else BehaviorStatus.RUNNING, "cruising" if is_up else state)

    return Behavior("on the floor", decide)


def taken_over(clock: SimClock) -> MockAdapter:
    """A mock drone that hovers at 0.5 m once connected."""
    return MockAdapter(clock, take_over_flight=True)


def is_hovering(drone: MockAdapter) -> bool:
    return drone.fake_drone.position.z >= 0.5


# --- The order --------------------------------------------------------------------


@pytest.mark.parametrize("is_battery_low", [False, True], ids=["pre-check passed", "pre-check failed"])
def test_a_tick_runs_its_steps_in_order(is_battery_low: bool, sim_clock: SimClock) -> None:
    """The movement goes out first, then the buzzer, then the estimate reset, which has no slot (ADR-0054). A failed
    pre-check skips the behavior. On the floor its landing is a motor stop, which ends the run on that tick."""
    events: list[object] = []
    drone = MockAdapter(sim_clock)

    def take_snapshot(dt: float) -> Snapshot:
        events.append("snapshot")
        return drone.take_snapshot(dt)

    def ask_for_three(state: None, tick: TickContext, refusals: tuple[Refusal, ...]) -> Decision[None]:
        events.append("behavior")
        return Decision(
            BehaviorStatus.RUNNING,
            state,
            estimate_reset=ResetEstimateRequest(),
            buzzer=ChirpRequest(),
            movement=ArmRequest(),
        )

    class NotesTheRecord(FakeRecorder):
        def record_tick(self, record: TickStepRecord) -> None:
            events.append("record")

    interface = replace(drone.make_interface(), take_snapshot=take_snapshot, send=events.append)
    tick_step = connect(interface, Behavior(None, ask_for_three), NotesTheRecord())
    if is_battery_low:
        drone.set_battery_voltage(3.0)

    is_done = tick_step.run(sim_clock.now(), TICK_PERIOD)

    decided = [StopMotors()] if is_battery_low else ["behavior", Arm(), Chirp(), ResetEstimate()]
    assert events == ["snapshot", *decided, "record"]
    assert is_done == is_battery_low


# --- Whole hover tests ----------------------------------------------------------------


def test_a_behavior_done_on_the_floor_ends_the_run_with_no_flight_end(sim_clock: SimClock) -> None:
    drone = MockAdapter(sim_clock)
    recorder = FakeRecorder()
    tick_step = connect(drone, HOVER_TEST, recorder)

    fly(tick_step, sim_clock)

    assert get_steps(drone.sent_commands) == WHOLE_FLIGHT
    assert tick_step.run_result.behavior_status is BehaviorStatus.SUCCEEDED
    assert recorder.records[-1].flight_end_reason is None


def test_a_low_battery_mid_hover_lands_the_drone_before_the_run_ends(
    sim_clock: SimClock, caplog: pytest.LogCaptureFixture
) -> None:
    drone = MockAdapter(sim_clock)
    tick_step = connect(drone, HOVER_TEST)
    tick_until(tick_step, sim_clock, lambda: is_hovering(drone))

    drone.set_battery_voltage(3.1)
    fly(tick_step, sim_clock)

    assert get_steps(drone.sent_commands) == WHOLE_FLIGHT
    assert not drone.fake_drone.is_flying
    assert get_rules(tick_step.run_result.pre_check_failures) == [SafetyRule.LOW_BATTERY]
    assert "battery at 3.10 V" in caplog.text


def test_a_link_gone_quiet_mid_hover_lands_the_drone_without_the_down_range(
    sim_clock: SimClock, caplog: pytest.LogCaptureFixture
) -> None:
    drone = MockAdapter(sim_clock)
    tick_step = connect(drone, HOVER_TEST)
    tick_until(tick_step, sim_clock, lambda: is_hovering(drone))

    drone.stop_telemetry()
    fly(tick_step, sim_clock)

    assert get_steps(drone.sent_commands)[-3:] == [HighLevelMove, HighLevelDescent, StopMotors]
    [blind] = [record for record in caplog.records if record.getMessage().startswith("Sending DescendBlindRequest(")]
    assert blind.levelno == logging.WARNING


# --- The flight end (ADR-0083) ------------------------------------------------------


def test_a_stop_request_in_flight_lands_the_drone_and_skips_the_behavior_until_the_drone_is_down(
    sim_clock: SimClock, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger="crazyflie_behavior")
    drone = MockAdapter(sim_clock)
    states: list[str] = []
    tick_step = connect(drone, taking_off(states=states))
    tick_until(tick_step, sim_clock, lambda: is_hovering(drone))
    decisions_before_the_stop_request = len(states)

    fly(tick_step, sim_clock, is_stop_requested=True)

    assert len(states) == decisions_before_the_stop_request
    assert get_steps(drone.sent_commands) == WHOLE_FLIGHT
    assert tick_step.run_result.behavior_status is BehaviorStatus.INTERRUPTED  # the flight end cut it off while it ran
    assert tick_step.run_result.pre_check_failures == ()  # so it can't count as the failsafe program's pass
    [interruption] = [message for message in caplog.messages if "interrupted" in message]
    assert interruption == "The behavior was interrupted in climbing: a stop request"
    [landing] = [message for message in caplog.messages if message.startswith("Sending ApproachFloorRequest(")]
    assert caplog.messages.index(interruption) < caplog.messages.index(landing)


def test_a_stop_request_on_the_floor_sends_a_motor_stop_and_ends_the_run_on_that_tick(sim_clock: SimClock) -> None:
    drone = MockAdapter(sim_clock)
    states: list[str] = []
    tick_step = connect(drone, taking_off(states=states))

    is_done = tick_step.run(sim_clock.now(), TICK_PERIOD, is_stop_requested=True)

    assert is_done
    assert drone.sent_commands == [StopMotors()]
    assert states == []
    assert tick_step.run_result.behavior_status is None  # it never ran


def test_a_behavior_done_in_flight_sets_the_flight_end_and_the_drone_lands_before_the_run_ends(
    sim_clock: SimClock,
) -> None:
    drone = MockAdapter(sim_clock)
    states: list[str] = []
    recorder = FakeRecorder()
    tick_step = connect(drone, taking_off(status_when_up=BehaviorStatus.FAILED, states=states), recorder)

    fly(tick_step, sim_clock)

    reasons = [record.flight_end_reason for record in recorder.records if record.flight_end_reason is not None]
    assert reasons == [FlightEndReason.BEHAVIOR_DONE_IN_FLIGHT]
    assert get_steps(drone.sent_commands) == WHOLE_FLIGHT
    assert "cruising" not in states  # it never ran again
    assert tick_step.run_result.behavior_status is BehaviorStatus.FAILED  # kept through the landing, for the exit code


def test_a_behavior_that_reports_interrupted_itself_raises(sim_clock: SimClock) -> None:
    def report_interrupted(state: None, tick: TickContext, refusals: tuple[Refusal, ...]) -> Decision[None]:
        return Decision(BehaviorStatus.INTERRUPTED, state)

    tick_step = connect(MockAdapter(sim_clock), Behavior(None, report_interrupted))

    with pytest.raises(RuntimeError, match="only the tick plan sets"):
        tick_step.run(sim_clock.now(), TICK_PERIOD)


# --- Landings ---------------------------------------------------------------------------

FAR_AWAY = MoveToRequest(Vector3(1.0, 1.0, 0.5))
"""7 s away."""
CLOSE_BY = MoveToRequest(Vector3(0.05, 0.0, 0.5))
"""0.5 s away."""


@pytest.mark.parametrize("is_battery_low", [False, True], ids=["stop request", "low battery"])
@pytest.mark.parametrize(
    ("behavior", "ticks", "starts_on_the_floor"),
    [
        (asking_once(FAR_AWAY), 20, False),
        (asking_once(CLOSE_BY), 20, False),
        (asking_once(HOVER), 5, False),
        (taking_off(), 15, True),
    ],
    ids=["in a move", "after a move", "in a hover", "in the steady climb"],
)
def test_a_landing_starts_on_its_way_down_at_once(
    behavior: Behavior[Any], ticks: int, starts_on_the_floor: bool, is_battery_low: bool, sim_clock: SimClock
) -> None:
    """It brakes a move on the way, so it never waits for one or hovers first."""
    drone = MockAdapter(sim_clock) if starts_on_the_floor else taken_over(sim_clock)
    tick_step = connect(drone, behavior)
    for _ in range(ticks):
        assert not tick_step.run(sim_clock.now(), TICK_PERIOD)
        sim_clock.advance(TICK_PERIOD)
    sent_before = len(drone.sent_commands)

    if is_battery_low:
        drone.set_battery_voltage(3.0)
    fly(tick_step, sim_clock, is_stop_requested=not is_battery_low)

    # A low battery counts from its second reading on, so the climb goes on until then (ADR-0069).
    goes_on_first = is_battery_low and starts_on_the_floor
    expected = [VelocitySetpoint, *LANDING] if goes_on_first else LANDING
    assert get_steps(drone.sent_commands[sent_before:]) == expected


def test_a_rescue_landing_starts_from_the_flight_state_connect_returned(sim_clock: SimClock) -> None:
    drone = WatchedDrone(sim_clock, take_over_flight=True)
    tick_step = connect(drone, RESCUE_LANDING)

    fly(tick_step, sim_clock)

    assert drone.stops_in_the_air == []
    assert get_steps(drone.commands) == LANDING
    assert tick_step.run_result.behavior_status is BehaviorStatus.SUCCEEDED


def test_disconnecting_after_a_failed_connect_says_theres_no_flight_state(sim_clock: SimClock) -> None:
    """So the adapter knows it never found out whether the drone flies."""
    given: list[FlightState | None] = []

    def fail_to_connect() -> FlightState:
        raise ConnectionError("no link")

    interface = replace(MockAdapter(sim_clock).make_interface(), connect=fail_to_connect, disconnect=given.append)
    tick_step = BehaviorTickStep(interface, HOVER_TEST, DECISION_TUNING, TICK_TUNING)

    with pytest.raises(ConnectionError, match="no link"):
        tick_step.connect()
    tick_step.disconnect()

    assert given == [None]


def test_a_take_off_that_never_lifts_ends_with_a_motor_stop(sim_clock: SimClock) -> None:
    """Without one, the flight would still be started at the close, which sends the last-resort landing."""
    drone = MockAdapter(sim_clock)

    def send_all_but_setpoints(command: DroneCommand) -> None:
        if not isinstance(command, StartTakeOff | LevelSetpoint):
            drone.send(command)

    tick_step = connect(replace(drone.make_interface(), send=send_all_but_setpoints), HOVER_TEST)

    fly(tick_step, sim_clock)
    tick_step.disconnect()

    assert drone.sent_commands == [Arm(), StopMotors()]
    assert drone.link_closure is LinkClosure.WAIT_FOR_NOT_FLYING


# --- A send that raises -----------------------------------------------------------------
# As when the link breaks: the command may have gone out, or not.


def lose_the_down_range(tick_number: int, snapshot: Snapshot) -> Snapshot:
    down = Stamped(RangeReading.invalid(), snapshot.time, None)
    return replace(snapshot, range_readings=replace(snapshot.range_readings, down=down))


@pytest.mark.parametrize("breaks", ["before", "after"])
@pytest.mark.parametrize(
    ("command_type", "change_snapshot"),
    [
        (VelocitySetpoint, None),
        (LevelSetpoint, None),
        (HighLevelDescent, lose_the_down_range),
        (StopMotors, None),
    ],
    ids=["an approach", "a level descent", "a blind descent", "a motor stop"],
)
def test_a_command_whose_send_raised_is_sent_again(
    command_type: type, change_snapshot: Callable[[int, Snapshot], Snapshot] | None, breaks: str, sim_clock: SimClock
) -> None:
    """Our code can't know whether it went out. If it did, its setpoint stream has to be fed. If it didn't, waiting for
    the descent to end would stop the motors in the air."""

    def break_the_first(_number: int, command: DroneCommand) -> str | None:
        is_first = [type(earlier) for earlier in drone.commands].count(command_type) == 1
        return breaks if isinstance(command, command_type) and is_first else None

    drone = WatchedDrone(sim_clock, take_over_flight=True, change_snapshot=change_snapshot, breaks_on=break_the_first)
    tick_step = connect(drone, RESCUE_LANDING)

    fly_through_an_error(tick_step, sim_clock)

    broken_at = [type(command) for command in drone.commands].index(command_type)
    assert type(drone.commands[broken_at + 1]) is command_type
    assert drone.stops_in_the_air == []
    assert drone.longest_setpoint_pause == pytest.approx(TICK_PERIOD, abs=TICK_PERIOD * 1.01)
    assert drone.commands[-1] == StopMotors()
    assert not drone.mock.fake_drone.is_flying


@pytest.mark.parametrize("breaks", ["before", "after"])
def test_a_take_off_whose_send_raised_still_gets_a_landing(breaks: str, sim_clock: SimClock) -> None:
    drone = WatchedDrone(
        sim_clock, breaks_on=lambda _number, command: breaks if isinstance(command, StartTakeOff) else None
    )
    tick_step = connect(drone, HOVER_TEST)

    fly_through_an_error(tick_step, sim_clock)

    assert get_steps(drone.commands) == [Arm, StartTakeOff, LevelSetpoint, StopMotors]
    assert drone.stops_in_the_air == []


# --- What's sent --------------------------------------------------------------------------


def asking_always(request: CommandRequest) -> Behavior[None]:
    """A behavior that asks for one request, also after it's refused."""

    def decide(state: None, tick: TickContext, refusals: tuple[Refusal, ...]) -> Decision[None]:
        match request:
            case ChirpRequest() | ToneRequest() | SilenceRequest():
                return Decision(BehaviorStatus.RUNNING, state, buzzer=request)
            case ResetEstimateRequest():
                return Decision(BehaviorStatus.RUNNING, state, estimate_reset=request)
            case _:
                return Decision(BehaviorStatus.RUNNING, state, movement=request)

    return Behavior(None, decide)


@pytest.mark.parametrize("request_type", one_case_per_class_in(CommandRequest))
def test_only_what_the_safety_rules_approved_reaches_the_drone(request_type: type, sim_clock: SimClock) -> None:
    """On the floor, where every step of a climb and a landing but the motor stop is refused."""
    drone = MockAdapter(sim_clock)
    recorder = FakeRecorder()
    request = REQUEST_EXAMPLES[request_type]

    connect(drone, asking_always(request), recorder).run(sim_clock.now(), TICK_PERIOD)

    [record] = recorder.records
    verdict = judge(request, TickContext(record.snapshot, record.flight_state, DECISION_TUNING), None)
    assert drone.sent_commands == ([] if isinstance(verdict, Refused) else [verdict.command])


def test_a_chirp_sent_after_a_climb_step_keeps_the_climbs_new_phase(sim_clock: SimClock) -> None:
    """The chirp was approved in the phase from before that step. Going back to it would start the climb again."""
    drone = MockAdapter(sim_clock)
    tick_step = connect(drone, taking_off(buzzer=ChirpRequest()))

    tick_until(tick_step, sim_clock, lambda: is_hovering(drone))

    assert [type(command) for command in drone.sent_commands].count(HighLevelMove) == 1


# --- The log (ADR-0129) -------------------------------------------------------------


def test_a_repeated_setpoint_logs_one_sending_line(sim_clock: SimClock, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger="crazyflie_behavior")

    fly(connect(MockAdapter(sim_clock), HOVER_TEST), sim_clock)

    sending = [message.split("(")[0] for message in caplog.messages if message.startswith("Sending ")]
    climb = ["Arm", "TakeOffRequest", "ClimbSteadyRequest", "ClimbToRequest"]
    landing = ["ApproachFloorRequest", "DescendLevelRequest", "StopMotors"]
    assert sending == [f"Sending {step}" for step in [*climb, *landing]]


@pytest.mark.parametrize(
    ("status", "level", "answer"),
    [
        (ARMED, logging.INFO, "armed yes, can arm yes, locked no"),
        (replace(ON_THE_FLOOR, is_locked=True), logging.WARNING, "armed no, can arm yes, locked yes"),
    ],
    ids=["armed", "locked"],
)
def test_an_arm_request_logs_what_the_drone_reports(
    status: DroneStatus, level: int, answer: str, sim_clock: SimClock, caplog: pytest.LogCaptureFixture
) -> None:
    """The drone never says why it refuses one."""
    caplog.set_level(logging.INFO, logger="crazyflie_behavior")

    def report_status(_tick_number: int, snapshot: Snapshot) -> Snapshot:
        return replace(snapshot, drone_status=Stamped(status, snapshot.time - 0.25, None))

    drone = WatchedDrone(sim_clock, change_snapshot=report_status)
    connect(drone, asking_always(ArmRequest())).run(sim_clock.now(), TICK_PERIOD)

    assert [(record.levelno, record.getMessage()) for record in caplog.records] == [
        (logging.INFO, "Sending Arm()"),
        (level, f"Arm requested. The drone status, 0.25 s old: {answer}."),
    ]


def test_a_commands_log_line_comes_before_its_call(sim_clock: SimClock, caplog: pytest.LogCaptureFixture) -> None:
    """So after a call that hangs, the log's last line says which one. Here the call raises instead."""
    caplog.set_level(logging.INFO, logger="crazyflie_behavior")
    drone = WatchedDrone(sim_clock, breaks_on=lambda _number, _command: "before")

    with pytest.raises(RuntimeError, match="the send broke"):
        connect(drone, asking_always(StopMotorsRequest())).run(sim_clock.now(), TICK_PERIOD)

    assert caplog.messages == ["Sending StopMotors()"]


def test_a_moves_log_line_also_has_the_command_the_safety_layer_made(
    sim_clock: SimClock, caplog: pytest.LogCaptureFixture
) -> None:
    """A move's request doesn't hold its command, so the log is where its duration shows."""
    caplog.set_level(logging.INFO, logger="crazyflie_behavior")

    connect(taken_over(sim_clock), asking_always(CLOSE_BY)).run(sim_clock.now(), TICK_PERIOD)

    [sending] = [message for message in caplog.messages if message.startswith("Sending ")]
    assert sending.startswith(f"Sending {CLOSE_BY} as HighLevelMove(")


def give_up_when_refused(state: None, tick: TickContext, refusals: tuple[Refusal, ...]) -> Decision[None]:
    """Asks for something that's always refused, then ends failed with its reason."""
    if refusals:
        return Decision(BehaviorStatus.FAILED, state, log_messages=(LogMessage.error("Gave up: refused"),))
    return Decision(BehaviorStatus.RUNNING, state, movement=STEERING)


def keep_steering(state: None, tick: TickContext, refusals: tuple[Refusal, ...]) -> Decision[None]:
    """Asks for something that's always refused, then hovers."""
    return Decision(BehaviorStatus.RUNNING, state, movement=HOVER if refusals else STEERING)


def test_an_error_in_the_tick_logger_is_logged_and_the_landing_still_goes_out(
    sim_clock: SimClock, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    drone = taken_over(sim_clock)

    def break_on(_broken_rules: tuple[BrokenRule, ...]) -> str:
        raise ValueError("a bug in a log message")

    monkeypatch.setattr(tick_logger, "format_broken_rules", break_on)

    connect(drone, Behavior(None, give_up_when_refused)).run(sim_clock.now(), TICK_PERIOD)

    [error] = [record for record in caplog.records if record.levelno == logging.ERROR]
    assert error.exc_info is not None
    assert get_steps(drone.sent_commands) == [VelocitySetpoint]


def test_a_refusal_on_every_tick_is_logged_once(sim_clock: SimClock, caplog: pytest.LogCaptureFixture) -> None:
    """The tick step keeps the log's streaks from one tick to the next."""
    caplog.set_level(logging.INFO)
    tick_step = connect(taken_over(sim_clock), Behavior(None, keep_steering))

    for _ in range(3):
        tick_step.run(sim_clock.now(), TICK_PERIOD)
        sim_clock.advance(TICK_PERIOD)

    assert [message.split(":")[0] for message in caplog.messages if message.startswith("Refused")] == [
        f"Refused {STEERING}"
    ]


# --- The recording (ADR-0088) -------------------------------------------------------


def test_every_attempt_is_recorded_with_its_requests_and_verdicts(sim_clock: SimClock) -> None:
    """Those thrown away too (ADR-0128)."""
    recorder = FakeRecorder()

    connect(taken_over(sim_clock), asking_once(STEERING, HOVER), recorder).run(sim_clock.now(), TICK_PERIOD)

    [record] = recorder.records
    assert [
        [(judged.request, get_refusing_rules(judged.verdict)) for judged in attempt.judged_requests]
        for attempt in record.attempts
    ] == [
        [(STEERING, [SafetyRule.STEERING_MODE_UNAVAILABLE]), (ChirpRequest(), [])],
        [(HOVER, []), (ChirpRequest(), [])],
    ]


def test_the_tick_step_record_has_the_snapshot_and_the_flight_state_from_before_the_send(sim_clock: SimClock) -> None:
    drone = WatchedDrone(sim_clock)
    recorder = FakeRecorder()
    tick_step = connect(drone, asking_always(StopMotorsRequest()), recorder)

    for _ in range(2):
        tick_step.run(sim_clock.now(), TICK_PERIOD)
        sim_clock.advance(TICK_PERIOD)

    first, second = recorder.records
    assert [first.snapshot, second.snapshot] == drone.snapshots
    assert first.flight_state.motor_stop_sent_at is None
    assert second.flight_state.motor_stop_sent_at == first.snapshot.time


def test_a_failed_pre_checks_record_has_its_reasons_the_landing_and_the_flight_end_reason(sim_clock: SimClock) -> None:
    drone = MockAdapter(sim_clock)
    recorder = FakeRecorder()
    tick_step = connect(drone, HOVER_TEST, recorder)
    drone.set_battery_voltage(3.0)

    tick_step.run(sim_clock.now(), TICK_PERIOD)

    [record] = recorder.records
    assert record.attempts == ()
    assert record.pre_check_failures == (BrokenRule(SafetyRule.LOW_BATTERY, "battery at 3.00 V (land below 3.20 V)"),)
    assert record.failsafe_landing_request == JudgedRequest(StopMotorsRequest(), ApprovedPlainCommand(StopMotors()))
    assert record.flight_end_reason is FlightEndReason.PRE_CHECK_FAILED


def test_the_flight_end_and_its_broken_rules_are_in_the_record_only_on_the_tick_they_were_set(
    sim_clock: SimClock,
) -> None:
    """The landing's later ticks don't repeat it."""
    drone = taken_over(sim_clock)
    recorder = FakeRecorder()
    tick_step = connect(drone, asking_always(HOVER), recorder)
    drone.set_battery_voltage(3.0)

    for _ in range(3):
        tick_step.run(sim_clock.now(), TICK_PERIOD)
        sim_clock.advance(TICK_PERIOD)

    recorded = [(record.flight_end_reason, len(record.pre_check_failures)) for record in recorder.records]
    assert recorded == [(FlightEndReason.PRE_CHECK_FAILED, 1), (None, 0), (None, 0)]


def break_when_refused(state: None, tick: TickContext, refusals: tuple[Refusal, ...]) -> Decision[None]:
    """Raises once it's refused, as a behavior with a bug."""
    if refusals:
        raise RuntimeError("the behavior broke")
    return Decision(BehaviorStatus.RUNNING, state, movement=STEERING, buzzer=ChirpRequest())


@pytest.mark.parametrize(
    ("behavior", "requests"),
    [
        (Behavior(None, break_when_refused), [STEERING, ChirpRequest()]),
        (asking_once(ArmRequest()), [ArmRequest(), ChirpRequest()]),
    ],
    ids=["the behavior broke", "the send broke"],
)
def test_a_tick_that_raised_after_its_snapshot_still_hands_its_record_over(
    behavior: Behavior[Any], requests: list[CommandRequest], sim_clock: SimClock
) -> None:
    """So the recording keeps what that tick saw, up to the error. Nothing more is sent."""
    drone = WatchedDrone(sim_clock, breaks_on=lambda _number, _command: "before")
    recorder = FakeRecorder()

    with pytest.raises(RuntimeError, match="broke"):
        connect(drone, behavior, recorder).run(sim_clock.now(), TICK_PERIOD)

    [record] = recorder.records
    assert [record.snapshot] == drone.snapshots
    assert [[judged.request for judged in attempt.judged_requests] for attempt in record.attempts] == [requests]
    assert drone.mock.sent_commands == []


# --- Moves during a flight ----------------------------------------------------------


def test_a_flights_moves_are_approved_only_between_the_take_off_and_the_landing(sim_clock: SimClock) -> None:
    recorder = FakeRecorder()

    fly(connect(MockAdapter(sim_clock), HOVER_TEST, recorder), sim_clock)

    move = MoveToRequest(Vector3(0.0, 0.0, HOVER_TEST_TUNING.take_off_height))
    refusing_rules = [
        get_refusing_rules(judge(move, TickContext(record.snapshot, record.flight_state, DECISION_TUNING), None))
        for record in recorder.records
    ]
    assert [rules for rules, _ticks in itertools.groupby(refusing_rules)] == [
        [SafetyRule.NOT_FLYING],
        [SafetyRule.TAKING_OFF],
        [],
        [SafetyRule.LANDING],
        [SafetyRule.NOT_FLYING],
    ]
    # On the tick of the touchdown the motors still run. A move approved then would lift the drone off again.
    phase_ends = [
        (record.phase_end_reason, rules) for record, rules in zip(recorder.records, refusing_rules, strict=True)
    ]
    assert [phase_end for phase_end in phase_ends if phase_end[0] is not None] == [
        (PhaseEndReason.CLIMB_DONE, [SafetyRule.TAKING_OFF]),
        (PhaseEndReason.STEADY_CLIMB_DONE, [SafetyRule.TAKING_OFF]),
        (PhaseEndReason.APPROACH_DONE, [SafetyRule.LANDING]),
        (PhaseEndReason.TOUCHDOWN_CONFIRMED, [SafetyRule.LANDING]),
    ]
