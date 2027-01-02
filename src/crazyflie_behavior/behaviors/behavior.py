"""What every behavior is made of.

A behavior decides what the drone does, such as taking off, hovering and then
landing. On every tick it looks at the latest snapshot and at how far it has
come, and asks for the commands it wants. It never commands the drone itself:
the safety rules judge each request, and the tick step sends what was approved
(ADR-0008).

In code, a behavior is one function, `decide`, with the behavior state to call
it with on the first tick. The function is pure: it remembers nothing, and
returns the next behavior state with its requests (ADR-0128).
"""

from collections.abc import Callable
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


@dataclass(frozen=True, slots=True)
class Behavior[StateT]:
    """Decides what the drone does, on every tick whose safety pre-check passes. It remembers nothing itself: the
    behavior state is passed to `decide`, which returns the next one (ADR-0128)."""

    start_state: StateT
    """The behavior state on the first tick."""
    decide: Callable[[StateT, TickContext, tuple[Refusal, ...]], Decision[StateT]]
    """Decides what to do this tick, from the behavior state, the tick context and the requests refused so far on this
    tick, which are empty on the first attempt. The same arguments must always give the same decision, because this can
    run several times in a tick.

    This only runs after the safety pre-check passed, so the values it requires are present and fresh (see
    `get_pre_check_failures`). Check any other value with `is_value_usable` before using it.
    """
