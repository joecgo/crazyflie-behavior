"""What one tick does, worked out by one pure function before anything is sent (glossary: Tick plan).

`plan_tick` takes the tick step's state and a snapshot, and returns the next state and the commands to send. It sends,
logs and records nothing: the tick step does that, from the plan. So a whole tick can be tested without a drone, and the
same state and snapshot always give the same plan.
"""

from dataclasses import dataclass, replace
from typing import ClassVar

from crazyflie_behavior.behaviors.behavior import Behavior, BehaviorStatus, LogMessage
from crazyflie_behavior.behaviors.landing import get_next_landing_request
from crazyflie_behavior.flight_state import FlightState, PhaseEndReason, add_snapshot, is_command_needed
from crazyflie_behavior.loop.decision_loop import Decided, Raised, decide_until_approved
from crazyflie_behavior.safety.approved_commands import ApprovedRequest, Attempt, JudgedRequest
from crazyflie_behavior.safety.limits import DecisionTuning
from crazyflie_behavior.safety.requests import (
    ArmRequest,
    BrokenRule,
    ChirpRequest,
    CommandRequest,
    FlightEndReason,
    Refused,
    ResetEstimateRequest,
    SilenceRequest,
    ToneRequest,
    format_broken_rules,
)
from crazyflie_behavior.safety.rules import get_pre_check_failures, is_run_ending_in_a_take_off, judge
from crazyflie_behavior.safety.tick_context import TickContext, get_phase_end_reason_this_tick
from crazyflie_behavior.snapshot import Snapshot
from crazyflie_behavior.tuning import TuningGroup, make_overridable_field


@dataclass(frozen=True, slots=True)
class TickTuning(TuningGroup):
    """The tick's limits (ADR-0115). The tick loop takes `hang_timeout` as a number: it imports only the
    clock (ADR-0026)."""

    NAME: ClassVar[str] = "tick"

    flight_end_time_limit: float = 60.0
    """Seconds from the flight end until a flight that is still on is an error: the tick step raises, and the
    last-resort landing follows (ADR-0083)."""
    hang_timeout: float = 1.0
    """Seconds a tick may run before the hang watchdog reports it (ADR-0026). Well
    below the firmware's ~2 s setpoint timeout, so the report comes before a drop."""
    attempt_limit: int = make_overridable_field(10, lowest=1, highest=100, unit="attempts")
    """How many attempts a behavior gets in one tick (ADR-0128). It's there for one that never settles: if a behavior
    reaches it in normal play, fix the behavior instead of raising the limit."""


@dataclass(frozen=True, slots=True)
class FlightEnd:
    """Why and when this run's flight ended (glossary: Flight end)."""

    reason: FlightEndReason
    ended_at: float
    """The snapshot time of the first tick with it, which starts its time limit."""
    pre_check_failures: tuple[BrokenRule, ...] = ()
    """The rules the safety pre-check failed on. Empty for any other reason."""


@dataclass(frozen=True, slots=True)
class TickStepState[StateT]:
    """What the tick step keeps from one tick to the next."""

    flight_state: FlightState
    behavior_state: StateT
    behavior_status: BehaviorStatus = BehaviorStatus.RUNNING
    """The behavior's last status, or interrupted once the flight end cut it off (ADR-0122)."""
    has_behavior_ticked: bool = False
    """A behavior that never ran stays running: there was nothing to interrupt."""
    requested_flight_end: FlightEndReason | None = None
    """The first one asked for between two ticks: a stop request, or an error that ended the tick loop. The next tick
    makes it the flight end, unless the flight is over already."""
    flight_end: FlightEnd | None = None
    """None while the flight isn't over. Once set, it never changes or clears within a run."""


