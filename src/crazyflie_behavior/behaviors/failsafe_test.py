"""The failsafe test (ADR-0041): the behavior for the Failsafe low and Failsafe high field tests.

Arm, take off to the height it's given, hover, and wait for the failsafe to
land the drone. The program forges a low battery during the initial climb
(Failsafe low) or during the hover, `hover_duration_before_fault` after it
starts (Failsafe high); the safety pre-check fails, the flight is over, and the
failsafe landing lands the drone. From then on this behavior no longer runs, so
it never sees the landing: the tick loop goes on ticking while the drone lands,
and the run ends once it's down (ADR-0083). So this behavior never succeeds: the
test passes when the run's result says it was interrupted (ADR-0122), and the
only ways it reports done are the ways the test failed.

Failure rule (ADR-0033): the first refused request ends the test, since the
basic sequence is what's tested and an unexpected state is the finding. So does
a climb that fails or a drone that comes down by itself during the take-off, and
so do its time limits: arming too slowly, a take-off that doesn't reach the
height, and a hover that goes on past `hover_time_limit` (the injected fault never
took effect). Every failure is logged as an error with its reason and ends the test
failed at once; a flying drone is then landed by the flight end (ADR-0122), so a
fault that fires during that landing can't turn the failure into a pass.
"""

from dataclasses import dataclass
from typing import ClassVar

from crazyflie_behavior.behaviors.behavior import Behavior, BehaviorStatus, Decision, LogMessage
from crazyflie_behavior.behaviors.hover_test import HoverTestTuning
from crazyflie_behavior.behaviors.take_off import start_take_off, take_off
from crazyflie_behavior.flight_state import PhaseEndReason
from crazyflie_behavior.safety.requests import (
    ArmRequest,
    Refusal,
    TakeOffRequest,
    format_refusals,
)
from crazyflie_behavior.safety.tick_context import TickContext
from crazyflie_behavior.tuning import OverrideRange, TuningGroup, get_override_range_for, make_overridable_field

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


type _FailsafeTestState = _Start | _Arming | _TakingOff | _Hovering
"""The failsafe test's behavior state (ADR-0122). Every deadline is a snapshot time. A transition replaces the whole
object."""


@dataclass(frozen=True, slots=True)
class FailsafeTest(Behavior[_FailsafeTestState]):
    """Arm, take off to a height, hover, and wait for the failsafe to land the drone."""

    tuning: FailsafeTestTuning
    """Its take-off height is the height the drone takes off to: Failsafe high's fault fires there, Failsafe low's
    during the initial climb below it."""
    start_state: _FailsafeTestState = _Start()

    def decide(
        self, state: _FailsafeTestState, tick: TickContext, refusals: tuple[Refusal, ...]
    ) -> Decision[_FailsafeTestState]:
        if refusals:
            return _fail(state, format_refusals(refusals))
        status = tick.snapshot.drone_status
        position = tick.snapshot.position_estimate
        if status is None or position is None:
            raise RuntimeError(
                "decide ran without a drone status or position: the safety pre-check should rule this out"
            )
        now = tick.snapshot.time
        height = position.value.z
        tuning = self.tuning
        match state:
            case _Start():
                return Decision(
                    BehaviorStatus.RUNNING,
                    _Arming(deadline=now + tuning.arm_time_limit),
                    movement=ArmRequest(),
                    log_messages=(LogMessage.info("Failsafe test: arming"),),
                )
            case _Arming():
                if status.value.is_armed:
                    message = LogMessage.info(f"Failsafe test: armed. Taking off to {tuning.take_off_height:.2f} m")
                    return Decision(
                        BehaviorStatus.RUNNING,
                        _TakingOff(deadline=now + tuning.take_off_time_limit),
                        movement=start_take_off(tick, tuning.take_off_height),
                        log_messages=(message,),
                    )
                if now > state.deadline:
                    return _fail(state, f"the drone didn't report armed within {tuning.arm_time_limit:g} s")
            case _TakingOff():
                step = take_off(tick, tuning.take_off_height)
                if isinstance(step, PhaseEndReason):
                    return _fail(state, step.value)
                if isinstance(step, TakeOffRequest):  # a second one, which a test never wants
                    return _fail(state, "the drone came down by itself during the take-off")
                if step is None and is_at_take_off_height(height, tuning.take_off_height, tuning.height_tolerance):
                    return Decision(
                        BehaviorStatus.RUNNING,
                        _Hovering(deadline=now + tuning.hover_time_limit),
                        log_messages=(LogMessage.info(f"Failsafe test: hovering at {height:.2f} m"),),
                    )
                if now > state.deadline:
                    return _fail(
                        state,
                        f"not at {tuning.take_off_height:.2f} m after {tuning.take_off_time_limit:g} s "
                        f"(at {height:.2f} m)",
                    )
                return Decision(BehaviorStatus.RUNNING, state, movement=step)
            case _Hovering():
                if now > state.deadline:
                    # The injected fault never took effect, so the flight end lands the drone normally.
                    return _fail(
                        state, f"the failsafe didn't land the drone within {tuning.hover_time_limit:g} s of hovering"
                    )
        return Decision(BehaviorStatus.RUNNING, state)


def _fail(state: _FailsafeTestState, message: str) -> Decision[_FailsafeTestState]:
    return Decision(BehaviorStatus.FAILED, state, log_messages=(LogMessage.error(f"Failsafe test failed: {message}"),))
