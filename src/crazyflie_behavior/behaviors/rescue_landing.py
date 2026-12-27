"""The rescue landing (ADR-0038): land a drone that a lost program left flying.

Asks for a landing once, then waits until the snapshot shows the drone is no
longer flying. The drone was taken over by the adapter, which treats it as
airborne, so the landing is the normal one (ADR-0032).

Failure rule (ADR-0033): the first refused request ends it failed, and so
does its time limit. Ending lands the drone anyway, since the tick step lands a
drone that is possibly still flying when a behavior is done (ADR-0083), and every
failure is logged as an error with its reason.
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import ClassVar

from crazyflie_behavior.behaviors.behavior import Behavior, BehaviorStatus
from crazyflie_behavior.safety.requests import CommandRequest, Land, Refused, Verdict, format_broken_rules
from crazyflie_behavior.snapshot import Snapshot
from crazyflie_behavior.tuning import TuningGroup

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class RescueLandingTuning(TuningGroup):
    """The rescue landing's tuning values (ADR-0115)."""

    NAME: ClassVar[str] = "rescue_landing"

    landing_time_limit: float = 30.0
    """Seconds after the landing was requested that the drone may still report flying."""


class RescueLanding(Behavior):
    """Request a landing, then succeed once the drone says it's no longer flying."""

    def __init__(self, tuning: RescueLandingTuning) -> None:
        self._tuning = tuning
        self._landing_requested_at: float | None = None

    def tick(self, snapshot: Snapshot, ask_safety_layer: Callable[[CommandRequest], Verdict]) -> BehaviorStatus:
        status = snapshot.drone_status
        if status is None:
            raise RuntimeError("tick ran without a drone status: the safety pre-check should rule this out")
        now = snapshot.time
        if self._landing_requested_at is None:
            verdict = ask_safety_layer(Land())
            if isinstance(verdict, Refused):
                logger.error("Rescue landing failed: Land() was refused: %s", format_broken_rules(verdict.broken_rules))
                return BehaviorStatus.FAILED
            logger.info("Rescue landing: landing")
            self._landing_requested_at = now
            return BehaviorStatus.RUNNING
        if not status.value.is_flying:
            logger.info("Rescue landing: the drone reports it's no longer flying. Done.")
            return BehaviorStatus.SUCCEEDED
        if now - self._landing_requested_at > self._tuning.landing_time_limit:
            logger.error(
                "Rescue landing failed: the drone still reports flying %g s after the landing was requested",
                self._tuning.landing_time_limit,
            )
            return BehaviorStatus.FAILED
        return BehaviorStatus.RUNNING
