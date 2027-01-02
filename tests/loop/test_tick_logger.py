"""The tick logger (ADR-0129): when each message of a tick is logged, and in which order."""

import logging
import math
from dataclasses import replace

import pytest
from tests.command_examples import APPROACH_FLOOR, make_take_off
from tests.default_tuning import DECISION_TUNING, RESCUE_LANDING_TUNING, TICK_TUNING
from tests.safety.safety_test_helpers import FLYING as STATUS_FLYING
from tests.safety.safety_test_helpers import (
    IN_FLIGHT,
    IN_THE_FINAL_DESCENT,
    IN_THE_INITIAL_CLIMB,
    IN_THE_LANDING_APPROACH,
    NOW,
    snapshot,
    tick_context,
    with_down_range,
)

from crazyflie_behavior.behaviors.behavior import BehaviorStatus, LogMessage
from crazyflie_behavior.behaviors.rescue_landing import make_rescue_landing
from crazyflie_behavior.drone_commands import HighLevelMove
from crazyflie_behavior.flight_state import Cruise, FlightState, PhaseEndReason
from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.loop import tick_logger
from crazyflie_behavior.loop.tick_logger import LogStreaks, write_tick_messages
from crazyflie_behavior.loop.tick_plan import FlightEnd, TickPlan, TickStepState, plan_tick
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
from crazyflie_behavior.snapshot import RangeReading, Snapshot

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
    streaks = LogStreaks()

    for attempts in ticks:
        streaks = write_tick_messages(replace(NOTHING_HAPPENED, attempts=attempts), streaks)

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
    PhaseEndReason.STEADY_CLIMB_DONE: (INFO, "Steady climb done at 0.500 m by the position estimate."),
    PhaseEndReason.STEADY_CLIMB_BACKUP_TIME_UP: (
        WARNING,
        "The steady climb took 1 s longer than planned, 0.500 m by the position estimate. Landing.",
    ),
    PhaseEndReason.APPROACH_DONE: (INFO, "Landing approach done at 0.500 m by the down range."),
    PhaseEndReason.APPROACH_WITHOUT_DOWN_RANGE_DISTANCE: (
        WARNING,
        "The landing approach is over: no down range distance. Starting the final descent.",
    ),
    PhaseEndReason.APPROACH_BACKUP_TIME_UP: (
        WARNING,
        "The landing approach took 1 s longer than planned, 0.500 m by the down range. Starting the final descent.",
    ),
    PhaseEndReason.APPROACH_WITHOUT_FLOW: (
        WARNING,
        "The landing approach is over: the velocity uncertainty is 0.50 s old, 0.500 m by the down range. Starting the "
        "final descent.",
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

    write_tick_messages(replace(NOTHING_HAPPENED, tick=tick, phase_end_reason=reason), LogStreaks())

    assert [(record.levelno, record.getMessage()) for record in caplog.records] == [PHASE_END_LINES[reason]]


# --- A landing without its approach -------------------------------------------------------

LOW = with_down_range(snapshot(STATUS_FLYING), RangeReading.at_distance(0.1))
"""Under the final descent height."""


def plan_landing(flight_state: FlightState, tick_snapshot: Snapshot) -> TickPlan[object]:
    """A tick of the failsafe landing, in a flight that a stop request ended a tick ago."""
    behavior = make_rescue_landing(RESCUE_LANDING_TUNING)
    flight_end = FlightEnd(FlightEndReason.STOP_REQUEST, NOW - 0.05)
    state = TickStepState(flight_state, behavior.start_state, flight_end=flight_end)
    return plan_tick(state, tick_snapshot, False, behavior, DECISION_TUNING, TICK_TUNING)


@pytest.mark.parametrize(
    ("tick_snapshot", "why"),
    [
        (with_down_range(snapshot(STATUS_FLYING), RangeReading.invalid()), "no down range distance"),
        (snapshot(STATUS_FLYING, down_age=0.5), "the down range is 0.50 s old"),
        (
            replace(snapshot(STATUS_FLYING), velocity_uncertainty=None),
            "no velocity uncertainty yet, 0.500 m by the down range",
        ),
        (
            snapshot(STATUS_FLYING, velocity_uncertainty=0.2),
            "no flow by a velocity uncertainty of 0.200 m/s, 0.500 m by the down range",
        ),
        (
            snapshot(STATUS_FLYING, velocity_uncertainty_age=0.5),
            "the velocity uncertainty is 0.50 s old, 0.500 m by the down range",
        ),
    ],
    ids=["no distance", "an old distance", "no velocity uncertainty", "no flow", "an old velocity uncertainty"],
)
def test_a_landing_approach_that_ends_early_says_why(
    tick_snapshot: Snapshot, why: str, caplog: pytest.LogCaptureFixture
) -> None:
    """A value that's only too old isn't logged as lost: the telemetry may have stopped for a moment."""
    caplog.set_level(logging.INFO)

    write_tick_messages(plan_landing(IN_THE_LANDING_APPROACH, tick_snapshot), LogStreaks())

    assert [(record.levelno, record.getMessage()) for record in caplog.records] == [
        (WARNING, f"The landing approach is over: {why}. Starting the final descent.")
    ]


@pytest.mark.parametrize(
    ("plan", "lines"),
    [
        (
            plan_landing(IN_FLIGHT, LOW),
            [(INFO, "The landing skips its approach: only 0.100 m by the down range. Starting the final descent.")],
        ),
        (
            plan_landing(IN_FLIGHT, snapshot(STATUS_FLYING, down_age=0.5)),
            [(WARNING, "The landing skips its approach: the down range is 0.50 s old. Starting the final descent.")],
        ),
        (plan_landing(IN_FLIGHT, snapshot(STATUS_FLYING)), []),
        (plan_landing(IN_FLIGHT, snapshot(STATUS_FLYING, velocity_uncertainty=0.2)), []),
        (plan_landing(IN_THE_INITIAL_CLIMB, LOW), []),
        (plan_landing(IN_THE_FINAL_DESCENT, LOW), []),
        (replace(NOTHING_HAPPENED, tick=tick_context(LOW)), []),
    ],
    ids=[
        "too low for one",
        "an old distance",
        "an approach starts",
        "without flow it brakes first",
        "from the initial climb",
        "the final descent goes on",
        "hovering low over something",
    ],
)
def test_a_skipped_approach_is_logged_once_and_only_where_there_could_be_one(
    plan: TickPlan[object], lines: list[tuple[int, str]], caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)

    write_tick_messages(plan, LogStreaks())

    assert [(record.levelno, record.getMessage()) for record in caplog.records] == lines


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
    gave_up = replace(NOTHING_HAPPENED, next_state=ended, log_messages=(LogMessage.info("Gave up"),))

    streaks = write_tick_messages(gave_up, LogStreaks())
    later = replace(NOTHING_HAPPENED.tick.snapshot, time=NOW + 0.05)
    write_tick_messages(replace(NOTHING_HAPPENED, tick=tick_context(later), next_state=ended), streaks)

    lines = [(record.levelno, record.getMessage()) for record in caplog.records]
    assert lines == [(INFO, "Gave up"), FLIGHT_END_LINES[reason]]


def test_a_phase_ends_line_comes_before_the_flight_ends_line(caplog: pytest.LogCaptureFixture) -> None:
    """A climb that ran out of time can end its phase and the flight on the same tick."""
    caplog.set_level(logging.INFO)
    phase_end, flight_end = PhaseEndReason.CLIMB_TIME_LIMIT_UP, FlightEndReason.NO_COMMAND
    ended = replace(NOTHING_HAPPENED.next_state, flight_end=FlightEnd(flight_end, NOW))

    write_tick_messages(replace(NOTHING_HAPPENED, next_state=ended, phase_end_reason=phase_end), LogStreaks())

    assert caplog.messages == [PHASE_END_LINES[phase_end][1], FLIGHT_END_LINES[flight_end][1]]


def test_the_interrupted_line_names_the_behaviors_state(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO)
    interrupted = replace(
        NOTHING_HAPPENED.next_state,
        behavior_status=BehaviorStatus.INTERRUPTED,
        flight_end=FlightEnd(FlightEndReason.STOP_REQUEST, NOW),
    )

    write_tick_messages(replace(NOTHING_HAPPENED, next_state=interrupted), LogStreaks())

    assert caplog.messages[-1] == "The behavior was interrupted in hovering: a stop request"


# --- A move's duration --------------------------------------------------------------------


def move_lasting(duration: float | None) -> ApprovedRequest:
    target = Vector3(1.0, 0.5, 0.75)
    return ApprovedRequest(MoveToRequest(target, duration), ApprovedFlightCommand(HighLevelMove(target, 2.5), Cruise()))


NAN_MOVE = move_lasting(math.nan)


@pytest.mark.parametrize(
    ("sent_per_tick", "warning_count"),
    [
        ([(NAN_MOVE,), (move_lasting(math.inf),), (move_lasting(None),), (move_lasting(3.0),), (NAN_MOVE,)], 2),
        ([(NAN_MOVE,), (), (NAN_MOVE,)], 1),
        ([(ApprovedRequest(APPROACH_FLOOR, NAN_MOVE.verdict),)], 0),
    ],
    ids=[
        "a streak of two, two that are fine, a new streak",
        "a tick without a move doesn't end the streak",
        "the failsafe landing took the move's place",
    ],
)
def test_a_moves_duration_that_isnt_finite_is_warned_about_once_per_streak(
    sent_per_tick: list[tuple[ApprovedRequest, ...]], warning_count: int, caplog: pytest.LogCaptureFixture
) -> None:
    """It's a behavior's bug, and the move still goes ahead, so nothing in the flight shows it."""
    streaks = LogStreaks()
    asked = Attempt((JudgedRequest(NAN_MOVE.request, NAN_MOVE.verdict),))

    for sent in sent_per_tick:
        streaks = write_tick_messages(replace(NOTHING_HAPPENED, attempts=(asked,), requests_to_send=sent), streaks)

    warnings = [message.split(":")[0] for message in caplog.messages]
    assert warnings == ["A move's duration isn't finite (nan)"] * warning_count


# --- An error in a message ----------------------------------------------------------------


def test_an_error_in_one_message_keeps_those_before_it(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)

    def break_down(_flight_end: FlightEnd) -> LogMessage:
        raise ValueError("a bug in a log message")

    monkeypatch.setattr(tick_logger, "_make_flight_end_message", break_down)
    ended = replace(NOTHING_HAPPENED.next_state, flight_end=FlightEnd(FlightEndReason.STOP_REQUEST, NOW))
    gave_up = replace(NOTHING_HAPPENED, next_state=ended, log_messages=(LogMessage.info("Gave up"),))

    write_tick_messages(gave_up, LogStreaks())

    assert caplog.messages == ["Gave up", "Couldn't write this tick's log messages. The flight goes on."]
