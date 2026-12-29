"""The tick step for flying (ADR-0026, ADR-0055): snapshot, safety pre-check, take-off and landing, decision loop,
tick logger, send."""

from dataclasses import dataclass
from typing import ClassVar

from crazyflie_behavior.behaviors.behavior import Behavior, BehaviorStatus, Decision, LogMessage
from crazyflie_behavior.drone.interface import DroneInterface
from crazyflie_behavior.loop.decision_loop import decide_until_approved
from crazyflie_behavior.loop.tick_logger import TickLogger
from crazyflie_behavior.loop.tick_loop import TickStep
from crazyflie_behavior.recording.recorder import Recorder
from crazyflie_behavior.safety.limits import DecisionTuning
from crazyflie_behavior.safety.requests import Attempt
from crazyflie_behavior.safety.safety_layer import FlightEndReason, SafetyLayer
from crazyflie_behavior.safety.tick_context import TickContext, is_possibly_flying_this_tick
from crazyflie_behavior.tuning import TuningGroup, make_overridable_field


@dataclass(frozen=True, slots=True)
class TickTuning(TuningGroup):
    """The tick's limits (ADR-0115). The tick loop takes `hang_timeout` as a number: it imports only the
    clock (ADR-0026)."""

    NAME: ClassVar[str] = "tick"

    flight_end_time_limit: float = 60.0
    """Seconds from the flight end until a drone that is possibly still flying is an error: the tick step raises, and
    `disconnect()` lands it (ADR-0083)."""
    hang_timeout: float = 1.0
    """Seconds a tick may run before the hang watchdog reports it (ADR-0026). Well
    below the firmware's ~2 s setpoint timeout, so the report comes before a drop."""
    attempt_limit: int = make_overridable_field(10, lowest=1, highest=100, unit="attempts")
    """How many attempts a behavior gets in one tick (ADR-0128). It's there for one that never settles: if a behavior
    reaches it in normal play, fix the behavior instead of raising the limit."""


