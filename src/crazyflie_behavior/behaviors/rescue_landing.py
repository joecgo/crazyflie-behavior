"""The rescue landing (ADR-0038): land a drone that a lost program left flying.

Lands from the first tick, one step at a time, until the motors are stopped and
the snapshot shows the drone is no longer flying. `connect()` counts the drone's
flight as started already, so the landing is the normal one (ADR-0032).

Failure rule (ADR-0033): the first refused request ends it failed, and so
does its time limit. Ending lands the drone anyway, since a behavior that's done
with its flight still started ends the flight (ADR-0083), and every failure is
logged as an error with its reason.
"""

from dataclasses import dataclass
from typing import ClassVar

from crazyflie_behavior.behaviors.behavior import Behavior, BehaviorStatus, Decision, LogMessage
from crazyflie_behavior.behaviors.landing import get_next_landing_request
from crazyflie_behavior.safety.requests import Refusal, format_refusals
from crazyflie_behavior.safety.tick_context import TickContext
from crazyflie_behavior.tuning import TuningGroup


@dataclass(frozen=True, slots=True)
class RescueLandingTuning(TuningGroup):
    """The rescue landing's tuning values (ADR-0115)."""

    NAME: ClassVar[str] = "rescue_landing"

    landing_time_limit: float = 30.0
    """Seconds after the landing was requested that the drone may still report flying."""


@dataclass(frozen=True, slots=True)
class _Start:
    """Nothing asked for yet."""


@dataclass(frozen=True, slots=True)
class _Landing:
    """Landing until the motors are stopped and the drone status says not flying."""

    requested_at: float


type _RescueLandingState = _Start | _Landing
"""The rescue landing's behavior state (ADR-0122)."""


@dataclass(frozen=True, slots=True)
class RescueLanding(Behavior[_RescueLandingState]):
    """Land, then succeed once the drone says it's no longer flying."""

    tuning: RescueLandingTuning
    start_state: _RescueLandingState = _Start()

    def decide(
        self, state: _RescueLandingState, tick: TickContext, refusals: tuple[Refusal, ...]
    ) -> Decision[_RescueLandingState]:
        if refusals:
            return _make_failed_decision(state, format_refusals(refusals))
        status = tick.snapshot.drone_status
        if status is None:
            raise RuntimeError("decide ran without a drone status: the safety pre-check should rule this out")
        now = tick.snapshot.time
        match state:
            case _Start():
                return Decision(
                    BehaviorStatus.RUNNING,
                    _Landing(requested_at=now),
                    movement=get_next_landing_request(tick),
                    log_messages=(LogMessage.info("Rescue landing: landing"),),
                )
            case _Landing():
                if tick.flight_state.flight_started_at is None and not status.value.is_flying:
                    message = LogMessage.info("Rescue landing: the drone reports it's no longer flying. Done.")
                    return Decision(BehaviorStatus.SUCCEEDED, state, log_messages=(message,))
                time_limit = self.tuning.landing_time_limit
                if now - state.requested_at > time_limit:
                    return _make_failed_decision(
                        state, f"the drone still reports flying {time_limit:g} s after the landing was requested"
                    )
                return Decision(BehaviorStatus.RUNNING, state, movement=get_next_landing_request(tick))


def _make_failed_decision(state: _RescueLandingState, message: str) -> Decision[_RescueLandingState]:
    return Decision(BehaviorStatus.FAILED, state, log_messages=(LogMessage.error(f"Rescue landing failed: {message}"),))
