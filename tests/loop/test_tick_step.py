"""The tick step for flying (ADR-0026, ADR-0055, ADR-0083): its order, the flight end, and whole hover tests on
the mock adapter."""

import itertools
import logging
from dataclasses import dataclass, field, replace
from typing import NamedTuple

import pytest
from tests.default_tuning import (
    DECISION_TUNING,
    HOVER_TEST_TUNING,
    READING_LIMITS,
    TICK_TUNING,
    MockAdapterWithDefaults,
    tick_context_with_defaults,
)
from tests.safety.safety_test_helpers import get_refusing_rules

from crazyflie_behavior.behaviors.behavior import Behavior, BehaviorStatus, Decision, LogMessage
from crazyflie_behavior.behaviors.hover_test import HoverTest
from crazyflie_behavior.drone.mock_adapter import MockAdapter
from crazyflie_behavior.flight_state import FlightState
from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.loop import tick_logger
from crazyflie_behavior.loop.tick_loop import TickStep
from crazyflie_behavior.loop.tick_step import BehaviorTickStep
from crazyflie_behavior.recording.recorder import Recorder
from crazyflie_behavior.safety.requests import (
    Approved,
    Arm,
    Attempt,
    BrokenRule,
    Chirp,
    Hover,
    JudgedRequest,
    Land,
    MovementRequest,
    MoveTo,
    Refusal,
    ResetEstimate,
    SafetyRule,
    SetVelocity,
    TakeOff,
)
from crazyflie_behavior.safety.rules import judge
from crazyflie_behavior.safety.safety_layer import FlightEndReason, SafetyEvents, SafetyLayer
from crazyflie_behavior.safety.tick_context import TickContext, is_possibly_flying_this_tick
from crazyflie_behavior.snapshot import Snapshot
from crazyflie_behavior.take_off_and_landing_events import TakeOffAndLandingEvent, TakeOffAndLandingEventKind
from crazyflie_behavior.timing.clock import SimClock

TICK_PERIOD = READING_LIMITS.stale_after / 2.0
"""Under the age limit, so a value a tick old isn't at it. Exact in binary only while READING_LIMITS.stale_after is."""
GIVE_UP_AFTER_TICKS = 200
"""A flight that never reports done stops after this many ticks."""
HOVER_DURATION = 2.0
HOVER_TEST = HoverTest(replace(HOVER_TEST_TUNING, hover_duration=HOVER_DURATION))
STEERING = SetVelocity(Vector3(0.5, 0.0, 0.0))
"""Always refused: steering mode has no speed envelope yet."""


class CallNotingDrone(MockAdapterWithDefaults):
    def __init__(self, clock: SimClock, events: list[str]) -> None:
        super().__init__(clock)
        self._events = events
        self.snapshots: list[Snapshot] = []

    def take_snapshot(self, dt: float) -> Snapshot:
        self._events.append("snapshot")
        snapshot = super().take_snapshot(dt)
        self.snapshots.append(snapshot)
        return snapshot

    def update_take_off_and_landing(self, snapshot: Snapshot) -> None:
        self._events.append("take-off and landing")
        super().update_take_off_and_landing(snapshot)

    def drain_events(self) -> tuple[TakeOffAndLandingEvent, ...]:
        self._events.append("drain events")
        return super().drain_events()


class CallNotingSafetyLayer(SafetyLayer):
    def __init__(self, drone: MockAdapter, events: list[str]) -> None:
        super().__init__(drone)
        self._events = events

    def pre_check(self, tick: TickContext) -> bool:
        self._events.append("pre-check")
        return super().pre_check(tick)

    def send(self, judged_requests: tuple[JudgedRequest, ...]) -> None:
        self._events.append("send")
        super().send(judged_requests)


@dataclass(frozen=True, slots=True)
class CallNotingBehavior(Behavior[None]):
    """Asks to hover each tick, and notes when it ran."""

    events: list[str]
    start_state: None = None

    def decide(self, state: None, tick: TickContext, refusals: tuple[Refusal, ...]) -> Decision[None]:
        self.events.append("behavior")
        return Decision(BehaviorStatus.RUNNING, state, movement=Hover())


KEEP_FLYING = Decision(BehaviorStatus.RUNNING, "in flight")