@dataclass(frozen=True, slots=True)
class TickPlan[StateT]:
    """What one tick will do. Nothing in it has happened yet."""

    tick: TickContext
    """What the whole tick was decided from."""
    next_state: TickStepState[StateT]
    """The tick step's next state, before anything is sent. With an error, the state so far."""
    phase_end_reason: PhaseEndReason | None = None
    attempts: tuple[Attempt, ...] = ()
    """Every attempt of the behavior's, those thrown away too. Empty when it didn't run."""
    log_messages: tuple[LogMessage, ...] = ()
    """The behavior's."""
    failsafe_landing: JudgedRequest | None = None
    """The failsafe landing's request, once the flight is over. None when it asks for nothing."""
    requests_to_send: tuple[ApprovedRequest, ...] = ()
    """In the order they're sent. Empty with an error."""
    error: Exception | None = None
    """What went wrong while planning. The tick step raises it, once the rest is logged."""


def plan_tick[StateT](
    state: TickStepState[StateT],
    snapshot: Snapshot,
    behavior: Behavior[StateT],
    decision_tuning: DecisionTuning,
    tick_tuning: TickTuning,
) -> TickPlan[StateT]:
    """Plan one tick, always in this order: the flight state takes in the snapshot, the safety pre-check, then the
    behavior, or the failsafe landing once the flight is over.

    An error comes back in the plan, with the flight end and the attempts from before it.
    """
    flight_state = add_snapshot(
        state.flight_state,
        snapshot,
        decision_tuning.reading_limits,
        decision_tuning.take_off_and_landing,
        decision_tuning.safety.low_battery_voltage,
    )
    tick = TickContext(snapshot, flight_state, decision_tuning)
    state = replace(state, flight_state=flight_state)
    if state.requested_flight_end is not None:
        state = _end_flight(state, state.requested_flight_end, snapshot.time)
    plan = TickPlan(tick, state)
    try:
        plan = replace(plan, phase_end_reason=get_phase_end_reason_this_tick(tick))
        plan = _plan_pre_check(plan)
        if plan.next_state.flight_end is None:
            plan = _plan_behavior(plan, behavior, tick_tuning.attempt_limit)
        # Not an "else": the behavior's decision can end the flight, and the landing then starts on this same tick.
        flight_end = plan.next_state.flight_end
        if flight_end is not None:
            plan = _plan_failsafe_landing(plan, flight_end, tick_tuning.flight_end_time_limit)
    except Exception as error:  # noqa: BLE001  # the tick step raises it again, once the plan so far is logged
        plan = replace(plan, error=error)
    return plan if plan.error is None else replace(plan, requests_to_send=())


def request_flight_end[StateT](state: TickStepState[StateT], reason: FlightEndReason) -> TickStepState[StateT]:
    """The state once a flight end is asked for between two ticks. The first one stays (ADR-0083)."""
    return state if state.requested_flight_end is not None else replace(state, requested_flight_end=reason)


def is_done[StateT](state: TickStepState[StateT]) -> bool:
    """Whether the run is done, once a tick's commands are sent. Without a flight end, when the behavior is. With one,
    when no flight is started any more, so a landing is done on the tick of its motor stop. Not when the drone "isn't
    possibly flying": a take-off that never lifted would then end with its flight still started."""
    if state.flight_end is None:
        return state.behavior_status is not BehaviorStatus.RUNNING
    return state.flight_state.flight_started_at is None


def _end_flight[StateT](
    state: TickStepState[StateT],
    reason: FlightEndReason,
    time: float,
    pre_check_failures: tuple[BrokenRule, ...] = (),
) -> TickStepState[StateT]:
    """The state with the flight over since `time`, this tick's. The first flight end stays (ADR-0083)."""
    if state.flight_end is not None:
        return state
    return replace(state, flight_end=FlightEnd(reason, time, pre_check_failures))


def _plan_pre_check[StateT](plan: TickPlan[StateT]) -> TickPlan[StateT]:
    """A failed safety pre-check ends the flight. Once the flight is over it doesn't run again (ADR-0030)."""
    if plan.next_state.flight_end is not None:
        return plan
    failures = get_pre_check_failures(plan.tick)
    if not failures:
        return plan
    state = _end_flight(plan.next_state, FlightEndReason.PRE_CHECK_FAILED, plan.tick.snapshot.time, failures)
    return replace(plan, next_state=state)


