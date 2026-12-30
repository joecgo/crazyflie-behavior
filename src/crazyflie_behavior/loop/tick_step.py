"""The tick step for flying (ADR-0026): the shell around `plan_tick`, and the only code that sends commands to the
drone."""

import logging
from dataclasses import dataclass, replace

from crazyflie_behavior.behaviors.behavior import Behavior, BehaviorStatus
from crazyflie_behavior.drone.interface import DroneInterface
from crazyflie_behavior.drone_commands import Arm, HighLevelDescent
from crazyflie_behavior.flight_state import FlightState, count_after_send, count_before_send, is_repeated_setpoint
from crazyflie_behavior.log_helpers import format_yes_or_no
from crazyflie_behavior.loop.tick_logger import TickLogger
from crazyflie_behavior.loop.tick_loop import TickStep
from crazyflie_behavior.loop.tick_plan import TickPlan, TickStepState, TickTuning, end_flight, is_done, plan_tick
from crazyflie_behavior.recording.recorder import Recorder, TickStepRecord
from crazyflie_behavior.safety.approved_commands import ApprovedCommand, JudgedRequest
from crazyflie_behavior.safety.limits import DecisionTuning
from crazyflie_behavior.safety.requests import BrokenRule, CommandRequest, FlightEndReason, Refused
from crazyflie_behavior.snapshot import Snapshot

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class RunResult:
    """What a program asks about its run once it's over."""

    behavior_status: BehaviorStatus
    """The behavior's last status: running until it decides otherwise, and interrupted if the flight end cut it off
    while it ran. A behavior that never ran stays running (ADR-0122)."""
    pre_check_failures: tuple[BrokenRule, ...]
    """The rules the safety pre-check failed on. Empty if it didn't: after a stop request or a behavior done in flight,
    it never does."""


class BehaviorTickStep[StateT](TickStep):
    """One tick, always in the same order (ADR-0025, ADR-0026): take the snapshot, plan the tick, keep its next state,
    log, send, record.

    `plan_tick` makes every decision, and this does what it says. It holds the flight state from `connect()` to
    `disconnect()`. A tick whose plan holds an error is logged and recorded, sends nothing and raises.
    """

    def __init__(
        self,
        drone: DroneInterface,
        behavior: Behavior[StateT],
        decision_tuning: DecisionTuning,
        tick_tuning: TickTuning,
        recorder: Recorder | None = None,
    ) -> None:
        """`decision_tuning`: the run's, with the same reading limits and take-off and landing tuning as the drone's."""
        self._drone = drone
        self._behavior = behavior
        self._decision_tuning = decision_tuning
        self._tick_tuning = tick_tuning
        self._recorder = recorder
        self._tick_logger = TickLogger()
        self._state: TickStepState[StateT] | None = None
        """None until `connect()` has returned."""

    @property
    def result(self) -> RunResult:
        state = self._get_state()
        return RunResult(state.behavior_status, state.pre_check_failures)

    def connect(self) -> None:
        self._state = TickStepState(self._drone.connect(), self._behavior.start_state)

    def disconnect(self) -> None:
        self._drone.disconnect(None if self._state is None else self._state.flight_state)

    def request_stop(self) -> None:
        """Sets the flight end: a flying drone lands inside the tick loop (ADR-0083)."""
        self._state = end_flight(self._get_state(), FlightEndReason.STOP_REQUEST)

    def stop_after_error(self) -> None:
        """Sets the flight end, so the second tick loop lands a flying drone."""
        self._state = end_flight(self._get_state(), FlightEndReason.ERROR)

    def run(self, time: float, dt: float) -> bool:
        snapshot = self._drone.take_snapshot(dt)
        plan = plan_tick(self._get_state(), snapshot, self._behavior, self._decision_tuning, self._tick_tuning)
        self._state = plan.next_state
        # Before the send, so the log gives the behavior's message before the command it led to (ADR-0129).
        self._tick_logger.write(plan)
        try:
            if plan.error is not None:
                raise plan.error
            for judged in plan.requests_to_send:
                self._send(judged, snapshot)
        finally:
            # Also after an error, so the recording keeps what this tick saw.
            self._record(plan)
        return is_done(self._get_state())

    def _get_state(self) -> TickStepState[StateT]:
        if self._state is None:
            raise RuntimeError("Not connected: connect() comes before the first tick")
        return self._state

    def _send(self, judged: JudgedRequest, snapshot: Snapshot) -> None:
        """The one place that sends commands to the drone (ADR-0132).

        The flight state counts a take-off and a movement before the send, and a motor stop and the phase only after it.
        Each errs on the safe side if the send raises: the flight then still has to land.
        """
        approved = judged.verdict
        if isinstance(approved, Refused):
            raise RuntimeError(f"{judged.request} was refused but reached the send")  # only a bug in the tick plan
        flight_state = self._get_state().flight_state
        if not is_repeated_setpoint(flight_state, approved.command):
            _log_send(judged.request, approved, snapshot)
        tuning = self._decision_tuning.take_off_and_landing
        self._keep(count_before_send(flight_state, approved.command, snapshot.time, tuning))
        self._drone.send(approved.command)
        self._keep(count_after_send(self._get_state().flight_state, approved.command, approved.phase, snapshot.time))

    def _keep(self, flight_state: FlightState) -> None:
        self._state = replace(self._get_state(), flight_state=flight_state)

    def _record(self, plan: TickPlan[StateT]) -> None:
        if self._recorder is None:
            return
        self._recorder.record_tick(
            TickStepRecord(
                snapshot=plan.tick.snapshot,
                flight_state=plan.tick.flight_state,
                phase_end_reason=plan.phase_end_reason,
                attempts=plan.attempts,
                failsafe_landing=plan.failsafe_landing,
                pre_check_failures=plan.next_state.pre_check_failures,
                flight_end_reason=plan.next_state.flight_end_reason,
            )
        )


def _log_send(request: CommandRequest, approved: ApprovedCommand, snapshot: Snapshot) -> None:
    """Logged before the call, so the log shows which command a call that hangs was sending (ADR-0129)."""
    command = approved.command
    level = logging.WARNING if isinstance(command, HighLevelDescent) else logging.INFO  # a descent without a down range
    if request == command:
        logger.log(level, "Sending %s", command)
    else:
        logger.log(level, "Sending %s as %s", request, command)
    if isinstance(command, Arm):
        _log_drone_status_at_arm(snapshot)


def _log_drone_status_at_arm(snapshot: Snapshot) -> None:
    """The drone answers an arm request with only "refused", never why (ADR-0058)."""
    status = snapshot.drone_status
    if status is None:
        return
    logger.log(
        logging.WARNING if status.value.is_locked else logging.INFO,
        "Arm requested. The drone status, %.2f s old: armed %s, can arm %s, locked %s.",
        status.compute_age(snapshot.time),
        format_yes_or_no(status.value.is_armed),
        format_yes_or_no(status.value.can_arm),
        format_yes_or_no(status.value.is_locked),
    )