@dataclass(frozen=True, slots=True)
class TakeOffBehavior(Behavior[str]):
    """Arms, takes off once the drone is armed, then does what `in_flight` says on every tick."""

    in_flight: Decision[str] = KEEP_FLYING
    start_state: str = "on the floor"
    states: list[str] = field(default_factory=list[str])
    """The state each decision started from."""

    def decide(self, state: str, tick: TickContext, refusals: tuple[Refusal, ...]) -> Decision[str]:
        self.states.append(state)
        status = tick.snapshot.drone_status
        assert status is not None
        if state == "on the floor":
            return Decision(BehaviorStatus.RUNNING, "arming", movement=Arm())
        if state == "arming":
            if status.value.is_armed:
                return Decision(BehaviorStatus.RUNNING, "in flight", movement=TakeOff(0.5))
            return Decision(BehaviorStatus.RUNNING, state)
        return self.in_flight


@dataclass(frozen=True, slots=True)
class AskingBehavior(Behavior[bool]):
    """On its first tick, asks for a chirp and for each of its movements in turn, until one isn't refused. Then for
    nothing."""

    movements: tuple[MovementRequest, ...]
    start_state: bool = False
    """Whether it has asked."""

    def decide(self, state: bool, tick: TickContext, refusals: tuple[Refusal, ...]) -> Decision[bool]:
        if state:
            return Decision(BehaviorStatus.RUNNING, state)
        return Decision(BehaviorStatus.RUNNING, True, movement=self.movements[len(refusals)], buzzer=Chirp())


def fly(tick_step: TickStep, clock: SimClock) -> int:
    """Tick until the tick step is done. Returns how many ticks it took."""
    for tick_number in range(1, GIVE_UP_AFTER_TICKS + 1):
        is_done = tick_step.run(clock.now(), TICK_PERIOD)
        clock.advance(TICK_PERIOD)
        if is_done:
            return tick_number
    pytest.fail(f"Not done after {GIVE_UP_AFTER_TICKS} ticks")


def connected_mock(clock: SimClock) -> MockAdapter:
    drone = MockAdapterWithDefaults(clock)
    drone.connect()
    return drone


def hover_flight(drone: MockAdapter, recorder: Recorder | None = None) -> TickStep:
    return BehaviorTickStep(drone, SafetyLayer(drone), HOVER_TEST, DECISION_TUNING, TICK_TUNING, recorder)


def tick_until_hovering(tick_step: TickStep, drone: MockAdapter, clock: SimClock) -> None:
    """Tick the hover test until the drone is at its take-off height, past the initial climb."""
    for _ in range(GIVE_UP_AFTER_TICKS):
        if (
            is_possibly_flying_this_tick(tick_context_with_defaults(drone))
            and height_now(drone) == HOVER_TEST_TUNING.take_off_height
        ):
            return
        assert not tick_step.run(clock.now(), TICK_PERIOD)
        clock.advance(TICK_PERIOD)
    pytest.fail(f"Not hovering after {GIVE_UP_AFTER_TICKS} ticks")


def height_now(drone: MockAdapter) -> float:
    position_estimate = drone.take_snapshot(0.0).position_estimate
    assert position_estimate is not None
    return position_estimate.value.z


# --- The order --------------------------------------------------------------------


def test_a_tick_runs_its_steps_in_order_and_hands_its_record_over_after_the_send(sim_clock: SimClock) -> None:
    clock = sim_clock
    events: list[str] = []
    drone = CallNotingDrone(clock, events)
    drone.connect()
    tick_step = BehaviorTickStep(
        drone,
        CallNotingSafetyLayer(drone, events),
        CallNotingBehavior(events),
        DECISION_TUNING,
        TICK_TUNING,
        FakeRecorder(events),
    )

    tick_step.run(clock.now(), TICK_PERIOD)

    assert events == [
        "snapshot",
        "pre-check",
        "take-off and landing",
        "behavior",
        "send",
        "drain events",
        "record tick",
    ]


