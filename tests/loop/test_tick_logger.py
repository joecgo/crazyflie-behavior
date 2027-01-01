"""The tick logger (ADR-0129): when each message of a tick is logged, and in which order."""

import logging
import math
from dataclasses import replace

import pytest
from tests.command_examples import APPROACH_FLOOR, make_take_off
from tests.safety.safety_test_helpers import FLYING as STATUS_FLYING
from tests.safety.safety_test_helpers import IN_FLIGHT, NOW, snapshot, tick_context

from crazyflie_behavior.behaviors.behavior import BehaviorStatus, LogMessage
from crazyflie_behavior.drone_commands import HighLevelMove
from crazyflie_behavior.flight_state import Cruise, PhaseEndReason
from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.loop.tick_logger import TickLogger
from crazyflie_behavior.loop.tick_plan import FlightEnd, TickPlan, TickStepState
from crazyflie_behavior.safety.approved_commands import ApprovedFlightCommand, ApprovedRequest, Attempt, JudgedRequest
from crazyflie_behavior.safety.requests import (
    ArmRequest,
    BrokenRule,
    CommandRequest,
    FlightEndReason,
    MoveToRequest,
    Refused,
    SafetyRule,
)

NOTHING_HAPPENED = TickPlan(tick_context(snapshot(STATUS_FLYING)), TickStepState(IN_FLIGHT, behavior_state="hovering"))
"""A tick's plan with nothing to log. Each test changes what it needs."""


def refuse(request: CommandRequest, *broken_rules: BrokenRule) -> Attempt:
    """An attempt whose only request was refused."""
    return Attempt((JudgedRequest(request, Refused(broken_rules)),))


FLYING = BrokenRule(SafetyRule.ALREADY_FLYING, "the drone is flying")
AT_3_50_V = BrokenRule(SafetyRule.BATTERY_BELOW_TAKE_OFF_LIMIT, "battery at 3.50 V")
AT_3_49_V = BrokenRule(SafetyRule.BATTERY_BELOW_TAKE_OFF_LIMIT, "battery at 3.49 V")
OUTSIDE = BrokenRule(SafetyRule.OUTSIDE_FLIGHT_BOX, "outside the flight box")
LANDING = BrokenRule(SafetyRule.LANDING, "the drone is landing")

ARM = refuse(ArmRequest(), FLYING)
TAKE_OFF = refuse(make_take_off(0.5), FLYING)
MOVE_OUTSIDE = refuse(MoveToRequest(Vector3(9.0, 0.0, 0.5)), OUTSIDE)
MOVE_WHILE_LANDING = refuse(MoveToRequest(Vector3(0.0, 0.0, 0.5)), LANDING)

ARM_LINE = "Refused ArmRequest(command=Arm()): the drone is flying"
TAKE_OFF_LINE = f"Refused {make_take_off(0.5)}: the drone is flying"


@pytest.mark.parametrize(
    ("ticks", "lines"),
    [
        pytest.param([(ARM,), (ARM,), (ARM,)], [ARM_LINE], id="one refusal on every tick"),
        # The same rule, so the request's type is what tells them apart.
        pytest.param([(ARM, TAKE_OFF)] * 3, [ARM_LINE, TAKE_OFF_LINE], id="two refusals on every tick"),
        pytest.param([(ARM, ARM, ARM)], [ARM_LINE], id="three attempts of one tick"),
        pytest.param([(ARM,), (), (ARM,)], [ARM_LINE, ARM_LINE], id="stops for a tick and comes back"),
        pytest.param(
            [(refuse(make_take_off(0.5), AT_3_50_V),), (refuse(make_take_off(0.5), AT_3_49_V),)],
            [f"Refused {make_take_off(0.5)}: battery at 3.50 V"],
            id="a new number in the message",
        ),
        pytest.param(
            [(TAKE_OFF,), (refuse(make_take_off(0.5), FLYING, AT_3_50_V),)],
            [TAKE_OFF_LINE, f"{TAKE_OFF_LINE}; battery at 3.50 V"],
            id="a second rule joins on the next tick",
        ),
        # The same type of request, so the rule is what tells them apart.
        pytest.param(
            [(MOVE_WHILE_LANDING, MOVE_OUTSIDE)],
            [
                "Refused MoveToRequest(position=Vector3(x=0.0, y=0.0, z=0.5), duration=None): the drone is landing",
                "Refused MoveToRequest(position=Vector3(x=9.0, y=0.0, z=0.5), duration=None): outside the flight box",
            ],
            id="two new refusals on one tick",
        ),
    ],
)
def test_a_refusal_is_logged_once_per_streak(
    ticks: list[tuple[Attempt, ...]], lines: list[str], caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)
    tick_logger = TickLogger()

    for attempts in ticks:
        tick_logger.write(replace(NOTHING_HAPPENED, attempts=attempts))

    assert caplog.messages == lines


