"""The failsafe test (ADR-0041): the behavior for the Failsafe low and Failsafe high field tests.

Arm, take off to the height it's given, hover, and wait for the failsafe to
land the drone. The failsafe is the safety layer's: the program forges a low
battery during the initial climb (Failsafe low) or during the hover,
`hover_duration_before_fault` after it starts (Failsafe high); the safety
pre-check fails, and the safety layer lands the drone and ends the flight. From
then on the tick step no longer runs this behavior, so it never sees the
landing: the tick loop goes on ticking while the drone lands, and the run ends
once it's down (ADR-0083). So this behavior never succeeds: the test passes
when the tick step reports it interrupted (ADR-0122), and the only ways it
reports done are the ways the test failed.

Failure rule (ADR-0033): the first refused request ends the test, since the
basic sequence is what's tested and an unexpected state is the finding. So do
its time limits: arming too slowly, a take-off that doesn't reach the height,
and a hover that goes on past `hover_time_limit` (the injected fault never took
effect). Every failure is logged as an error with its reason and ends the test
failed at once; a flying drone is then landed by the flight end (ADR-0122), so a
fault that fires during that landing can't turn the failure into a pass.
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import ClassVar

from crazyflie_behavior.behaviors.behavior import Behavior, BehaviorStatus
from crazyflie_behavior.behaviors.hover_test import HoverTestTuning
from crazyflie_behavior.safety.requests import (
    Arm,
    CommandRequest,
    Refused,
    TakeOff,
    Verdict,
    format_broken_rules,
)
from crazyflie_behavior.snapshot import Snapshot
from crazyflie_behavior.tuning import OverrideRange, TuningGroup, get_override_range_for, make_overridable_field

logger = logging.getLogger(__name__)

_HOVER_TEST_DEFAULTS = HoverTestTuning()
"""The hover test's defaults. The failsafe test's tuning copies values from them, such as its take-off height."""


def _get_hover_take_off_height_override_range() -> OverrideRange:
    """The override range of the hover test's take-off height (ADR-0071). The failsafe test's take-off height has the
    same override range."""
    override_range = get_override_range_for(_HOVER_TEST_DEFAULTS, "take_off_height")
    if override_range is None:
        raise RuntimeError("The hover test's take-off height has no override range")
    return override_range


_HOVER_TAKE_OFF_HEIGHT_OVERRIDE_RANGE = _get_hover_take_off_height_override_range()


@dataclass(frozen=True, slots=True)
class FailsafeTestTuning(TuningGroup):
    """The failsafe test's tuning values (ADR-0115). Its take-off height, `arm_time_limit` and `take_off_time_limit`
    default to the hover test's."""

    NAME: ClassVar[str] = "failsafe_test"

    take_off_height: float = make_overridable_field(
        _HOVER_TEST_DEFAULTS.take_off_height,
        lowest=_HOVER_TAKE_OFF_HEIGHT_OVERRIDE_RANGE.lowest,
        highest=_HOVER_TAKE_OFF_HEIGHT_OVERRIDE_RANGE.highest,
        unit=_HOVER_TAKE_OFF_HEIGHT_OVERRIDE_RANGE.unit,
    )
    """Meters: both failsafe tests' take-off height, by default the Hover test's (ADR-0049). Failsafe low's fault fires
    during the initial climb, so the drone gets there only if the fault never fires. Its override range is the
    Hover test's, which `take_off_time_limit` is sized for (ADR-0071)."""
    height_tolerance: float = 0.05
    """Meters: this close to the take-off height counts as there. A fixed distance, not a fraction
    of the height. It must stay below the take-off height, or the floor counts as being there.
    (The Hover test has its own, in `HoverTestTuning`.)"""
    arm_time_limit: float = _HOVER_TEST_DEFAULTS.arm_time_limit
    """Seconds for the drone status to show armed."""
    take_off_time_limit: float = _HOVER_TEST_DEFAULTS.take_off_time_limit
    """Seconds to reach the take-off height."""
    hover_time_limit: float = 10.0
    """Seconds of hovering after which the injected fault is taken never to have worked. Longer
    than the forged low battery drone's default wait before it forges the battery (`hover_duration_before_fault`
    in `programs/faults/forged_low_battery.py`, ADR-0041): `tests/programs/faults/test_forged_low_battery.py`
    checks that it stays longer."""