def test_a_failed_pre_check_skips_the_behavior_but_not_take_off_and_landing_and_ends_the_flight(
    sim_clock: SimClock,
) -> None:
    clock = sim_clock
    events: list[str] = []
    drone = CallNotingDrone(clock, events)
    drone.connect()
    drone.set_battery_voltage(3.0)
    drone.set_battery_voltage(3.0)  # two readings in a row (ADR-0069)
    tick_step = BehaviorTickStep(
        drone, CallNotingSafetyLayer(drone, events), CallNotingBehavior(events), DECISION_TUNING, TICK_TUNING
    )

    is_done = tick_step.run(clock.now(), TICK_PERIOD)

    # Take-off and landing still update: a level part's setpoint stream must not stop (ADR-0055).
    assert events == ["snapshot", "pre-check", "take-off and landing", "send", "drain events"]
    assert is_done


@dataclass(frozen=True, slots=True)
class ThreeRequestsBehavior(Behavior[None]):
    """Asks for a movement, a buzzer sound and an estimate reset at once."""

    start_state: None = None

    def decide(self, state: None, tick: TickContext, refusals: tuple[Refusal, ...]) -> Decision[None]:
        return Decision(BehaviorStatus.RUNNING, state, estimate_reset=ResetEstimate(), buzzer=Chirp(), movement=Arm())


def test_an_approved_estimate_reset_is_sent_after_the_slots_commands_and_takes_no_slot(sim_clock: SimClock) -> None:
    """Movement first, then the buzzer, then the estimate reset (ADR-0054)."""
    drone = connected_mock(sim_clock)

    BehaviorTickStep(drone, SafetyLayer(drone), ThreeRequestsBehavior(), DECISION_TUNING, TICK_TUNING).run(
        sim_clock.now(), TICK_PERIOD
    )

    assert drone.command_log == ["connect", "arm", "chirp", "reset_estimate"]


# --- Whole hover tests on the mock adapter ----------------------------------------


def test_a_low_battery_mid_hover_lands_the_drone_before_the_run_ends(
    caplog: pytest.LogCaptureFixture,
    sim_clock: SimClock,
) -> None:
    clock = sim_clock
    drone = connected_mock(clock)
    tick_step = hover_flight(drone)
    tick_until_hovering(tick_step, drone, clock)

    drone.set_battery_voltage(3.1)
    drone.set_battery_voltage(3.1)  # two readings in a row (ADR-0069)
    is_done = tick_step.run(clock.now(), TICK_PERIOD)
    clock.advance(TICK_PERIOD)

    assert not is_done  # the drone lands inside the tick loop first (ADR-0083)
    fly(tick_step, clock)
    assert drone.command_log == ["connect", "arm", "take_off", "land"]
    assert not is_possibly_flying_this_tick(tick_context_with_defaults(drone))
    assert "battery at 3.10 V" in caplog.text


def test_a_link_gone_quiet_mid_hover_lands_the_drone(sim_clock: SimClock) -> None:
    clock = sim_clock
    drone = connected_mock(clock)
    tick_step = hover_flight(drone)
    tick_until_hovering(tick_step, drone, clock)

    drone.stop_telemetry()
    fly(tick_step, clock)

    assert drone.command_log == ["connect", "arm", "take_off", "land"]


# --- The flight end (ADR-0083) ------------------------------------------------------


class UnlandableMockAdapter(MockAdapterWithDefaults):
    """A mock drone that ignores land, so it is possibly flying for as long as a test runs."""

    def land(self) -> None:
        self.command_log.append("land (ignored)")


def tick_until_it_is_possibly_flying(tick_step: TickStep, drone: MockAdapter, clock: SimClock) -> None:
    for _ in range(GIVE_UP_AFTER_TICKS):
        if is_possibly_flying_this_tick(tick_context_with_defaults(drone)):
            return
        assert not tick_step.run(clock.now(), TICK_PERIOD)
        clock.advance(TICK_PERIOD)
    pytest.fail(f"Not flying after {GIVE_UP_AFTER_TICKS} ticks")


