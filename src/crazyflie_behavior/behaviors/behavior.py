"""What every behavior implements.

A behavior reads the tick's snapshot and makes command requests, which the
safety layer answers at once (ADR-0025). It never commands the drone itself:
only the safety layer does (ADR-0008).
"""

from abc import ABC, abstractmethod
from collections.abc import Callable
from enum import Enum

from crazyflie_behavior.safety.requests import CommandRequest, Verdict
from crazyflie_behavior.snapshot import Snapshot


class BehaviorStatus(Enum):
    """What a behavior's tick reports (glossary: Behavior status, ADR-0122)."""

    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    INTERRUPTED = "interrupted"
    """Set by the tick step, never by a behavior: the flight end cut it off while it ran."""


class Behavior(ABC):
    """Decision-making logic, run once per tick while the safety pre-check passes."""

    @abstractmethod
    def tick(self, snapshot: Snapshot, ask_safety_layer: Callable[[CommandRequest], Verdict]) -> BehaviorStatus:
        """Decide this tick, making command requests through `ask_safety_layer`. Returns the behavior's status:
        anything but running means it's done. Never interrupted, which only the tick step sets (ADR-0122).

        Only runs after the safety pre-check passed, so every value the safety
        pre-check checks is present and fresh, and the position estimate and battery
        voltage are finite, as is the down range distance when there is one: an
        out-of-range reading has none (see `get_safety_pre_check_failures`).
        """