INFO = logging.INFO
WARNING = logging.WARNING
PHASE_END_LINES: dict[PhaseEndReason, tuple[int, str]] = {
    PhaseEndReason.CLIMB_DONE: (INFO, "Initial climb done at 0.500 m by the down range."),
    PhaseEndReason.CLIMB_TIME_LIMIT_UP: (
        WARNING,
        "The initial climb hasn't ended 1.5 s after the take-off. Landing.",
    ),
    PhaseEndReason.CLIMB_WITHOUT_FLOW: (
        WARNING,
        "No flow at the end of the initial climb, 0.500 m by the down range (velocity uncertainty 0.010 m/s). Landing.",
    ),
    PhaseEndReason.CLIMB_STALE_VELOCITY_UNCERTAINTY: (
        WARNING,
        "The velocity uncertainty is 0.50 s old at the end of the initial climb. Landing.",
    ),
    PhaseEndReason.LANDING_HOVER_DONE: (INFO, "The hover before the landing is done."),
    PhaseEndReason.APPROACH_DONE: (INFO, "Landing approach done at 0.500 m by the down range."),
    PhaseEndReason.APPROACH_BACKUP_TIME_UP: (
        WARNING,
        "The down range hasn't reached the final descent height 1 s after the landing approach's go_to ended. "
        "Starting the final descent.",
    ),
    PhaseEndReason.TOUCHDOWN_CONFIRMED: (INFO, "Touchdown confirmed; stopping the motors."),
    PhaseEndReason.DESCENT_TIME_LIMIT_UP: (
        WARNING,
        "Touchdown never confirmed by the down range; the final descent's time limit is up, so the drone must be on "
        "the floor. Stopping the motors.",
    ),
}


@pytest.mark.parametrize("reason", PhaseEndReason, ids=lambda reason: reason.value)
def test_each_phase_end_reason_has_its_own_line(reason: PhaseEndReason, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO)
    tick = tick_context(snapshot(STATUS_FLYING, velocity_uncertainty_age=0.5))

    TickLogger().write(replace(NOTHING_HAPPENED, tick=tick, phase_end_reason=reason))

    assert [(record.levelno, record.getMessage()) for record in caplog.records] == [PHASE_END_LINES[reason]]


# --- The flight end ---------------------------------------------------------------------

LOW_BATTERY = BrokenRule(SafetyRule.LOW_BATTERY, "battery at 3.10 V")
FLIGHT_END_LINES: dict[FlightEndReason, tuple[int, str]] = {
    FlightEndReason.PRE_CHECK_FAILED: (WARNING, "Safety pre-check failed: battery at 3.10 V. Landing."),
    FlightEndReason.STOP_REQUEST: (INFO, "The flight is over: a stop request. Landing."),
    FlightEndReason.BEHAVIOR_DONE_IN_FLIGHT: (
        WARNING,
        "The flight is over: the behavior was done with its flight still started. Landing.",
    ),
    FlightEndReason.NO_COMMAND: (
        WARNING,
        "The flight is over: the behavior made no flight request in a phase that needs one. Landing.",
    ),
    FlightEndReason.ERROR: (WARNING, "The flight is over: an error ended the tick loop. Landing."),
}
"""Each one's level and line."""


