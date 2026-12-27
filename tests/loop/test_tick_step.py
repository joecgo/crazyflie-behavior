"""The tick step for flying (ADR-0026, ADR-0055, ADR-0083): its order, the flight end, and whole hover tests on
the mock adapter."""

import itertools
from collections.abc import Callable
from dataclasses import replace
from typing import NamedTuple

import pytest
from tests.default_tuning import (
    DECISION_TUNING,
    HOVER_TEST_TUNING,
    READING_LIMITS,
    TAKE_OFF_AND_LANDING_TUNING,
    TICK_TUNING,
    MockAdapterWithDefaults,
    tick_context_with_defaults,
)
from tests.safety.safety_test_helpers import get_refusing_rules

from crazyflie_behavior.behaviors.behavior import Behavior, BehaviorStatus
from crazyflie_behavior.behaviors.hover_test import HoverTest
from crazyflie_behavior.drone.fake_drone import FLOOR_HEIGHT
from crazyflie_behavior.drone.mock_adapter import MockAdapter
from crazyflie_behavior.flight_state import FlightState
from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.loop.tick_step import BehaviorTickStep
from crazyflie_behavior.recording.recorder import Recorder
from crazyflie_behavior.safety.requests import (
    Approved,
    Arm,
    BrokenRule,
    CommandRequest,
    Hover,
    Land,
    MoveTo,
    Refused,
    SafetyRule,
    SetVelocity,
    TakeOff,
    Verdict,
)
from crazyflie_behavior.safety.safety_layer import FlightEndReason, ReplacedRequest, SafetyEvents, SafetyLayer
from crazyflie_behavior.safety.tick_context import TickContext, is_possibly_flying_this_tick
from crazyflie_behavior.snapshot import Snapshot
from crazyflie_behavior.take_off_and_landing_events import TakeOffAndLandingEvent, TakeOffAndLandingEventKind
from crazyflie_behavior.timing.clock import SimClock

TICK_PERIOD = READING_LIMITS.stale_after / 2.0
"""Under the age limit, so a value a tick old isn't at it. Exact in binary only while READING_LIMITS.stale_after is."""
GIVE_UP_AFTER_TICKS = 200
"""A flight that never reports done stops after this many ticks."""
HOVER_DURATION = 2.0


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

    def send(self) -> None:
        self._events.append("send")
        super().send()


class CallNotingBehavior(Behavior):
    """Asks to hover each tick, and notes when it ran."""

    def __init__(self, events: list[str]) -> None:
        self._events = events

    def tick(self, snapshot: Snapshot, ask_safety_layer: Callable[[CommandRequest], Verdict]) -> BehaviorStatus:
        self._events.append("behavior")
        ask_safety_layer(Hover())
        return BehaviorStatus.RUNNING


def fly(tick_step: BehaviorTickStep, clock: SimClock) -> int:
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


def hover_flight(drone: MockAdapter) -> BehaviorTickStep:
    return BehaviorTickStep(
        drone,
        SafetyLayer(drone),
        HoverTest(replace(HOVER_TEST_TUNING, hover_duration=HOVER_DURATION)),
        DECISION_TUNING,
        TICK_TUNING,
    )


def tick_until_hovering(tick_step: BehaviorTickStep, drone: MockAdapter, clock: SimClock) -> None:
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


def test_a_tick_runs_snapshot_pre_check_take_off_and_landing_behavior_send_in_that_order(sim_clock: SimClock) -> None:
    clock = sim_clock
    events: list[str] = []
    drone = CallNotingDrone(clock, events)
    drone.connect()
    tick_step = BehaviorTickStep(
        drone, CallNotingSafetyLayer(drone, events), CallNotingBehavior(events), DECISION_TUNING, TICK_TUNING
    )

    tick_step.run(clock.now(), TICK_PERIOD)

    assert events == ["snapshot", "pre-check", "take-off and landing", "behavior", "send", "drain events"]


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


# --- Whole hover tests on the mock adapter ----------------------------------------


