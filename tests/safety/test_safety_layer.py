"""The safety layer (ADR-0030): its command slots, what it sends, the failsafe, the flight end and the tick's events."""

import logging
from dataclasses import replace

import pytest
from tests.default_tuning import MockAdapterWithDefaults
from tests.safety.safety_test_helpers import ARMED, FLYING, ON_THE_FLOOR, snapshot, tick_context

from crazyflie_behavior.safety.requests import (
    Arm,
    Chirp,
    CommandRequest,
    Hover,
    Land,
    ResetEstimate,
    Silence,
    TakeOff,
    Tone,
)
from crazyflie_behavior.safety.safety_layer import FlightEndReason, ReplacedRequest, SafetyEvents, SafetyLayer
from crazyflie_behavior.snapshot import DroneStatus
from crazyflie_behavior.timing.clock import SimClock

SAFETY_LOGGER = "crazyflie_behavior.safety.safety_layer"


class CallNotingDrone(MockAdapterWithDefaults):
    """The mock adapter, also noting each take-off height it's sent. Updated once, so it takes commands
    (ADR-0104)."""

    def __init__(self) -> None:
        super().__init__(SimClock())
        self.update_take_off_and_landing(self.take_snapshot(0.0))
        self.take_off_heights: list[float] = []

    def take_off(self, height: float) -> None:
        self.take_off_heights.append(height)
        super().take_off(height)


def warnings_in(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]


# --- Sending -----------------------------------------------------------------------


def test_an_approved_request_is_sent_at_the_end_of_the_tick() -> None:
    drone = CallNotingDrone()
    safety_layer = SafetyLayer(drone)
    safety_layer.pre_check(tick_context(snapshot(ON_THE_FLOOR)))

    assert safety_layer.request(Arm()).is_approved
    assert drone.command_log == []
    safety_layer.send()

    assert drone.command_log == ["arm"]


def test_a_take_off_is_sent_with_its_height() -> None:
    drone = CallNotingDrone()
    safety_layer = SafetyLayer(drone)
    safety_layer.pre_check(tick_context(snapshot(ARMED)))

    safety_layer.request(TakeOff(0.75))
    safety_layer.send()

    assert drone.take_off_heights == [0.75]


@pytest.mark.parametrize(("command_request", "command"), [(Hover(), "hover"), (Land(), "land")])
def test_hover_and_land_are_sent_as_themselves(command_request: CommandRequest, command: str) -> None:
    drone = CallNotingDrone()
    safety_layer = SafetyLayer(drone)
    safety_layer.pre_check(tick_context(snapshot(FLYING)))

    safety_layer.request(command_request)
    safety_layer.send()

    assert drone.command_log == [command]


def test_each_command_is_sent_once() -> None:
    drone = CallNotingDrone()
    safety_layer = SafetyLayer(drone)
    safety_layer.pre_check(tick_context(snapshot(ON_THE_FLOOR)))
    safety_layer.request(Arm())
    safety_layer.send()

    safety_layer.pre_check(tick_context(snapshot(ARMED)))
    safety_layer.send()

    assert drone.command_log == ["arm"]


def test_a_refused_request_sends_nothing() -> None:
    drone = CallNotingDrone()
    safety_layer = SafetyLayer(drone)
    safety_layer.pre_check(tick_context(snapshot(ON_THE_FLOOR)))

    assert not safety_layer.request(TakeOff(0.5)).is_approved  # not armed
    safety_layer.send()

    assert drone.command_log == []


def test_a_request_before_any_pre_check_is_refused() -> None:
    assert not SafetyLayer(CallNotingDrone()).request(Arm()).is_approved


# --- The movement slot -----------------------------------------------------------


def test_a_later_request_in_the_same_tick_replaces_the_earlier_with_a_warning(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG, logger=SAFETY_LOGGER)
    drone = CallNotingDrone()
    safety_layer = SafetyLayer(drone)
    safety_layer.pre_check(tick_context(snapshot(FLYING)))

    safety_layer.request(Hover())
    safety_layer.request(Land())
    safety_layer.send()

    assert drone.command_log == ["land"]
    assert len(warnings_in(caplog)) == 1
    assert "Land() replaces Hover()" in warnings_in(caplog)[0]