@pytest.mark.parametrize("reason", FlightEndReason, ids=lambda reason: reason.name)
def test_the_flight_ends_line_comes_once_after_the_behaviors_messages(
    reason: FlightEndReason, caplog: pytest.LogCaptureFixture
) -> None:
    """The behavior's messages say why it gave up, so they come first."""
    caplog.set_level(logging.INFO)
    ended = replace(NOTHING_HAPPENED.next_state, flight_end=FlightEnd(reason, NOW, (LOW_BATTERY,)))
    tick_logger = TickLogger()

    tick_logger.write(replace(NOTHING_HAPPENED, next_state=ended, log_messages=(LogMessage.info("Gave up"),)))
    later = replace(NOTHING_HAPPENED.tick.snapshot, time=NOW + 0.05)
    tick_logger.write(replace(NOTHING_HAPPENED, tick=tick_context(later), next_state=ended))

    lines = [(record.levelno, record.getMessage()) for record in caplog.records]
    assert lines == [(INFO, "Gave up"), FLIGHT_END_LINES[reason]]


def test_a_phase_ends_line_comes_before_the_flight_ends_line(caplog: pytest.LogCaptureFixture) -> None:
    """A climb that ran out of time can end its phase and the flight on the same tick."""
    caplog.set_level(logging.INFO)
    phase_end, flight_end = PhaseEndReason.CLIMB_TIME_LIMIT_UP, FlightEndReason.NO_COMMAND
    ended = replace(NOTHING_HAPPENED.next_state, flight_end=FlightEnd(flight_end, NOW))

    TickLogger().write(replace(NOTHING_HAPPENED, next_state=ended, phase_end_reason=phase_end))

    assert caplog.messages == [PHASE_END_LINES[phase_end][1], FLIGHT_END_LINES[flight_end][1]]


def test_the_interrupted_line_names_the_behaviors_state(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO)
    interrupted = replace(
        NOTHING_HAPPENED.next_state,
        behavior_status=BehaviorStatus.INTERRUPTED,
        flight_end=FlightEnd(FlightEndReason.STOP_REQUEST, NOW),
    )

    TickLogger().write(replace(NOTHING_HAPPENED, next_state=interrupted))

    assert caplog.messages[-1] == "The behavior was interrupted in hovering: a stop request"


# --- A move's duration --------------------------------------------------------------------


def move_lasting(duration: float | None) -> ApprovedRequest:
    target = Vector3(1.0, 0.5, 0.75)
    return ApprovedRequest(MoveToRequest(target, duration), ApprovedFlightCommand(HighLevelMove(target, 2.5), Cruise()))


NAN_MOVE = move_lasting(math.nan)


@pytest.mark.parametrize(
    ("sent_per_tick", "warning_count"),
    [
        ([NAN_MOVE, move_lasting(math.inf), move_lasting(None), move_lasting(3.0), NAN_MOVE], 2),
        ([ApprovedRequest(APPROACH_FLOOR, NAN_MOVE.verdict)], 0),
    ],
    ids=["a streak of two, two that are fine, a new streak", "the failsafe landing took the move's place"],
)
def test_a_moves_duration_that_isnt_finite_is_warned_about_once_per_streak(
    sent_per_tick: list[ApprovedRequest], warning_count: int, caplog: pytest.LogCaptureFixture
) -> None:
    """It's a behavior's bug, and the move still goes ahead, so nothing in the flight shows it."""
    tick_logger = TickLogger()
    asked = Attempt((JudgedRequest(NAN_MOVE.request, NAN_MOVE.verdict),))

    for sent in sent_per_tick:
        tick_logger.write(replace(NOTHING_HAPPENED, attempts=(asked,), requests_to_send=(sent,)))

    warnings = [message.split(":")[0] for message in caplog.messages]
    assert warnings == ["A move's duration isn't finite (nan)"] * warning_count