def _plan_behavior[StateT](plan: TickPlan[StateT], behavior: Behavior[StateT], attempt_limit: int) -> TickPlan[StateT]:
    """The behavior decides. A status it may not report is an error. The flight is over if it's done with its flight
    still started, or if it leaves a phase without a command that the phase needs (ADR-0083)."""
    result = decide_until_approved(behavior, plan.next_state.behavior_state, plan.tick, attempt_limit)
    plan = replace(plan, attempts=result.attempts)
    match result:
        case Raised():
            return replace(plan, error=result.error)
        case Decided():
            decision = result.decision
    # Before the errors below, so the log has the behavior's own reason too.
    plan = replace(plan, log_messages=decision.log_messages)
    if decision.status is BehaviorStatus.INTERRUPTED:
        message = "A behavior reported interrupted, which only the tick plan sets (ADR-0122)"
        return replace(plan, error=RuntimeError(message))
    is_behavior_done = decision.status is not BehaviorStatus.RUNNING
    if is_run_ending_in_a_take_off(decision.requests, is_behavior_done):
        # The flight state counts a take-off only from its send, so the check for a flight end below can't see this one.
        message = (
            f"A behavior reported {decision.status.value} on the tick it asked for a take-off, which would end the run "
            "in the air. The take-off wasn't sent."
        )
        return replace(plan, error=RuntimeError(message))
    state = replace(
        plan.next_state,
        behavior_state=decision.next_state,
        behavior_status=decision.status,
        has_behavior_ticked=True,
    )
    flight_state = state.flight_state
    time = plan.tick.snapshot.time
    if is_behavior_done and flight_state.flight_started_at is not None:
        state = _end_flight(state, FlightEndReason.BEHAVIOR_DONE_IN_FLIGHT, time)
    elif is_command_needed(flight_state.phase, plan.phase_end_reason) and not any(
        _moves_the_drone(approved.request) for approved in result.requests_to_send
    ):
        state = _end_flight(state, FlightEndReason.NO_COMMAND, time)
    return replace(plan, next_state=state, requests_to_send=result.requests_to_send)


def _plan_failsafe_landing[StateT](
    plan: TickPlan[StateT], flight_end: FlightEnd, time_limit: float
) -> TickPlan[StateT]:
    """`get_next_landing_request` decides instead of the behavior. Its request takes the movement's place only, so a
    chirp approved on this tick still goes out (ADR-0133). A refused one is our bug, and the behavior can't fix it, so
    it's an error."""
    plan = replace(plan, next_state=_interrupt_running_behavior(plan.next_state))
    is_flight_started = plan.tick.flight_state.flight_started_at is not None
    if is_flight_started and plan.tick.snapshot.time - flight_end.ended_at >= time_limit:
        raise TimeoutError(
            f"The drone is possibly still flying {time_limit:g} s after the flight end: "
            "sending the last-resort landing."
        )
    others = tuple(approved for approved in plan.requests_to_send if not _is_movement_request(approved.request))
    request = get_next_landing_request(plan.tick)
    if request is None:
        return replace(plan, requests_to_send=others)
    verdict = judge(request, plan.tick, flight_end.reason)
    plan = replace(plan, failsafe_landing=JudgedRequest(request, verdict))
    if isinstance(verdict, Refused):
        message = f"The failsafe landing's {request} was refused: {format_broken_rules(verdict.broken_rules)}"
        return replace(plan, error=RuntimeError(message))
    return replace(plan, requests_to_send=(ApprovedRequest(request, verdict), *others))


def _interrupt_running_behavior[StateT](state: TickStepState[StateT]) -> TickStepState[StateT]:
    """Once the flight is over, a behavior that was still running is interrupted (ADR-0122)."""
    if state.behavior_status is not BehaviorStatus.RUNNING or not state.has_behavior_ticked:
        return state
    return replace(state, behavior_status=BehaviorStatus.INTERRUPTED)


def _is_movement_request(request: CommandRequest) -> bool:
    """Whether it takes the movement slot."""
    return not isinstance(request, ChirpRequest | ToneRequest | SilenceRequest | ResetEstimateRequest)


def _moves_the_drone(request: CommandRequest) -> bool:
    """Whether it feeds a phase that needs a command. Arming doesn't, though it takes the movement slot."""
    return _is_movement_request(request) and not isinstance(request, ArmRequest)