def test_replacements_warn_once_per_streak_and_every_one_is_logged_at_debug(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG, logger=SAFETY_LOGGER)
    safety_layer = SafetyLayer(CallNotingDrone())

    def tick(replacements: int) -> None:
        safety_layer.pre_check(tick_context(snapshot(FLYING)))
        safety_layer.request(Hover())
        for _ in range(replacements):
            safety_layer.request(Hover())
        safety_layer.send()

    tick(replacements=2)  # a streak starts: one warning
    tick(replacements=1)  # the streak goes on
    tick(replacements=0)  # the streak ends
    tick(replacements=1)  # a new streak: a new warning

    debug_lines = [r for r in caplog.records if r.levelno == logging.DEBUG]
    assert len(warnings_in(caplog)) == 2
    assert len([r for r in debug_lines if "replaces" in r.getMessage()]) == 4


# --- The buzzer slot (ADR-0053) -----------------------------------------------------


class BuzzerCallNotingDrone(CallNotingDrone):
    """Also notes lands and buzzer commands in one list, in the order sent, tones with their pitch."""

    def __init__(self) -> None:
        super().__init__()
        self.commands: list[str] = []

    def land(self) -> None:
        self.commands.append("land")
        super().land()

    def chirp(self) -> None:
        self.commands.append("chirp")
        super().chirp()

    def play_tone(self, pitch: float) -> None:
        self.commands.append(f"play_tone {pitch}")
        super().play_tone(pitch)

    def silence(self) -> None:
        self.commands.append("silence")
        super().silence()


@pytest.mark.parametrize(
    ("command_request", "command"),
    [(Chirp(), "chirp"), (Tone(523.25), "play_tone 523.25"), (Silence(), "silence")],
)
def test_a_buzzer_request_is_sent_at_the_end_of_the_tick(command_request: CommandRequest, command: str) -> None:
    drone = BuzzerCallNotingDrone()
    safety_layer = SafetyLayer(drone)
    safety_layer.pre_check(tick_context(snapshot(FLYING)))

    assert safety_layer.request(command_request).is_approved
    assert drone.commands == []
    safety_layer.send()

    assert drone.commands == [command]


def test_a_movement_and_a_buzzer_request_in_one_tick_are_both_sent_movement_first(
    caplog: pytest.LogCaptureFixture,
) -> None:
    drone = BuzzerCallNotingDrone()
    safety_layer = SafetyLayer(drone)
    safety_layer.pre_check(tick_context(snapshot(FLYING)))

    safety_layer.request(Chirp())
    safety_layer.request(Land())
    safety_layer.send()

    assert drone.commands == ["land", "chirp"]
    assert warnings_in(caplog) == []


def test_a_later_buzzer_request_in_the_same_tick_replaces_the_earlier_with_a_warning(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG, logger=SAFETY_LOGGER)
    drone = BuzzerCallNotingDrone()
    safety_layer = SafetyLayer(drone)
    safety_layer.pre_check(tick_context(snapshot(ON_THE_FLOOR)))

    safety_layer.request(Tone(440.0))
    safety_layer.request(Silence())
    safety_layer.send()

    assert drone.commands == ["silence"]
    assert len(warnings_in(caplog)) == 1
    assert "Two buzzer requests in one tick: Silence() replaces Tone(pitch=440.0)" in warnings_in(caplog)[0]


def test_each_slot_has_its_own_replacement_streak(caplog: pytest.LogCaptureFixture) -> None:
    """A movement streak going on doesn't hide the start of a buzzer streak."""
    safety_layer = SafetyLayer(BuzzerCallNotingDrone())

    safety_layer.pre_check(tick_context(snapshot(FLYING)))
    safety_layer.request(Hover())
    safety_layer.request(Hover())  # a movement streak starts
    safety_layer.send()
    safety_layer.pre_check(tick_context(snapshot(FLYING)))
    safety_layer.request(Hover())
    safety_layer.request(Hover())  # the movement streak goes on
    safety_layer.request(Chirp())
    safety_layer.request(Chirp())  # a buzzer streak starts
    safety_layer.send()

    assert [message.split(":")[0] for message in warnings_in(caplog)] == [
        "Two movement requests in one tick",
        "Two buzzer requests in one tick",
    ]


