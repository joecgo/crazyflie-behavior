"""What every behavior implements.

A behavior is a pure function: from its behavior state and the tick context, it
decides which command requests to make (ADR-0128). The decision loop has the
safety rules judge them. A behavior never commands the drone itself: the tick
step sends what was approved (ADR-0008).
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import Enum
from typing import Self

from crazyflie_behavior.safety.requests import (
    BuzzerRequest,
    CommandRequest,
    MovementRequest,
    Refusal,
    ResetEstimateRequest,
)
from crazyflie_behavior.safety.tick_context import TickContext


class BehaviorStatus(Enum):
    """What a behavior's decision reports (glossary: Behavior status, ADR-0122)."""

    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    INTERRUPTED = "interrupted"
    """Set by the tick plan, never by a behavior: the flight end cut it off while it ran."""


class LogLevel(Enum):
    """How serious a behavior's log message is. The tick logger turns it into `logging`'s level."""

    INFO = "info"
    WARNING = "warning"
    ERROR = "error"


@dataclass(frozen=True, slots=True)
class LogMessage:
    """One line a behavior wants logged. A behavior is pure, so it returns the line and the tick logger writes it
    (ADR-0129)."""

    level: LogLevel
    text: str

    @classmethod
    def info(cls, text: str) -> Self:
        return cls(LogLevel.INFO, text)

    @classmethod
    def warning(cls, text: str) -> Self:
        return cls(LogLevel.WARNING, text)

    @classmethod
    def error(cls, text: str) -> Self:
        return cls(LogLevel.ERROR, text)


@dataclass(frozen=True, slots=True)
class Decision[StateT]:
    """What a behavior decided for one tick (glossary: Decision). One field per command slot, so a behavior can't ask
    for two movements at once (ADR-0133). TODO: the LED slot comes later (backlog #184)."""

    status: BehaviorStatus
    """Anything but running means the behavior is done. It's an error to be done on the tick that asks for a take-off,
    or to report interrupted, which only the tick plan sets (ADR-0122)."""
    next_state: StateT
    movement: MovementRequest | None = None
    buzzer: BuzzerRequest | None = None
    estimate_reset: ResetEstimateRequest | None = None
    """It has no command slot (ADR-0054)."""
    log_messages: tuple[LogMessage, ...] = ()
    """What the behavior tells the operator, such as the step it just started or why it failed. Logged in this order,
    and only if every request in this decision is approved."""

    @property
    def requests(self) -> tuple[CommandRequest, ...]:
        """Everything it asks for, in the order it would be sent."""
        requests = (self.movement, self.buzzer, self.estimate_reset)
        return tuple(request for request in requests if request is not None)


class Behavior[StateT](ABC):
    """Decision-making logic, run while the safety pre-check passes. A frozen dataclass: its behavior state is passed in
    and handed back, never kept (ADR-0128)."""

    __slots__ = ()

    start_state: StateT
    """The behavior state on the first tick."""

    @abstractmethod
    def decide(self, state: StateT, tick: TickContext, refusals: tuple[Refusal, ...]) -> Decision[StateT]:
        """Decide what to do this tick. Pure: the same arguments always give the same decision, since it can run
        several times in a tick. `refusals`: this tick's so far, empty on the first attempt.

        Only runs after the safety pre-check passed (see `get_pre_check_failures`). So the position estimate,
        the drone status, the down range and the battery voltage are present and fresh, and their numbers are finite.
        The down range may still have no distance: out of range means clear, invalid means unknown. The velocity
        uncertainty may be unusable on the floor and in the initial climb, and the velocity estimate at any time.
        """
