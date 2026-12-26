"""The tick step for flying (ADR-0026, ADR-0055): snapshot, safety pre-check, take-off and landing, behavior, send."""

import logging
from dataclasses import dataclass
from typing import ClassVar

from crazyflie_behavior.behaviors.behavior import Behavior, BehaviorStatus
from crazyflie_behavior.drone.interface import DroneInterface
from crazyflie_behavior.loop.tick_loop import TickStep
from crazyflie_behavior.recording.recorder import Recorder
from crazyflie_behavior.safety.limits import DecisionTuning
from crazyflie_behavior.safety.requests import CommandRequest, Verdict
from crazyflie_behavior.safety.safety_layer import FlightEndReason, SafetyLayer
from crazyflie_behavior.safety.tick_context import TickContext, is_possibly_flying_this_tick
from crazyflie_behavior.tuning import TuningGroup

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class TickTuning(TuningGroup):
    """The tick's time limits (ADR-0115). The tick loop takes `hang_timeout` as a number: it imports only the
    clock (ADR-0026)."""

    NAME: ClassVar[str] = "tick"

    flight_end_time_limit: float = 60.0
    """Seconds from the flight end until a drone that is possibly still flying is an error: the tick step raises, and
    `disconnect()` lands it (ADR-0083)."""
    hang_timeout: float = 1.0
    """Seconds a tick may run before the hang watchdog reports it (ADR-0026). Well
    below the firmware's ~2 s setpoint timeout, so the report comes before a drop."""


class BehaviorTickStep(TickStep):
    """One tick, always in the same order (ADR-0025, ADR-0026, ADR-0055).

    1. Snapshot, and the tick context with it: the drone's flight state and the decision tuning.
    2. Safety pre-check. If it fails, the behavior is skipped and the
       failsafe takes over.
    3. The drone updates a take-off or landing under way. Always, a failed
       pre-check too: the stream of level setpoints must not stop.
    4. The behavior makes command requests, each answered at once.
    5. Send: the safety layer sends this tick's commands.

    Done when the behavior is, on the floor. It keeps the behavior's last
    status, which the program reads for its exit code, and sets it to
    interrupted when the flight end cuts the behavior off (ADR-0122). After the
    flight end (a failed pre-check, a stop request, or the behavior done while
    the drone is possibly flying) the behavior is skipped and the ticks go on until
    a tick context says the drone isn't flying, so the landing runs inside the tick
    loop (ADR-0083).

    With a recorder, the behavior's command requests and their verdicts are
    recorded as they're asked, then the snapshot, the flight state and the events
    once the send is done (ADR-0088). The take-off and landing events are drained after the
    send on every tick, recorder or not, so a tick that raises part way still
    records those that happened before the error (ADR-0121).
    """

    def __init__(
        self,
        drone: DroneInterface,
        safety_layer: SafetyLayer,
        behavior: Behavior,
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
        self._recorder = recorder
        self._behavior_status = BehaviorStatus.RUNNING
        self._has_behavior_ticked = False
        self._flight_ended_at: float | None = None
        """When the flight end's time limit started: the snapshot time of the first tick that had a flight end and a
        drone that was possibly flying. None until then."""

    @property
    def behavior_status(self) -> BehaviorStatus:
        """The behavior's last status: running until its tick reports otherwise, and interrupted if the flight end
        cut it off while it ran. A behavior that never ran stays running (ADR-0122)."""
        return self._behavior_status

    def request_stop(self) -> None:
        """Sets the flight end: a flying drone lands inside the tick loop (ADR-0083)."""
        self._safety_layer.end_flight(FlightEndReason.STOP_REQUEST)

    def run(self, time: float, dt: float) -> bool:
        snapshot = self._drone.take_snapshot(dt)
        # Read before the update, so the pre-check, the safety rules and the recording see the same flight state.
        # Take-off and landing decides from a newer one, with this snapshot's down range.
        tick = TickContext(snapshot, self._drone.get_flight_state(), self._decision_tuning)
        try:
            behavior_may_run = self._safety_layer.pre_check(tick)
            self._drone.update_take_off_and_landing(snapshot)
            if behavior_may_run:
                ask = self._safety_layer.request if self._recorder is None else self._ask_and_record
                self._behavior_status = self._behavior.tick(snapshot, ask)
                self._has_behavior_ticked = True
                if self._behavior_status is BehaviorStatus.INTERRUPTED:
                    raise RuntimeError("A behavior reported interrupted, which only the tick step sets (ADR-0122)")
                if self._behavior_status is not BehaviorStatus.RUNNING and is_possibly_flying_this_tick(tick):
                    self._safety_layer.end_flight(FlightEndReason.BEHAVIOR_DONE_IN_FLIGHT)
            self._safety_layer.send()
        finally:
            # After the send, or after an error part way, so the recording keeps what this tick saw. Drained with no
            # recorder too, so the list never grows (ADR-0121).
            take_off_and_landing_events = self._drone.drain_events()
            if self._recorder is not None:
                self._recorder.record_tick(
                    snapshot,
                    tick.flight_state,
                    self._safety_layer.events_this_tick,
                    take_off_and_landing_events,
                    self._safety_layer.flight_end_reason,
                )
        flight_end_reason = self._safety_layer.flight_end_reason
        if flight_end_reason is None:
            return self._behavior_status is not BehaviorStatus.RUNNING
        if self._behavior_status is BehaviorStatus.RUNNING and self._has_behavior_ticked:
            self._behavior_status = BehaviorStatus.INTERRUPTED
            logger.info("The behavior was interrupted: %s", flight_end_reason.value)
        if not is_possibly_flying_this_tick(tick):
            return True
        self._check_the_flight_end_time_limit(snapshot.time)
        return False

    def _ask_and_record(self, command_request: CommandRequest) -> Verdict:
        """The behavior's `ask` with a recorder: the safety layer's verdict, recorded with the request."""
        verdict = self._safety_layer.request(command_request)
        if self._recorder is not None:
            self._recorder.record_request(command_request, verdict)
        return verdict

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