def test_a_stop_request_in_flight_lands_the_drone_and_skips_the_behavior_until_the_drone_is_down(
    sim_clock: SimClock, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger="crazyflie_behavior")
    clock = sim_clock
    drone = connected_mock(clock)
    behavior = TakeOffBehavior()
    safety_layer = SafetyLayer(drone)
    tick_step = BehaviorTickStep(drone, safety_layer, behavior, DECISION_TUNING, TICK_TUNING)
    tick_until_it_is_possibly_flying(tick_step, drone, clock)
    ticks_before_the_stop_request = len(behavior.states)

    tick_step.request_stop()
    tick_count = fly(tick_step, clock)

    assert tick_count > 1  # it kept ticking while the drone landed
    assert len(behavior.states) == ticks_before_the_stop_request
    assert tick_step.behavior_status is BehaviorStatus.INTERRUPTED  # the flight end cut it off while it ran
    interruptions = [message for message in caplog.messages if "interrupted" in message]
    assert interruptions == ["The behavior was interrupted: a stop request"]
    assert caplog.messages.index(interruptions[0]) < caplog.messages.index("Sending Land()")
    assert drone.command_log == ["connect", "arm", "take_off", "land"]
    assert not is_possibly_flying_this_tick(tick_context_with_defaults(drone))
    assert safety_layer.flight_end_reason is FlightEndReason.STOP_REQUEST
    assert safety_layer.pre_check_failures == ()  # so it can't count as the failsafe program's pass


@dataclass(frozen=True, slots=True)
class InterruptedBehavior(Behavior[None]):
    """Reports interrupted itself, which only the tick step may set."""

    start_state: None = None

    def decide(self, state: None, tick: TickContext, refusals: tuple[Refusal, ...]) -> Decision[None]:
        return Decision(BehaviorStatus.INTERRUPTED, state)


def test_a_behavior_that_reports_interrupted_itself_raises(sim_clock: SimClock) -> None:
    clock = sim_clock
    drone = connected_mock(clock)
    tick_step = BehaviorTickStep(drone, SafetyLayer(drone), InterruptedBehavior(), DECISION_TUNING, TICK_TUNING)

    with pytest.raises(RuntimeError, match="only the tick step sets"):
        tick_step.run(clock.now(), TICK_PERIOD)


def test_a_stop_request_on_the_floor_sends_a_land_and_ends_the_run_on_that_tick(sim_clock: SimClock) -> None:
    clock = sim_clock
    events: list[str] = []
    drone = connected_mock(clock)
    tick_step = BehaviorTickStep(drone, SafetyLayer(drone), CallNotingBehavior(events), DECISION_TUNING, TICK_TUNING)

    tick_step.request_stop()
    is_done = tick_step.run(clock.now(), TICK_PERIOD)

    assert is_done
    assert drone.command_log == ["connect", "land"]  # the adapter turns it into a motor stop
    assert events == []
    assert tick_step.behavior_status is BehaviorStatus.RUNNING  # it never ran


def test_a_behavior_done_in_flight_sets_the_flight_end_and_the_drone_lands_before_the_run_ends(
    sim_clock: SimClock,
) -> None:
    clock = sim_clock
    drone = connected_mock(clock)
    behavior = TakeOffBehavior(in_flight=Decision(BehaviorStatus.FAILED, "done"))
    safety_layer = SafetyLayer(drone)

    tick_step = BehaviorTickStep(drone, safety_layer, behavior, DECISION_TUNING, TICK_TUNING)
    fly(tick_step, clock)

    assert safety_layer.flight_end_reason is FlightEndReason.BEHAVIOR_DONE_IN_FLIGHT
    assert drone.command_log == ["connect", "arm", "take_off", "land"]
    assert "done" not in behavior.states  # it never ran again
    assert tick_step.behavior_status is BehaviorStatus.FAILED  # kept through the landing, for the exit code
    assert not is_possibly_flying_this_tick(tick_context_with_defaults(drone))


def test_a_behavior_done_on_the_floor_ends_the_run_with_no_flight_end(sim_clock: SimClock) -> None:
    clock = sim_clock
    drone = connected_mock(clock)
    safety_layer = SafetyLayer(drone)

    tick_step = BehaviorTickStep(drone, safety_layer, HOVER_TEST, DECISION_TUNING, TICK_TUNING)
    fly(tick_step, clock)

    assert safety_layer.flight_end_reason is None
    assert tick_step.behavior_status is BehaviorStatus.SUCCEEDED
    assert drone.command_log == ["connect", "arm", "take_off", "land"]