def test_after_the_failsafe_buzzer_requests_are_refused_too() -> None:
    drone = BuzzerCallNotingDrone()
    safety_layer = SafetyLayer(drone)
    safety_layer.pre_check(tick_context(snapshot(FLYING, position_age=1.0)))
    safety_layer.send()

    safety_layer.pre_check(tick_context(snapshot(FLYING)))
    verdict = safety_layer.request(Chirp())
    safety_layer.send()

    assert verdict.message == "the flight is over: the safety pre-check failed"
    assert drone.commands == ["land"]


# --- The failsafe ------------------------------------------------------------------


def test_a_failed_pre_check_lands_a_flying_drone_and_skips_behaviors(
    caplog: pytest.LogCaptureFixture,
) -> None:
    drone = CallNotingDrone()
    safety_layer = SafetyLayer(drone)

    behaviors_may_run = safety_layer.pre_check(tick_context(snapshot(FLYING, battery_voltage=3.1)))
    safety_layer.send()

    assert not behaviors_may_run
    assert drone.command_log == ["land"]
    assert safety_layer.has_pre_check_failed
    assert safety_layer.flight_end_reason is FlightEndReason.PRE_CHECK_FAILED
    assert warnings_in(caplog) == ["Safety pre-check failed: battery at 3.10 V (land below 3.20 V). Landing."]


def test_the_failsafe_lands_on_a_stale_drone_status_that_says_flying() -> None:
    drone = CallNotingDrone()
    safety_layer = SafetyLayer(drone)

    safety_layer.pre_check(tick_context(snapshot(FLYING, status_age=1.0)))
    safety_layer.send()

    assert drone.command_log == ["land"]


@pytest.mark.parametrize("status", [ON_THE_FLOOR, ARMED, FLYING], ids=["on the floor", "armed", "flying"])
def test_the_failsafe_always_lands_and_leaves_whether_the_drone_is_possibly_flying_to_the_adapter(
    status: DroneStatus, caplog: pytest.LogCaptureFixture
) -> None:
    """The status lags a take-off by about a second, so it can't gate the landing (ADR-0039)."""
    drone = CallNotingDrone()
    safety_layer = SafetyLayer(drone)

    safety_layer.pre_check(tick_context(snapshot(status, position_age=1.0)))
    safety_layer.send()

    assert drone.command_log == ["land"]
    assert safety_layer.has_pre_check_failed
    assert warnings_in(caplog) == [
        "Safety pre-check failed: position estimate is 1.00 s old (stale after 0.25 s). Landing."
    ]


def test_the_failsafe_lands_without_any_drone_status() -> None:
    drone = CallNotingDrone()
    safety_layer = SafetyLayer(drone)

    safety_layer.pre_check(tick_context(replace(snapshot(FLYING), drone_status=None)))
    safety_layer.send()

    assert drone.command_log == ["land"]


def test_after_the_failsafe_the_flight_never_resumes() -> None:
    drone = CallNotingDrone()
    safety_layer = SafetyLayer(drone)
    safety_layer.pre_check(tick_context(snapshot(FLYING, position_age=1.0)))
    safety_layer.send()

    behaviors_may_run = safety_layer.pre_check(tick_context(snapshot(FLYING)))  # fresh again
    verdict = safety_layer.request(Hover())
    safety_layer.send()

    assert not behaviors_may_run
    assert verdict.message == "the flight is over: the safety pre-check failed"
    assert drone.command_log == ["land"]  # the failsafe's landing, sent once


# --- The flight end (ADR-0083) -------------------------------------------------------