class BehaviorTickStep[StateT](TickStep):
    """One tick, always in the same order (ADR-0025, ADR-0026, ADR-0055).

    1. Snapshot, and the tick context with it: the drone's flight state and the decision tuning.
    2. Safety pre-check. If it fails, the behavior is skipped and the
       failsafe takes over.
    3. The drone updates a take-off or landing under way. Always, a failed
       pre-check too: the stream of level setpoints must not stop.
    4. The decision loop: the behavior decides and the safety rules judge, until
       every command request is approved (ADR-0128).
    5. The tick logger writes the refusals and the behavior's log messages (ADR-0129).
    6. Send: the safety layer sends this tick's commands.

    Done when the behavior is, on the floor. It keeps the behavior's last
    status, which the program reads for its exit code, and sets it to
    interrupted when the flight end cuts the behavior off (ADR-0122). After the
    flight end (a failed pre-check, a stop request, or the behavior done while
    the drone is possibly flying) the behavior is skipped and the ticks go on until
    a tick context says the drone isn't flying, so the landing runs inside the tick
    loop (ADR-0083).

    With a recorder, the snapshot, the flight state, every attempt and the events
    are recorded once the send is done (ADR-0088). The take-off and landing events
    are drained after the send on every tick, recorder or not, so a tick that raises
    part way still records those that happened before the error (ADR-0121).
    """

    def __init__(
        self,
        drone: DroneInterface,
        safety_layer: SafetyLayer,
        behavior: Behavior[StateT],
        decision_tuning: DecisionTuning,
        tick_tuning: TickTuning,
        recorder: Recorder | None = None,
    ) -> None:
        """`decision_tuning`: the run's, with the same reading limits and take-off and landing tuning as the drone's."""
        self._drone = drone
        self._decision_tuning = decision_tuning
        self._tick_tuning = tick_tuning
        self._safety_layer = safety_layer
        self._behavior = behavior
        self._behavior_state = behavior.start_state
        self._tick_logger = TickLogger()
        self._recorder = recorder
        self._behavior_status = BehaviorStatus.RUNNING
        self._has_behavior_ticked = False
        self._flight_ended_at: float | None = None
        """When the flight end's time limit started: the snapshot time of the first tick that had a flight end and a
        drone that was possibly flying. None until then."""

    @property
    def behavior_status(self) -> BehaviorStatus:
        """The behavior's last status: running until it decides otherwise, and interrupted if the flight end
        cut it off while it ran. A behavior that never ran stays running (ADR-0122)."""
        return self._behavior_status

    def request_stop(self) -> None:
        """Sets the flight end: a flying drone lands inside the tick loop (ADR-0083)."""
        self._safety_layer.end_flight(FlightEndReason.STOP_REQUEST)

    def run(self, time: float, dt: float) -> bool:
        snapshot = self._drone.take_snapshot(dt)
        # Read before the update, so the pre-check, the behavior, the safety rules and the recording see the same
        # flight state. Take-off and landing decides from a newer one, with this snapshot's down range.
        tick = TickContext(snapshot, self._drone.get_flight_state(), self._decision_tuning)
        attempts: tuple[Attempt, ...] = ()
        try:
            behavior_may_run = self._safety_layer.pre_check(tick)
            self._drone.update_take_off_and_landing(snapshot)
            if behavior_may_run:
                loop_result = decide_until_approved(
                    self._behavior, self._behavior_state, tick, self._tick_tuning.attempt_limit
                )
                attempts = loop_result.attempts
                decision = loop_result.decision_or_error
                if isinstance(decision, Exception):
                    self._tick_logger.write(attempts, ())
                    raise decision
                # Before the flight end is set, so the log gives the behavior's message before the landing (ADR-0133).
                self._tick_logger.write(attempts, decision.log_messages)
                self._apply_decision(decision, tick)
                self._safety_layer.send(loop_result.requests_to_send)
            else:
                self._tick_logger.write((), self._interrupt_running_behavior())
                self._safety_layer.send(())
        finally:
            # After the send, or after an error part way, so the recording keeps what this tick saw. Drained with no
            # recorder too, so the list never grows (ADR-0121).
            take_off_and_landing_events = self._drone.drain_events()
            if self._recorder is not None:
                self._recorder.record_tick(
                    snapshot,
                    tick.flight_state,
                    attempts,
                    self._safety_layer.events_this_tick,
                    take_off_and_landing_events,
                    self._safety_layer.flight_end_reason,
                )
        if self._safety_layer.flight_end_reason is None:
            return self._behavior_status is not BehaviorStatus.RUNNING
        if not is_possibly_flying_this_tick(tick):
            return True
        self._check_the_flight_end_time_limit(snapshot.time)
        return False

    def _apply_decision(self, decision: Decision[StateT], tick: TickContext) -> None:
        """Keep the behavior's new state and status. A behavior done in the air ends the flight (ADR-0083)."""
        if decision.status is BehaviorStatus.INTERRUPTED:
            raise RuntimeError("A behavior reported interrupted, which only the tick step sets (ADR-0122)")
        self._behavior_state = decision.next_state
        self._behavior_status = decision.status
        self._has_behavior_ticked = True
        if decision.status is not BehaviorStatus.RUNNING and is_possibly_flying_this_tick(tick):
            self._safety_layer.end_flight(FlightEndReason.BEHAVIOR_DONE_IN_FLIGHT)

    def _interrupt_running_behavior(self) -> tuple[LogMessage, ...]:
        """After the flight end: mark a behavior that was still running interrupted (ADR-0122). Returns the message that
        says so, on that tick only."""
        flight_end_reason = self._safety_layer.flight_end_reason
        is_running = self._behavior_status is BehaviorStatus.RUNNING and self._has_behavior_ticked
        if flight_end_reason is None or not is_running:
            return ()
        self._behavior_status = BehaviorStatus.INTERRUPTED
        return (LogMessage.info(f"The behavior was interrupted: {flight_end_reason.value}"),)

    def _check_the_flight_end_time_limit(self, snapshot_time: float) -> None:
        """Raises once `flight_end_time_limit` has passed. The first call starts it."""
        if self._flight_ended_at is None:
            self._flight_ended_at = snapshot_time
        time_limit = self._tick_tuning.flight_end_time_limit
        if snapshot_time - self._flight_ended_at >= time_limit:
            raise TimeoutError(
                f"The drone is possibly still flying {time_limit:g} s after the flight end: "
                "landing it while disconnecting."
            )