def test_a_drone_that_is_possibly_still_flying_at_the_flight_ends_time_limit_is_an_error_one_tick_before_is_not(
    sim_clock: SimClock,
) -> None:
    clock = sim_clock
    drone = UnlandableMockAdapter(clock)
    drone.connect()
    tick_step = hover_flight(drone)
    tick_until_it_is_possibly_flying(tick_step, drone, clock)
    tick_step.request_stop()
    flight_ended_at = clock.now()  # the next tick is the first after the flight end
    while clock.now() < flight_ended_at + TICK_TUNING.flight_end_time_limit - TICK_PERIOD:
        assert not tick_step.run(clock.now(), TICK_PERIOD)
        clock.advance(TICK_PERIOD)

    is_done_one_tick_before = tick_step.run(clock.now(), TICK_PERIOD)
    clock.advance(TICK_PERIOD)

    assert not is_done_one_tick_before
    assert clock.now() == flight_ended_at + TICK_TUNING.flight_end_time_limit
    with pytest.raises(TimeoutError, match="is possibly still flying 60 s after the flight end"):
        tick_step.run(clock.now(), TICK_PERIOD)


# --- The log (ADR-0129) -------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class GivesUpWhenRefused(Behavior[None]):
    """Asks for something that's always refused, then ends failed with its reason."""

    start_state: None = None

    def decide(self, state: None, tick: TickContext, refusals: tuple[Refusal, ...]) -> Decision[None]:
        if refusals:
            return Decision(BehaviorStatus.FAILED, state, log_messages=(LogMessage.error("Gave up: refused"),))
        return Decision(BehaviorStatus.RUNNING, state, movement=STEERING)


def flying_mock(clock: SimClock) -> MockAdapter:
    """A mock drone that has just taken off, for another tick step to take over."""
    drone = connected_mock(clock)
    tick_step = BehaviorTickStep(drone, SafetyLayer(drone), TakeOffBehavior(), DECISION_TUNING, TICK_TUNING)
    tick_until_it_is_possibly_flying(tick_step, drone, clock)
    return drone


def test_the_log_gives_the_refusal_and_the_reason_before_the_landing(
    sim_clock: SimClock, caplog: pytest.LogCaptureFixture
) -> None:
    """So after a landing that hangs, the log still says why it was sent."""
    clock = sim_clock
    drone = flying_mock(clock)
    tick_step = BehaviorTickStep(drone, SafetyLayer(drone), GivesUpWhenRefused(), DECISION_TUNING, TICK_TUNING)
    caplog.set_level(logging.INFO, logger="crazyflie_behavior")
    caplog.clear()

    tick_step.run(clock.now(), TICK_PERIOD)

    refusal, reason, flight_end, sending = caplog.messages[:4]
    assert refusal.startswith("Refused SetVelocity(")
    assert reason == "Gave up: refused"
    assert flight_end.startswith("The flight is over: ")
    assert sending == "Sending Land()"