TICK_STEP_FLIGHT_END_REASONS = [FlightEndReason.STOP_REQUEST, FlightEndReason.BEHAVIOR_DONE_IN_FLIGHT]
"""The flight end reasons the tick step sets."""


@pytest.mark.parametrize("flight_end_reason", TICK_STEP_FLIGHT_END_REASONS)
def test_a_flight_end_lands_once_skips_behaviors_and_refuses_every_later_request(
    flight_end_reason: FlightEndReason,
) -> None:
    drone = CallNotingDrone()
    safety_layer = SafetyLayer(drone)

    safety_layer.end_flight(flight_end_reason)
    behaviors_may_run = safety_layer.pre_check(tick_context(snapshot(FLYING)))
    verdict = safety_layer.request(Hover())
    safety_layer.send()
    safety_layer.pre_check(tick_context(snapshot(FLYING)))
    safety_layer.send()

    assert not behaviors_may_run
    assert verdict.message == f"the flight is over: {flight_end_reason.value}"
    assert drone.command_log == ["land"]
    assert safety_layer.flight_end_reason is flight_end_reason


def test_after_a_stop_request_the_pre_check_never_fails_so_it_cant_count_as_the_failsafe() -> None:
    # The failsafe program's pass needs a failed pre-check (ADR-0041).
    safety_layer = SafetyLayer(CallNotingDrone())

    safety_layer.end_flight(FlightEndReason.STOP_REQUEST)
    safety_layer.pre_check(tick_context(snapshot(FLYING, battery_voltage=3.1, previous_battery_voltage=3.1)))

    assert not safety_layer.has_pre_check_failed
    assert safety_layer.flight_end_reason is FlightEndReason.STOP_REQUEST


@pytest.mark.parametrize("flight_end_reason", TICK_STEP_FLIGHT_END_REASONS)
def test_the_first_flight_end_stays(flight_end_reason: FlightEndReason) -> None:
    drone = CallNotingDrone()
    safety_layer = SafetyLayer(drone)
    safety_layer.pre_check(tick_context(snapshot(FLYING, position_age=1.0)))

    safety_layer.end_flight(flight_end_reason)
    safety_layer.send()

    assert safety_layer.flight_end_reason is FlightEndReason.PRE_CHECK_FAILED
    assert drone.command_log == ["land"]


def test_only_the_pre_check_sets_the_flight_end_for_a_failed_pre_check() -> None:
    safety_layer = SafetyLayer(CallNotingDrone())

    with pytest.raises(ValueError, match="Only the safety pre-check"):
        safety_layer.end_flight(FlightEndReason.PRE_CHECK_FAILED)

    assert safety_layer.flight_end_reason is None


@pytest.mark.parametrize(
    ("flight_end_reason", "level"),
    [(FlightEndReason.STOP_REQUEST, logging.INFO), (FlightEndReason.BEHAVIOR_DONE_IN_FLIGHT, logging.WARNING)],
)
def test_a_flight_end_is_logged_with_its_reason(
    flight_end_reason: FlightEndReason, level: int, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger=SAFETY_LOGGER)

    SafetyLayer(CallNotingDrone()).end_flight(flight_end_reason)

    assert [(record.levelno, record.getMessage()) for record in caplog.records] == [
        (level, f"The flight is over: {flight_end_reason.value}. Landing.")
    ]


# --- Sending an estimate reset (ADR-0054) ----------------------------------------------


def test_an_approved_estimate_reset_is_sent_after_the_slots_commands_and_takes_no_slot() -> None:
    drone = CallNotingDrone()
    drone.connect()
    drone.update_take_off_and_landing(drone.take_snapshot(0.0))  # connect() dropped the snapshot (ADR-0104)
    safety_layer = SafetyLayer(drone)
    safety_layer.pre_check(tick_context(snapshot(ON_THE_FLOOR)))

    safety_layer.request(ResetEstimate())
    safety_layer.request(Arm())
    safety_layer.request(Chirp())
    safety_layer.send()

    assert drone.command_log[-3:] == ["arm", "chirp", "reset_estimate"]