def is_at_take_off_height(height: float, take_off_height: float, height_tolerance: float) -> bool:
    """Whether `height` is within `height_tolerance` of `take_off_height` (meters)."""
    return abs(height - take_off_height) <= height_tolerance


@dataclass(frozen=True, slots=True)
class _Start:
    """Nothing asked for yet."""


@dataclass(frozen=True, slots=True)
class _Arming:
    """Waiting for the drone status to show armed."""

    deadline: float


@dataclass(frozen=True, slots=True)
class _TakingOff:
    """Climbing to the take-off height."""

    deadline: float


@dataclass(frozen=True, slots=True)
class _Hovering:
    """At the take-off height, waiting for the failsafe to end the flight."""

    deadline: float


@dataclass(frozen=True, slots=True)
class _Failed:
    """Asks for nothing more. The only way the test ends itself: one that passes is interrupted by the flight end while
    it runs."""


type _FailsafeTestState = _Start | _Arming | _TakingOff | _Hovering | _Failed
"""The failsafe test's behavior state (ADR-0122). Every deadline is a snapshot time. A transition replaces the whole
object."""


class FailsafeTest(Behavior):
    """Arm, take off to a height, hover, and wait for the failsafe to land the drone."""

    def __init__(self, tuning: FailsafeTestTuning) -> None:
        """`tuning`'s take-off height is the height the drone takes off to: Failsafe high's fault fires there,
        Failsafe low's during the initial climb below it."""
        self._tuning = tuning
        self._state: _FailsafeTestState = _Start()

    def tick(self, snapshot: Snapshot, ask_safety_layer: Callable[[CommandRequest], Verdict]) -> BehaviorStatus:
        status = snapshot.drone_status
        position = snapshot.position_estimate
        if status is None or position is None:
            raise RuntimeError("tick ran without a drone status or position: the safety pre-check should rule this out")
        now = snapshot.time
        height = position.value.z
        tuning = self._tuning
        match self._state:
            case _Start():
                self._start_arming(snapshot, ask_safety_layer)
            case _Arming() as arming:
                if status.value.is_armed:
                    self._start_taking_off(snapshot, ask_safety_layer)
                elif now > arming.deadline:
                    self._fail(f"the drone didn't report armed within {tuning.arm_time_limit:g} s")
            case _TakingOff() as taking_off:
                if is_at_take_off_height(height, tuning.take_off_height, tuning.height_tolerance):
                    logger.info("Failsafe test: hovering at %.2f m", height)
                    self._state = _Hovering(deadline=now + tuning.hover_time_limit)
                elif now > taking_off.deadline:
                    self._fail(
                        f"not at {tuning.take_off_height:.2f} m after {tuning.take_off_time_limit:g} s "
                        f"(at {height:.2f} m)"
                    )
            case _Hovering() as hovering:
                if now > hovering.deadline:
                    # The injected fault never took effect, so the flight end lands the drone normally.
                    self._fail(f"the failsafe didn't land the drone within {tuning.hover_time_limit:g} s of hovering")
            case _Failed():
                pass
        return BehaviorStatus.FAILED if isinstance(self._state, _Failed) else BehaviorStatus.RUNNING

    def _start_arming(self, snapshot: Snapshot, ask_safety_layer: Callable[[CommandRequest], Verdict]) -> None:
        if self._ask_or_fail(ask_safety_layer, Arm()):
            logger.info("Failsafe test: arming")
            self._state = _Arming(deadline=snapshot.time + self._tuning.arm_time_limit)

    def _start_taking_off(self, snapshot: Snapshot, ask_safety_layer: Callable[[CommandRequest], Verdict]) -> None:
        if self._ask_or_fail(ask_safety_layer, TakeOff(self._tuning.take_off_height)):
            logger.info("Failsafe test: armed. Taking off to %.2f m", self._tuning.take_off_height)
            self._state = _TakingOff(deadline=snapshot.time + self._tuning.take_off_time_limit)

    def _ask_or_fail(
        self, ask_safety_layer: Callable[[CommandRequest], Verdict], command_request: CommandRequest
    ) -> bool:
        """Make a command request; returns whether it was approved. A refused one ends the test."""
        verdict = ask_safety_layer(command_request)
        if isinstance(verdict, Refused):
            self._fail(f"{command_request} was refused: {format_broken_rules(verdict.broken_rules)}")
            return False
        return True

    def _fail(self, message: str) -> None:
        logger.error("Failsafe test failed: %s", message)
        self._state = _Failed()