def test_the_hover_test_arms_takes_off_hovers_and_lands(sim_clock: SimClock) -> None:
    clock = sim_clock
    drone = connected_mock(clock)
    heights: list[float] = []

    class HeightRecorder(HoverTest):
        def tick(self, snapshot: Snapshot, ask_safety_layer: Callable[[CommandRequest], Verdict]) -> BehaviorStatus:
            assert snapshot.position_estimate is not None
            heights.append(snapshot.position_estimate.value.z)
            return super().tick(snapshot, ask_safety_layer)

    tick_count = fly(
        BehaviorTickStep(
            drone,
            SafetyLayer(drone),
            HeightRecorder(replace(HOVER_TEST_TUNING, hover_duration=HOVER_DURATION)),
            DECISION_TUNING,
            TICK_TUNING,
        ),
        clock,
    )

    assert drone.command_log == ["connect", "arm", "take_off", "land"]
    # Arm, the take-off (the level initial climb, then a high-level climb), at the height for the hover duration,
    # then the landing (a high-level move down, then the level final descent).
    # Each snapshot shows the end of the previous tick (ADR-0055), so the landing shows a tick late.
    # The hover starts once the height is within its tolerance, and the high-level climb ends at the height itself.
    hover_starts = next(
        index
        for index, height in enumerate(heights)
        if abs(height - HOVER_TEST_TUNING.take_off_height) <= HOVER_TEST_TUNING.height_tolerance
    )
    last_at_height = len(heights) - 1 - heights[::-1].index(HOVER_TEST_TUNING.take_off_height)
    climb = heights[:hover_starts]
    descent = heights[last_at_height + 1 :]
    assert climb == sorted(climb)
    assert (last_at_height + 1 - hover_starts) * TICK_PERIOD == pytest.approx(HOVER_DURATION + 2 * TICK_PERIOD)
    assert descent == sorted(descent, reverse=True)
    assert min(descent[:-1]) < TAKE_OFF_AND_LANDING_TUNING.final_descent_height
    assert heights[-1] == FLOOR_HEIGHT
    assert tick_count == len(heights)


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


class TickCountingHoverTest(HoverTest):
    """The hover test, counting the ticks it's given."""

    def __init__(self) -> None:
        super().__init__(replace(HOVER_TEST_TUNING, hover_duration=HOVER_DURATION))
        self.tick_count = 0

    def tick(self, snapshot: Snapshot, ask_safety_layer: Callable[[CommandRequest], Verdict]) -> BehaviorStatus:
        self.tick_count += 1
        return super().tick(snapshot, ask_safety_layer)


class DoneInFlight(Behavior):
    """Arms, takes off, and reports failed on the tick after, as a behavior that fails in the air."""

    def __init__(self) -> None:
        self.ticks_after_done = 0
        self._requests: list[CommandRequest] = []
        self._is_done = False

    def tick(self, snapshot: Snapshot, ask_safety_layer: Callable[[CommandRequest], Verdict]) -> BehaviorStatus:
        status = snapshot.drone_status
        assert status is not None
        # Each request once: a snapshot shows the drone as it was a tick earlier (ADR-0055).
        if self._is_done:
            self.ticks_after_done += 1
        elif len(self._requests) == 2:  # armed and took off, so the drone is possibly flying
            self._is_done = True
        elif not self._requests:
            self._ask(Arm(), ask_safety_layer)
        elif status.value.is_armed and len(self._requests) == 1:
            self._ask(TakeOff(HOVER_TEST_TUNING.take_off_height), ask_safety_layer)
        return BehaviorStatus.FAILED if self._is_done else BehaviorStatus.RUNNING

    def _ask(self, request: CommandRequest, ask_safety_layer: Callable[[CommandRequest], Verdict]) -> None:
        assert ask_safety_layer(request) == Approved()
        self._requests.append(request)


class UnlandableMockAdapter(MockAdapterWithDefaults):
    """A mock drone that ignores land, so it is possibly flying for as long as a test runs."""

    def land(self) -> None:
        self.command_log.append("land (ignored)")


def tick_until_it_is_possibly_flying(tick_step: BehaviorTickStep, drone: MockAdapter, clock: SimClock) -> None:
    for _ in range(GIVE_UP_AFTER_TICKS):
        if is_possibly_flying_this_tick(tick_context_with_defaults(drone)):
            return
        assert not tick_step.run(clock.now(), TICK_PERIOD)
        clock.advance(TICK_PERIOD)
    pytest.fail(f"Not flying after {GIVE_UP_AFTER_TICKS} ticks")


