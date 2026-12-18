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
its time limits: arming too slowly ends it at once, a take-off that doesn't
reach the height lands first, and a hover that goes on past `hover_time_limit`
(the injected fault never took effect) lands the drone normally. Every failure
is logged as an error with its reason, and the test then ends failed.
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from typing import ClassVar

from crazyflie_behavior.behaviors.behavior import Behavior, BehaviorStatus
from crazyflie_behavior.behaviors.hover_test import HoverTestTuning
from crazyflie_behavior.safety.requests import Arm, CommandRequest, Land, TakeOff, Verdict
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


class _Step(Enum):
    START = "start"
    ARMING = "arming"
    TAKING_OFF = "taking off"
    HOVERING = "hovering"
    LANDING = "landing"
    DONE = "done"


class FailsafeTest(Behavior):
    """Arm, take off to a height, hover, and wait for the failsafe to land the drone."""

    def __init__(self, tuning: FailsafeTestTuning) -> None:
        """`tuning`'s take-off height is the height the drone takes off to: Failsafe high's fault fires there,
        Failsafe low's during the initial climb below it."""
        self._tuning = tuning
        self._take_off_height = tuning.take_off_height
        self._step = _Step.START
        self._step_started_at = 0.0
        """The snapshot time the current step started."""

    def tick(self, snapshot: Snapshot, ask_safety_layer: Callable[[CommandRequest], Verdict]) -> BehaviorStatus:
        status = snapshot.drone_status
        position = snapshot.position_estimate
        if status is None or position is None:
            raise RuntimeError("tick ran without a drone status or position: the safety pre-check should rule this out")
        now = snapshot.time
        time_in_step = now - self._step_started_at
        match self._step:
            case _Step.START:
                if self._ask_or_fail(ask_safety_layer, Arm(), now):
                    logger.info("Failsafe test: arming")
                    self._start_step(_Step.ARMING, now)
            case _Step.ARMING:
                if status.value.is_armed:
                    if self._ask_or_fail(ask_safety_layer, TakeOff(self._take_off_height), now):
                        logger.info("Failsafe test: armed. Taking off to %.2f m", self._take_off_height)
                        self._start_step(_Step.TAKING_OFF, now)
                elif time_in_step > self._tuning.arm_time_limit:
                    self._fail(f"the drone didn't report armed within {self._tuning.arm_time_limit:g} s", now)
            case _Step.TAKING_OFF:
                height = position.value.z
                if is_at_take_off_height(height, self._take_off_height, self._tuning.height_tolerance):
                    logger.info("Failsafe test: hovering at %.2f m", height)
                    self._start_step(_Step.HOVERING, now)
                elif time_in_step > self._tuning.take_off_time_limit:
                    self._fail(
                        f"not at {self._take_off_height:.2f} m after {self._tuning.take_off_time_limit:g} s "
                        f"(at {height:.2f} m). Landing",
                        now,
                    )
                    self._land(ask_safety_layer, now)
            case _Step.HOVERING:
                if time_in_step > self._tuning.hover_time_limit:
                    self._fail(
                        # The injected fault never took effect, so this lands the drone normally.
                        f"the failsafe didn't land the drone within {self._tuning.hover_time_limit:g} s of hovering. "
                        "Landing",
                        now,
                    )
                    self._land(ask_safety_layer, now)
            case _Step.LANDING:
                if not status.value.is_flying:
                    logger.info("Failsafe test: landed after a failure.")
                    self._start_step(_Step.DONE, now)
            case _Step.DONE:
                pass
        # Every way to DONE is a failure: a passing test is interrupted by the flight end while it runs.
        return BehaviorStatus.FAILED if self._step is _Step.DONE else BehaviorStatus.RUNNING

    def _land(self, ask_safety_layer: Callable[[CommandRequest], Verdict], now: float) -> None:
        if self._ask_or_fail(ask_safety_layer, Land(), now):
            self._start_step(_Step.LANDING, now)

    def _ask_or_fail(
        self,
        ask_safety_layer: Callable[[CommandRequest], Verdict],
        command_request: CommandRequest,
        now: float,
    ) -> bool:
        """Make a command request; returns whether it was approved. A refused one ends the test."""
        verdict = ask_safety_layer(command_request)
        if not verdict.is_approved:
            self._fail(f"{command_request} was refused: {verdict.reason}", now)
        return verdict.is_approved

    def _fail(self, reason: str, now: float) -> None:
        logger.error("Failsafe test failed: %s", reason)
        self._start_step(_Step.DONE, now)

    def _start_step(self, step: _Step, now: float) -> None:
        self._step = step
        self._step_started_at = now