def test_an_error_in_the_tick_logger_is_logged_and_the_landing_still_goes_out(
    sim_clock: SimClock, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    clock = sim_clock
    drone = flying_mock(clock)
    tick_step = BehaviorTickStep(drone, SafetyLayer(drone), GivesUpWhenRefused(), DECISION_TUNING, TICK_TUNING)

    def break_on(_broken_rules: tuple[BrokenRule, ...]) -> str:
        raise ValueError("a bug in a log message")

    monkeypatch.setattr(tick_logger, "format_broken_rules", break_on)

    tick_step.run(clock.now(), TICK_PERIOD)

    [error] = [record for record in caplog.records if record.levelno == logging.ERROR]
    assert error.exc_info is not None
    assert drone.command_log[-1] == "land"


# --- The recording (ADR-0088) -------------------------------------------------------


class TickStepRecord(NamedTuple):
    """What `FakeRecorder.record_tick` keeps of each call."""

    snapshot: Snapshot
    flight_state: FlightState
    attempts: tuple[Attempt, ...]
    events: SafetyEvents
    take_off_and_landing_events: tuple[TakeOffAndLandingEvent, ...]
    flight_end_reason: FlightEndReason | None


class FakeRecorder(Recorder):
    """Keeps what the tick step hands it instead of writing a file, and notes each call in the events."""

    def __init__(self, events: list[str] | None = None) -> None:
        super().__init__("mock", ())
        self._events = events if events is not None else []
        self.tick_step_records: list[TickStepRecord] = []

    def record_tick(
        self,
        snapshot: Snapshot,
        flight_state: FlightState,
        attempts: tuple[Attempt, ...],
        events: SafetyEvents,
        take_off_and_landing_events: tuple[TakeOffAndLandingEvent, ...],
        flight_end_reason: FlightEndReason | None,
    ) -> None:
        self._events.append("record tick")
        self.tick_step_records.append(
            TickStepRecord(snapshot, flight_state, attempts, events, take_off_and_landing_events, flight_end_reason)
        )


def test_every_attempt_is_recorded_with_its_requests_and_verdicts(sim_clock: SimClock) -> None:
    """Those thrown away too (ADR-0128)."""
    clock = sim_clock
    drone = connected_mock(clock)
    recorder = FakeRecorder()

    BehaviorTickStep(
        drone, SafetyLayer(drone), AskingBehavior((STEERING, Hover())), DECISION_TUNING, TICK_TUNING, recorder
    ).run(clock.now(), TICK_PERIOD)

    [record] = recorder.tick_step_records
    assert [
        [(judged.request, get_refusing_rules(judged.verdict)) for judged in attempt.judged_requests]
        for attempt in record.attempts
    ] == [
        [(STEERING, [SafetyRule.STEERING_MODE_UNAVAILABLE]), (Chirp(), [])],
        [(Hover(), []), (Chirp(), [])],
    ]


def test_the_tick_step_record_is_the_snapshot_and_flight_state_the_tick_started_with_and_its_events(
    sim_clock: SimClock,
) -> None:
    clock = sim_clock
    drone = CallNotingDrone(clock, [])
    drone.connect()
    recorder = FakeRecorder()

    BehaviorTickStep(drone, SafetyLayer(drone), AskingBehavior((Land(),)), DECISION_TUNING, TICK_TUNING, recorder).run(
        clock.now(), TICK_PERIOD
    )

    [snapshot] = drone.snapshots
    attempt = Attempt((JudgedRequest(Land(), Approved()), JudgedRequest(Chirp(), Approved())))
    # The land sent a motor stop, which the flight state shows only from the next tick on.
    assert drone.get_flight_state() != FlightState()
    assert recorder.tick_step_records == [
        TickStepRecord(snapshot, FlightState(), (attempt,), SafetyEvents(pre_check_failures=()), (), None)
    ]


def test_a_failed_pre_checks_record_has_its_reasons_and_the_flight_end_reason(sim_clock: SimClock) -> None:
    clock = sim_clock
    drone = connected_mock(clock)
    drone.set_battery_voltage(3.0)
    drone.set_battery_voltage(3.0)  # two readings in a row (ADR-0069)
    recorder = FakeRecorder()

    BehaviorTickStep(drone, SafetyLayer(drone), CallNotingBehavior([]), DECISION_TUNING, TICK_TUNING, recorder).run(
        clock.now(), TICK_PERIOD
    )

    [record] = recorder.tick_step_records
    assert record.events.pre_check_failures == (
        BrokenRule(SafetyRule.LOW_BATTERY, "battery at 3.00 V (land below 3.20 V)"),
    )
    assert record.flight_end_reason is FlightEndReason.PRE_CHECK_FAILED


@dataclass(frozen=True, slots=True)
class FailingBehavior(Behavior[None]):
    """Raises once it's refused, as a behavior with a bug."""

    start_state: None = None

    def decide(self, state: None, tick: TickContext, refusals: tuple[Refusal, ...]) -> Decision[None]:
        if refusals:
            raise RuntimeError("the behavior broke")
        return Decision(BehaviorStatus.RUNNING, state, movement=STEERING, buzzer=Chirp())


def test_a_tick_that_raised_after_its_snapshot_still_hands_its_record_over(
    sim_clock: SimClock, caplog: pytest.LogCaptureFixture
) -> None:
    """So the log and the recording keep what that tick saw, up to the error. Nothing is sent."""
    caplog.set_level(logging.INFO, logger="crazyflie_behavior")
    clock = sim_clock
    drone = CallNotingDrone(clock, [])
    drone.connect()
    recorder = FakeRecorder()
    tick_step = BehaviorTickStep(drone, SafetyLayer(drone), FailingBehavior(), DECISION_TUNING, TICK_TUNING, recorder)

    with pytest.raises(RuntimeError, match="the behavior broke"):
        tick_step.run(clock.now(), TICK_PERIOD)

    [record] = recorder.tick_step_records
    assert [record.snapshot] == drone.snapshots
    assert [[judged.request for judged in attempt.judged_requests] for attempt in record.attempts] == [
        [STEERING, Chirp()]
    ]
    assert any(message.startswith("Refused SetVelocity(") for message in caplog.messages)
    assert drone.command_log == ["connect"]


# --- The take-off and landing events (ADR-0121) ----------------------------------------


class SendThenFailSafetyLayer(SafetyLayer):
    """Sends the tick's commands, then raises, as a send with a bug after the commands went out."""

    def send(self, judged_requests: tuple[JudgedRequest, ...]) -> None:
        super().send(judged_requests)
        raise RuntimeError("the send broke")


def test_each_take_off_and_landing_event_is_recorded_once_on_the_tick_it_happened(sim_clock: SimClock) -> None:
    """The take-off goes out in the send, at the end of its tick, and its initial climb starts then: read before the
    send, the event would land a tick late (ADR-0121)."""
    clock = sim_clock
    drone = connected_mock(clock)
    recorder = FakeRecorder()
    tick_step = BehaviorTickStep(drone, SafetyLayer(drone), TakeOffBehavior(), DECISION_TUNING, TICK_TUNING, recorder)

    for _ in range(GIVE_UP_AFTER_TICKS):
        tick_step.run(clock.now(), TICK_PERIOD)
        clock.advance(TICK_PERIOD)

    kinds_by_tick = [
        [event.kind for event in record.take_off_and_landing_events] for record in recorder.tick_step_records
    ]
    assert [kinds for kinds in kinds_by_tick if kinds] == [
        [TakeOffAndLandingEventKind.INITIAL_CLIMB_STARTED],
        [TakeOffAndLandingEventKind.INITIAL_CLIMB_HANDED_OVER],
    ]
    [take_off_tick] = [
        tick_number
        for tick_number, record in enumerate(recorder.tick_step_records)
        if Attempt((JudgedRequest(TakeOff(0.5), Approved()),)) in record.attempts
    ]
    assert kinds_by_tick[take_off_tick] == [TakeOffAndLandingEventKind.INITIAL_CLIMB_STARTED]


def test_a_tick_that_raises_part_way_still_records_the_take_off_and_landing_events_before_the_error(
    sim_clock: SimClock,
) -> None:
    clock = sim_clock
    drone = flying_mock(clock)
    recorder = FakeRecorder()
    failing_send = SendThenFailSafetyLayer(drone)
    tick_step = BehaviorTickStep(drone, failing_send, AskingBehavior((Land(),)), DECISION_TUNING, TICK_TUNING, recorder)

    with pytest.raises(RuntimeError, match="the send broke"):
        tick_step.run(clock.now(), TICK_PERIOD)

    [record] = recorder.tick_step_records
    assert [event.kind for event in record.take_off_and_landing_events] == [
        TakeOffAndLandingEventKind.FINAL_DESCENT_STARTED_LEVEL
    ]


# --- Moves during a flight ----------------------------------------------------------


def test_a_flights_moves_are_approved_only_between_the_take_off_and_the_landing(sim_clock: SimClock) -> None:
    clock = sim_clock
    drone = connected_mock(clock)
    recorder = FakeRecorder()

    fly(hover_flight(drone, recorder), clock)

    move = MoveTo(Vector3(0.0, 0.0, HOVER_TEST_TUNING.take_off_height))
    refusing_rules = [
        get_refusing_rules(judge(move, TickContext(record.snapshot, record.flight_state, DECISION_TUNING)))
        for record in recorder.tick_step_records
    ]
    assert [rules for rules, _ticks in itertools.groupby(refusing_rules)] == [
        [SafetyRule.NOT_FLYING],
        [SafetyRule.TAKING_OFF],
        [],
        [SafetyRule.LANDING],
        [SafetyRule.NOT_FLYING],
    ]
    # The update stops the motors before the behavior runs. A move that reached the drone then would start them again,
    # so the rule refuses it before the adapters' own check has to.
    [touchdown] = [
        tick_number
        for tick_number, record in enumerate(recorder.tick_step_records)
        if TakeOffAndLandingEvent(TakeOffAndLandingEventKind.TOUCHDOWN_CONFIRMED) in record.take_off_and_landing_events
    ]
    assert refusing_rules[touchdown] == [SafetyRule.LANDING]