def test_a_stop_request_in_flight_lands_the_drone_and_skips_the_behavior_until_the_drone_is_down(
    sim_clock: SimClock,
) -> None:
    clock = sim_clock
    drone = connected_mock(clock)
    behavior = TickCountingHoverTest()
    safety_layer = SafetyLayer(drone)
    tick_step = BehaviorTickStep(drone, safety_layer, behavior, DECISION_TUNING, TICK_TUNING)
    tick_until_it_is_possibly_flying(tick_step, drone, clock)
    ticks_before_the_stop_request = behavior.tick_count

    tick_step.request_stop()
    tick_count = fly(tick_step, clock)

    assert tick_count > 1  # it kept ticking while the drone landed
    assert behavior.tick_count == ticks_before_the_stop_request
    assert tick_step.behavior_status is BehaviorStatus.INTERRUPTED  # the flight end cut it off while it ran
    assert drone.command_log == ["connect", "arm", "take_off", "land"]
    assert not is_possibly_flying_this_tick(tick_context_with_defaults(drone))
    assert safety_layer.flight_end_reason is FlightEndReason.STOP_REQUEST
    assert safety_layer.pre_check_failures == ()  # so it can't count as the failsafe program's pass


def test_the_flight_end_marks_a_running_behavior_interrupted_on_the_next_tick(sim_clock: SimClock) -> None:
    clock = sim_clock
    drone = connected_mock(clock)
    tick_step = BehaviorTickStep(drone, SafetyLayer(drone), TickCountingHoverTest(), DECISION_TUNING, TICK_TUNING)
    tick_until_it_is_possibly_flying(tick_step, drone, clock)
    tick_step.request_stop()

    status_before_the_tick = tick_step.behavior_status
    tick_step.run(clock.now(), TICK_PERIOD)

    assert status_before_the_tick is BehaviorStatus.RUNNING
    assert tick_step.behavior_status is BehaviorStatus.INTERRUPTED


class InterruptedBehavior(Behavior):
    """Reports interrupted itself, which only the tick step may set."""

    def tick(self, snapshot: Snapshot, ask_safety_layer: Callable[[CommandRequest], Verdict]) -> BehaviorStatus:
        return BehaviorStatus.INTERRUPTED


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
    behavior = DoneInFlight()
    safety_layer = SafetyLayer(drone)

    tick_step = BehaviorTickStep(drone, safety_layer, behavior, DECISION_TUNING, TICK_TUNING)
    fly(tick_step, clock)

    assert safety_layer.flight_end_reason is FlightEndReason.BEHAVIOR_DONE_IN_FLIGHT
    assert drone.command_log == ["connect", "arm", "take_off", "land"]
    assert behavior.ticks_after_done == 0
    assert tick_step.behavior_status is BehaviorStatus.FAILED  # kept through the landing, for the exit code
    assert not is_possibly_flying_this_tick(tick_context_with_defaults(drone))


def test_a_behavior_done_on_the_floor_ends_the_run_with_no_flight_end(sim_clock: SimClock) -> None:
    clock = sim_clock
    drone = connected_mock(clock)
    safety_layer = SafetyLayer(drone)

    tick_step = BehaviorTickStep(
        drone,
        safety_layer,
        HoverTest(replace(HOVER_TEST_TUNING, hover_duration=HOVER_DURATION)),
        DECISION_TUNING,
        TICK_TUNING,
    )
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


# --- The recording (ADR-0088) -------------------------------------------------------


class TickStepRecord(NamedTuple):
    """What `FakeRecorder.record_tick` keeps of each call."""

    snapshot: Snapshot
    flight_state: FlightState
    events: SafetyEvents
    take_off_and_landing_events: tuple[TakeOffAndLandingEvent, ...]
    flight_end_reason: FlightEndReason | None


class FakeRecorder(Recorder):
    """Keeps what the tick step hands it instead of writing a file, and notes each call in the events."""

    def __init__(self, events: list[str] | None = None) -> None:
        super().__init__("mock", ())
        self._events = events if events is not None else []
        self.requests: list[tuple[CommandRequest, Verdict]] = []
        self.tick_step_records: list[TickStepRecord] = []

    def record_request(self, command_request: CommandRequest, verdict: Verdict) -> None:
        self._events.append("record request")
        self.requests.append((command_request, verdict))

    def record_tick(
        self,
        snapshot: Snapshot,
        flight_state: FlightState,
        events: SafetyEvents,
        take_off_and_landing_events: tuple[TakeOffAndLandingEvent, ...],
        flight_end_reason: FlightEndReason | None,
    ) -> None:
        self._events.append("record tick")
        self.tick_step_records.append(
            TickStepRecord(snapshot, flight_state, events, take_off_and_landing_events, flight_end_reason)
        )