def test_a_refused_estimate_reset_is_not_sent() -> None:
    drone = CallNotingDrone()
    safety_layer = SafetyLayer(drone)
    safety_layer.pre_check(tick_context(snapshot(FLYING)))

    assert not safety_layer.request(ResetEstimate()).is_approved
    safety_layer.send()

    assert "reset_estimate" not in drone.command_log


def test_an_estimate_reset_is_sent_once_per_approval() -> None:
    drone = CallNotingDrone()
    safety_layer = SafetyLayer(drone)
    safety_layer.pre_check(tick_context(snapshot(ON_THE_FLOOR)))
    safety_layer.request(ResetEstimate())
    safety_layer.send()
    safety_layer.pre_check(tick_context(snapshot(ON_THE_FLOOR)))
    safety_layer.send()

    assert drone.command_log.count("reset_estimate") == 1


# --- This tick's events, for its recording (ADR-0088) ----------------------------------

NO_EVENTS = SafetyEvents(pre_check_failures=(), replaced_requests=())


def test_a_tick_with_a_passing_pre_check_and_one_request_per_slot_has_no_events() -> None:
    safety_layer = SafetyLayer(CallNotingDrone())

    safety_layer.pre_check(tick_context(snapshot(FLYING)))
    safety_layer.request(Hover())
    safety_layer.request(Chirp())
    safety_layer.send()

    assert safety_layer.events_this_tick == NO_EVENTS


def test_a_failed_pre_checks_messages_are_events_on_its_tick_only() -> None:
    """After the flight end the pre-check doesn't run, so it has no messages either."""
    safety_layer = SafetyLayer(CallNotingDrone())

    safety_layer.pre_check(tick_context(snapshot(FLYING, position_age=1.0, battery_voltage=3.1)))
    failing_tick = safety_layer.events_this_tick
    safety_layer.send()
    safety_layer.pre_check(tick_context(snapshot(FLYING, battery_voltage=3.1)))

    assert failing_tick == SafetyEvents(
        pre_check_failures=(
            "position estimate is 1.00 s old (stale after 0.25 s)",
            "battery at 3.10 V (land below 3.20 V)",
        ),
        replaced_requests=(),
    )
    assert safety_layer.events_this_tick == NO_EVENTS


def test_each_replaced_request_is_an_event_with_its_command_slot() -> None:
    safety_layer = SafetyLayer(CallNotingDrone())

    safety_layer.pre_check(tick_context(snapshot(FLYING)))
    for command_request in [Hover(), Chirp(), Land(), Silence()]:
        safety_layer.request(command_request)

    assert safety_layer.events_this_tick.replaced_requests == (
        ReplacedRequest("movement", Hover(), Land()),
        ReplacedRequest("buzzer", Chirp(), Silence()),
    )


def test_the_landing_for_a_behavior_done_in_flight_replaces_its_request_that_tick() -> None:
    """The flight end's Land takes the movement slot at once (ADR-0083)."""
    safety_layer = SafetyLayer(CallNotingDrone())

    safety_layer.pre_check(tick_context(snapshot(FLYING)))
    safety_layer.request(Hover())
    safety_layer.end_flight(FlightEndReason.BEHAVIOR_DONE_IN_FLIGHT)

    assert safety_layer.events_this_tick.replaced_requests == (ReplacedRequest("movement", Hover(), Land()),)


def test_this_ticks_events_are_still_there_after_the_send_and_start_empty_at_the_next_pre_check() -> None:
    safety_layer = SafetyLayer(CallNotingDrone())
    safety_layer.pre_check(tick_context(snapshot(FLYING)))
    safety_layer.request(Hover())
    safety_layer.request(Land())

    safety_layer.send()
    after_the_send = safety_layer.events_this_tick
    safety_layer.pre_check(tick_context(snapshot(FLYING)))

    assert after_the_send.replaced_requests == (ReplacedRequest("movement", Hover(), Land()),)
    assert safety_layer.events_this_tick == NO_EVENTS