class AskingBehavior(Behavior):
    """Asks for each of its requests on its first tick, keeping the verdicts it gets."""

    def __init__(self, *requests: CommandRequest) -> None:
        self.requests = requests
        self.verdicts: list[Verdict] = []

    def tick(self, snapshot: Snapshot, ask_safety_layer: Callable[[CommandRequest], Verdict]) -> BehaviorStatus:
        if not self.verdicts:
            self.verdicts = [ask_safety_layer(command_request) for command_request in self.requests]
        return BehaviorStatus.RUNNING


class FailingBehavior(Behavior):
    """Asks to hover, then raises, as a behavior with a bug."""

    def tick(self, snapshot: Snapshot, ask_safety_layer: Callable[[CommandRequest], Verdict]) -> BehaviorStatus:
        ask_safety_layer(Hover())
        raise RuntimeError("the behavior broke")


def test_with_a_recorder_a_tick_hands_it_each_request_as_asked_then_its_record_after_the_send(
    sim_clock: SimClock,
) -> None:
    clock = sim_clock
    events: list[str] = []
    drone = CallNotingDrone(clock, events)
    drone.connect()
    recorder = FakeRecorder(events)
    tick_step = BehaviorTickStep(
        drone, CallNotingSafetyLayer(drone, events), CallNotingBehavior(events), DECISION_TUNING, TICK_TUNING, recorder
    )

    tick_step.run(clock.now(), TICK_PERIOD)

    assert events == [
        "snapshot",
        "pre-check",
        "take-off and landing",
        "behavior",
        "record request",
        "send",
        "drain events",
        "record tick",
    ]


def test_each_request_is_recorded_with_the_verdict_the_behavior_got(sim_clock: SimClock) -> None:
    clock = sim_clock
    drone = connected_mock(clock)
    behavior = AskingBehavior(Hover(), SetVelocity(Vector3(0.5, 0.0, 0.0)), Land())
    recorder = FakeRecorder()

    BehaviorTickStep(drone, SafetyLayer(drone), behavior, DECISION_TUNING, TICK_TUNING, recorder).run(
        clock.now(), TICK_PERIOD
    )

    assert recorder.requests == list(zip(behavior.requests, behavior.verdicts, strict=True))
    assert [isinstance(verdict, Refused) for verdict in behavior.verdicts] == [False, True, False]


def test_the_tick_step_record_is_the_snapshot_and_flight_state_the_tick_started_with_and_its_events(
    sim_clock: SimClock,
) -> None:
    clock = sim_clock
    drone = CallNotingDrone(clock, [])
    drone.connect()
    recorder = FakeRecorder()

    BehaviorTickStep(
        drone, SafetyLayer(drone), AskingBehavior(Hover(), Land()), DECISION_TUNING, TICK_TUNING, recorder
    ).run(clock.now(), TICK_PERIOD)

    [snapshot] = drone.snapshots
    replaced = SafetyEvents(pre_check_failures=(), replaced_requests=(ReplacedRequest("movement", Hover(), Land()),))
    # The land sent a motor stop, which the flight state shows only from the next tick on.
    assert drone.get_flight_state() != FlightState()
    assert recorder.tick_step_records == [TickStepRecord(snapshot, FlightState(), replaced, (), None)]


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


def test_a_tick_that_raised_after_its_snapshot_still_hands_its_record_over(sim_clock: SimClock) -> None:
    """So the recording keeps what that tick saw, up to the error."""
    clock = sim_clock
    drone = CallNotingDrone(clock, [])
    drone.connect()
    recorder = FakeRecorder()
    tick_step = BehaviorTickStep(drone, SafetyLayer(drone), FailingBehavior(), DECISION_TUNING, TICK_TUNING, recorder)

    with pytest.raises(RuntimeError, match="the behavior broke"):
        tick_step.run(clock.now(), TICK_PERIOD)

    assert recorder.requests == [(Hover(), Approved())]
    assert [record.snapshot for record in recorder.tick_step_records] == drone.snapshots


# --- The take-off and landing events (ADR-0121) ----------------------------------------


class SendThenFailSafetyLayer(SafetyLayer):
    """Sends the tick's commands, then raises, as a send with a bug after the commands went out."""

    def send(self) -> None:
        super().send()
        raise RuntimeError("the send broke")


class ArmThenTakeOffBehavior(Behavior):
    """Arms, then asks to take off once a snapshot says the drone is armed, noting the tick the take-off went out."""

    def __init__(self) -> None:
        self.ticks = 0
        self.take_off_tick: int | None = None

    def tick(self, snapshot: Snapshot, ask_safety_layer: Callable[[CommandRequest], Verdict]) -> BehaviorStatus:
        status = snapshot.drone_status
        if self.take_off_tick is None:
            if status is None or not status.value.is_armed:
                ask_safety_layer(Arm())
            elif ask_safety_layer(TakeOff(0.5)) == Approved():
                self.take_off_tick = self.ticks
        self.ticks += 1
        return BehaviorStatus.RUNNING


def run_until_the_take_off(tick_step: BehaviorTickStep, behavior: ArmThenTakeOffBehavior, clock: SimClock) -> None:
    for _ in range(GIVE_UP_AFTER_TICKS):
        tick_step.run(clock.now(), TICK_PERIOD)
        clock.advance(TICK_PERIOD)
        if behavior.take_off_tick is not None:
            return
    raise AssertionError("never took off")


def test_each_take_off_and_landing_event_is_recorded_once_on_the_tick_it_happened(sim_clock: SimClock) -> None:
    """The take-off goes out in the send, at the end of its tick, and its initial climb starts then: read before the
    send, the event would land a tick late (ADR-0121)."""
    clock = sim_clock
    drone = connected_mock(clock)
    recorder = FakeRecorder()
    behavior = ArmThenTakeOffBehavior()
    tick_step = BehaviorTickStep(drone, SafetyLayer(drone), behavior, DECISION_TUNING, TICK_TUNING, recorder)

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
    assert kinds_by_tick[behavior.take_off_tick or 0] == [TakeOffAndLandingEventKind.INITIAL_CLIMB_STARTED]


def test_a_tick_that_raises_part_way_still_records_the_take_off_and_landing_events_before_the_error(
    sim_clock: SimClock,
) -> None:
    clock = sim_clock
    drone = connected_mock(clock)
    behavior = ArmThenTakeOffBehavior()
    run_until_the_take_off(
        BehaviorTickStep(drone, SafetyLayer(drone), behavior, DECISION_TUNING, TICK_TUNING), behavior, clock
    )
    # The same drone flies on, now under a safety layer whose send breaks after sending.
    recorder = FakeRecorder()
    failing_send = SendThenFailSafetyLayer(drone)
    tick_step = BehaviorTickStep(drone, failing_send, AskingBehavior(Land()), DECISION_TUNING, TICK_TUNING, recorder)

    with pytest.raises(RuntimeError, match="the send broke"):
        tick_step.run(clock.now(), TICK_PERIOD)

    [record] = recorder.tick_step_records
    assert [event.kind for event in record.take_off_and_landing_events] == [
        TakeOffAndLandingEventKind.FINAL_DESCENT_STARTED_LEVEL
    ]


# --- Moves during a flight ----------------------------------------------------------


class HoverTestThatAsksForMoves(HoverTest):
    """The hover test, asking for a move to its hover on every tick too, and keeping what refused each one. It asks for
    the move first, so its own requests replace it."""

    def __init__(self) -> None:
        super().__init__(replace(HOVER_TEST_TUNING, hover_duration=HOVER_DURATION))
        self.refusing_rules: list[list[SafetyRule]] = []

    def tick(self, snapshot: Snapshot, ask_safety_layer: Callable[[CommandRequest], Verdict]) -> BehaviorStatus:
        verdict = ask_safety_layer(MoveTo(Vector3(0.0, 0.0, HOVER_TEST_TUNING.take_off_height)))
        self.refusing_rules.append(get_refusing_rules(verdict))
        return super().tick(snapshot, ask_safety_layer)


def test_a_flights_moves_are_approved_only_between_the_take_off_and_the_landing(sim_clock: SimClock) -> None:
    clock = sim_clock
    drone = connected_mock(clock)
    behavior = HoverTestThatAsksForMoves()
    recorder = FakeRecorder()

    fly(BehaviorTickStep(drone, SafetyLayer(drone), behavior, DECISION_TUNING, TICK_TUNING, recorder), clock)

    assert [rules for rules, _ticks in itertools.groupby(behavior.refusing_rules)] == [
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
    assert behavior.refusing_rules[touchdown] == [SafetyRule.LANDING]
