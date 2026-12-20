"""The safety layer (ADR-0030): pre-check, judging, sending."""

import logging
import math
from collections.abc import Callable
from dataclasses import replace

import pytest
from tests.default_tuning import READING_LIMITS, SAFETY_TUNING, MockAdapterWithDefaults, safety_layer_with_defaults

from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.safety.requests import (
    Arm,
    Chirp,
    CommandRequest,
    Hover,
    Land,
    MoveTo,
    ResetEstimate,
    SetVelocity,
    Silence,
    TakeOff,
    Tone,
    Verdict,
)
from crazyflie_behavior.safety.safety_layer import (
    FlightEndReason,
    ReplacedRequest,
    SafetyEvents,
    compute_in_flight_velocity_uncertainty_limit,
    get_safety_pre_check_failures,
    judge,
)
from crazyflie_behavior.snapshot import (
    DroneStatus,
    RangeReading,
    RangeReadings,
    Snapshot,
    Stamped,
)
from crazyflie_behavior.timing.clock import SimClock

SAFETY_LOGGER = "crazyflie_behavior.safety.safety_layer"
NOW = 10.0
"""The tick's time in every hand-built snapshot."""

ON_THE_FLOOR = DroneStatus(
    is_armed=False, is_flying=False, is_crashed=False, is_tumbled=False, can_arm=True, is_locked=False
)
ARMED = replace(ON_THE_FLOOR, is_armed=True)
FLYING = replace(ARMED, is_flying=True)


def stamped[T](value: T, age: float) -> Stamped[T]:
    return Stamped(value, arrival_time=NOW - age, drone_time=None)


def snapshot(
    status: DroneStatus = ON_THE_FLOOR,
    *,
    position_age: float = 0.0,
    status_age: float = 0.0,
    down_age: float = 0.0,
    battery_voltage: float = 4.0,
    battery_age: float = 0.0,
    previous_battery_voltage: float | None = None,
    velocity_uncertainty: float = 0.01,
    velocity_uncertainty_age: float = 0.0,
    is_in_initial_climb: bool = False,
    may_be_flying: bool | None = None,
) -> Snapshot:
    """A hand-built snapshot: everything fresh and the battery charged, unless asked otherwise.

    The previous battery reading, if any, arrived a second before the latest.

    `may_be_flying` follows the status unless set.
    """
    height = 0.5 if status.is_flying else 0.0
    return Snapshot(
        time=NOW,
        dt=0.05,
        position_estimate=stamped(Vector3(0.0, 0.0, height), position_age),
        velocity_estimate=stamped(Vector3.ZERO, position_age),
        velocity_uncertainty=stamped(velocity_uncertainty, velocity_uncertainty_age),
        range_readings=RangeReadings(
            front=None,
            back=None,
            left=None,
            right=None,
            up=None,
            down=stamped(RangeReading.at_distance(height), down_age),
        ),
        battery_voltage=stamped(battery_voltage, battery_age),
        previous_battery_voltage=(
            None if previous_battery_voltage is None else stamped(previous_battery_voltage, battery_age + 1.0)
        ),
        drone_status=stamped(status, status_age),
        is_in_initial_climb=is_in_initial_climb,
        may_be_flying=status.is_flying if may_be_flying is None else may_be_flying,
    )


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


# --- The safety pre-check ---------------------------------------------------------


def test_a_fresh_snapshot_with_a_charged_battery_passes() -> None:
    assert get_safety_pre_check_failures(snapshot(FLYING), SAFETY_TUNING, READING_LIMITS) == []


SNAPSHOT_WITH_AGE: dict[str, Callable[[float], Snapshot]] = {
    "position estimate": lambda age: snapshot(position_age=age),
    "drone status": lambda age: snapshot(status_age=age),
    "down range": lambda age: snapshot(down_age=age),
    "battery voltage": lambda age: snapshot(battery_age=age),
}
"""A snapshot where only the named value is `age` seconds old."""


@pytest.mark.parametrize(
    ("name", "limit"),
    [
        ("position estimate", READING_LIMITS.stale_after),
        ("drone status", READING_LIMITS.stale_after),
        ("down range", READING_LIMITS.stale_after),
        ("battery voltage", SAFETY_TUNING.battery_stale_after),
    ],
)
def test_a_value_is_fresh_at_its_limit_and_stale_past_it(name: str, limit: float) -> None:
    snapshot_with_age = SNAPSHOT_WITH_AGE[name]

    failures = get_safety_pre_check_failures(snapshot_with_age(limit + 0.01), SAFETY_TUNING, READING_LIMITS)

    assert get_safety_pre_check_failures(snapshot_with_age(limit), SAFETY_TUNING, READING_LIMITS) == []
    assert len(failures) == 1
    assert failures[0].startswith(f"{name} is ")


@pytest.mark.parametrize("missing", ["position_estimate", "drone_status", "battery_voltage", "down_range"])
def test_a_value_that_has_not_arrived_fails(missing: str) -> None:
    fresh = snapshot()
    if missing == "down_range":
        incomplete = replace(fresh, range_readings=replace(fresh.range_readings, down=None))
    else:
        incomplete = replace(fresh, **{missing: None})

    assert get_safety_pre_check_failures(incomplete, SAFETY_TUNING, READING_LIMITS) == [
        f"no {missing.replace('_', ' ')} yet"
    ]


def test_a_failure_says_what_and_by_how_much() -> None:
    assert get_safety_pre_check_failures(snapshot(position_age=0.5), SAFETY_TUNING, READING_LIMITS) == [
        "position estimate is 0.50 s old (stale after 0.25 s)"
    ]


def test_a_value_that_arrived_just_after_the_tick_time_is_fresh() -> None:
    assert get_safety_pre_check_failures(snapshot(position_age=-0.01), SAFETY_TUNING, READING_LIMITS) == []


def test_a_battery_below_the_landing_voltage_fails() -> None:
    assert (
        get_safety_pre_check_failures(
            snapshot(battery_voltage=SAFETY_TUNING.low_battery_voltage), SAFETY_TUNING, READING_LIMITS
        )
        == []
    )
    assert get_safety_pre_check_failures(
        snapshot(battery_voltage=SAFETY_TUNING.low_battery_voltage - 0.01), SAFETY_TUNING, READING_LIMITS
    ) == ["battery at 3.19 V (land below 3.20 V)"]


# A low reading needs a low one before it (ADR-0069). The one-reading test above has no previous reading.


def test_two_battery_readings_in_a_row_below_the_low_battery_limit_fail() -> None:
    low_voltage = SAFETY_TUNING.low_battery_voltage - 0.01

    assert get_safety_pre_check_failures(
        snapshot(battery_voltage=low_voltage, previous_battery_voltage=low_voltage), SAFETY_TUNING, READING_LIMITS
    ) == ["battery at 3.19 V (land below 3.20 V)"]


def test_one_low_battery_reading_after_one_at_the_limit_passes() -> None:
    low_voltage = SAFETY_TUNING.low_battery_voltage - 0.01

    assert (
        get_safety_pre_check_failures(
            snapshot(battery_voltage=low_voltage, previous_battery_voltage=SAFETY_TUNING.low_battery_voltage),
            SAFETY_TUNING,
            READING_LIMITS,
        )
        == []
    )


def test_a_battery_reading_at_the_limit_after_a_low_one_passes() -> None:
    previous_low = SAFETY_TUNING.low_battery_voltage - 0.01

    assert (
        get_safety_pre_check_failures(
            snapshot(battery_voltage=SAFETY_TUNING.low_battery_voltage, previous_battery_voltage=previous_low),
            SAFETY_TUNING,
            READING_LIMITS,
        )
        == []
    )


@pytest.mark.parametrize("previous", [math.nan, math.inf])
def test_a_previous_battery_reading_that_isnt_finite_counts_as_low(previous: float) -> None:
    low_voltage = SAFETY_TUNING.low_battery_voltage - 0.01

    assert get_safety_pre_check_failures(
        snapshot(battery_voltage=low_voltage, previous_battery_voltage=previous), SAFETY_TUNING, READING_LIMITS
    ) == ["battery at 3.19 V (land below 3.20 V)"]
    assert (
        get_safety_pre_check_failures(
            snapshot(battery_voltage=SAFETY_TUNING.low_battery_voltage, previous_battery_voltage=previous),
            SAFETY_TUNING,
            READING_LIMITS,
        )
        == []
    )


@pytest.mark.parametrize("voltage", [math.nan, math.inf])
def test_a_battery_voltage_that_isnt_finite_fails(voltage: float) -> None:
    assert get_safety_pre_check_failures(snapshot(battery_voltage=voltage), SAFETY_TUNING, READING_LIMITS) == [
        f"battery voltage isn't finite: {voltage} V"
    ]


@pytest.mark.parametrize(
    "position",
    [Vector3(math.nan, 0.0, 0.5), Vector3(0.0, math.inf, 0.5), Vector3(0.0, 0.0, -math.inf)],
)
def test_a_position_estimate_that_isnt_finite_fails(position: Vector3) -> None:
    fresh = snapshot(FLYING)
    broken = replace(fresh, position_estimate=stamped(position, 0.0))

    failures = get_safety_pre_check_failures(broken, SAFETY_TUNING, READING_LIMITS)

    assert len(failures) == 1
    assert failures[0].startswith("position estimate isn't finite: (")


def test_a_crashed_drone_fails() -> None:
    assert get_safety_pre_check_failures(snapshot(replace(FLYING, is_crashed=True)), SAFETY_TUNING, READING_LIMITS) == [
        "the drone reports a crash"
    ]


def test_a_tumbled_drone_fails() -> None:
    assert get_safety_pre_check_failures(snapshot(replace(FLYING, is_tumbled=True)), SAFETY_TUNING, READING_LIMITS) == [
        "the drone reports it has tumbled"
    ]


def test_every_failure_is_reported_not_just_the_first() -> None:
    failures = get_safety_pre_check_failures(
        snapshot(position_age=1.0, battery_voltage=3.0), SAFETY_TUNING, READING_LIMITS
    )

    assert len(failures) == 2


# --- Judging command requests ------------------------------------------------------


def test_arming_is_approved_on_the_floor_only() -> None:
    assert judge(Arm(), snapshot(ON_THE_FLOOR), SAFETY_TUNING, READING_LIMITS).is_approved
    assert not judge(Arm(), snapshot(FLYING), SAFETY_TUNING, READING_LIMITS).is_approved


def test_taking_off_needs_an_armed_drone_on_the_floor() -> None:
    assert judge(TakeOff(0.5), snapshot(ARMED), SAFETY_TUNING, READING_LIMITS).is_approved
    assert judge(TakeOff(0.5), snapshot(ON_THE_FLOOR), SAFETY_TUNING, READING_LIMITS).reason == "the drone isn't armed"
    assert judge(TakeOff(0.5), snapshot(FLYING), SAFETY_TUNING, READING_LIMITS).reason == "the drone is already flying"


def test_a_take_off_is_approved_at_the_take_off_voltage_and_refused_below_it() -> None:
    assert judge(
        TakeOff(0.5),
        snapshot(ARMED, battery_voltage=SAFETY_TUNING.take_off_battery_voltage),
        SAFETY_TUNING,
        READING_LIMITS,
    ).is_approved
    assert judge(
        TakeOff(0.5),
        snapshot(ARMED, battery_voltage=SAFETY_TUNING.take_off_battery_voltage - 0.01),
        SAFETY_TUNING,
        READING_LIMITS,
    ).reason == ("battery at 3.61 V (take off from 3.62 V)")


def test_a_take_off_is_judged_on_the_latest_battery_reading_alone() -> None:
    voltage_below_take_off = SAFETY_TUNING.take_off_battery_voltage - 0.01
    after_a_low_one = snapshot(
        ARMED, battery_voltage=SAFETY_TUNING.take_off_battery_voltage, previous_battery_voltage=voltage_below_take_off
    )
    after_a_high_one = snapshot(
        ARMED, battery_voltage=voltage_below_take_off, previous_battery_voltage=SAFETY_TUNING.take_off_battery_voltage
    )

    assert judge(TakeOff(0.5), after_a_low_one, SAFETY_TUNING, READING_LIMITS).is_approved
    assert (
        judge(TakeOff(0.5), after_a_high_one, SAFETY_TUNING, READING_LIMITS).reason
        == "battery at 3.61 V (take off from 3.62 V)"
    )


def test_a_take_off_is_refused_without_a_battery_voltage() -> None:
    no_battery = replace(snapshot(ARMED), battery_voltage=None)

    assert judge(TakeOff(0.5), no_battery, SAFETY_TUNING, READING_LIMITS).reason == "no battery voltage yet"


@pytest.mark.parametrize("voltage", [math.nan, math.inf])
def test_a_take_off_is_refused_on_a_battery_voltage_that_isnt_finite(voltage: float) -> None:
    assert judge(TakeOff(0.5), snapshot(ARMED, battery_voltage=voltage), SAFETY_TUNING, READING_LIMITS).reason == (
        f"battery voltage isn't finite: {voltage} V"
    )


@pytest.mark.parametrize("command_request", [Arm(), Hover(), Land()])
def test_only_a_take_off_is_judged_on_the_battery_voltage(command_request: CommandRequest) -> None:
    """A landing must never wait for a charged battery."""
    status = ON_THE_FLOOR if isinstance(command_request, Arm) else FLYING

    assert judge(
        command_request,
        snapshot(status, battery_voltage=SAFETY_TUNING.low_battery_voltage - 0.5),
        SAFETY_TUNING,
        READING_LIMITS,
    ).is_approved


@pytest.mark.parametrize("command_request", [Hover(), Land()])
@pytest.mark.parametrize("status", [ON_THE_FLOOR, ARMED, FLYING], ids=["on the floor", "armed", "flying"])
def test_hovering_and_landing_are_approved_whatever_the_drone_status_says(
    command_request: CommandRequest, status: DroneStatus
) -> None:
    """The adapter decides whether the drone may be flying (ADR-0039): the status lags a take-off."""
    assert judge(command_request, snapshot(status), SAFETY_TUNING, READING_LIMITS).is_approved


@pytest.mark.parametrize("command_request", [SetVelocity(Vector3(0.1, 0.0, 0.0)), MoveTo(Vector3(1.0, 0.0, 0.5), 2.0)])
def test_velocity_and_fast_mode_are_refused_until_the_speed_envelope_exists(
    command_request: CommandRequest,
) -> None:
    verdict = judge(command_request, snapshot(FLYING), SAFETY_TUNING, READING_LIMITS)

    assert not verdict.is_approved
    assert "speed envelope" in verdict.reason


def test_arming_and_taking_off_are_refused_without_a_drone_status() -> None:
    no_status = replace(snapshot(FLYING), drone_status=None)

    assert judge(Arm(), no_status, SAFETY_TUNING, READING_LIMITS).reason == "no drone status yet"
    assert judge(TakeOff(0.5), no_status, SAFETY_TUNING, READING_LIMITS).reason == "no drone status yet"


@pytest.mark.parametrize("command_request", [Hover(), Land()])
def test_hovering_and_landing_are_approved_without_a_drone_status(command_request: CommandRequest) -> None:
    """Approved whatever the status, even a missing one: the adapter decides if the drone may be flying (ADR-0039)."""
    no_status = replace(snapshot(FLYING), drone_status=None)

    assert judge(command_request, no_status, SAFETY_TUNING, READING_LIMITS).is_approved


# --- Sending -----------------------------------------------------------------------


def test_an_approved_request_is_sent_at_the_end_of_the_tick() -> None:
    drone = CallNotingDrone()
    safety_layer = safety_layer_with_defaults(drone)
    safety_layer.pre_check(snapshot(ON_THE_FLOOR))

    assert safety_layer.request(Arm()).is_approved
    assert drone.command_log == []
    safety_layer.send()

    assert drone.command_log == ["arm"]


def test_a_take_off_is_sent_with_its_height() -> None:
    drone = CallNotingDrone()
    safety_layer = safety_layer_with_defaults(drone)
    safety_layer.pre_check(snapshot(ARMED))

    safety_layer.request(TakeOff(0.75))
    safety_layer.send()

    assert drone.take_off_heights == [0.75]


@pytest.mark.parametrize(("command_request", "command"), [(Hover(), "hover"), (Land(), "land")])
def test_hover_and_land_are_sent_as_themselves(command_request: CommandRequest, command: str) -> None:
    drone = CallNotingDrone()
    safety_layer = safety_layer_with_defaults(drone)
    safety_layer.pre_check(snapshot(FLYING))

    safety_layer.request(command_request)
    safety_layer.send()

    assert drone.command_log == [command]


def test_each_command_is_sent_once() -> None:
    drone = CallNotingDrone()
    safety_layer = safety_layer_with_defaults(drone)
    safety_layer.pre_check(snapshot(ON_THE_FLOOR))
    safety_layer.request(Arm())
    safety_layer.send()

    safety_layer.pre_check(snapshot(ARMED))
    safety_layer.send()

    assert drone.command_log == ["arm"]


def test_a_refused_request_sends_nothing() -> None:
    drone = CallNotingDrone()
    safety_layer = safety_layer_with_defaults(drone)
    safety_layer.pre_check(snapshot(ON_THE_FLOOR))

    assert not safety_layer.request(TakeOff(0.5)).is_approved  # not armed
    safety_layer.send()

    assert drone.command_log == []


def test_a_request_before_any_pre_check_is_refused() -> None:
    assert not safety_layer_with_defaults(CallNotingDrone()).request(Arm()).is_approved


# --- The movement slot -----------------------------------------------------------


def test_a_later_request_in_the_same_tick_replaces_the_earlier_with_a_warning(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG, logger=SAFETY_LOGGER)
    drone = CallNotingDrone()
    safety_layer = safety_layer_with_defaults(drone)
    safety_layer.pre_check(snapshot(FLYING))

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
    safety_layer = safety_layer_with_defaults(CallNotingDrone())

    def tick(replacements: int) -> None:
        safety_layer.pre_check(snapshot(FLYING))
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

BUZZER_REQUESTS: list[CommandRequest] = [Chirp(), Tone(440.0), Silence()]


@pytest.mark.parametrize("command_request", BUZZER_REQUESTS)
@pytest.mark.parametrize("status", [ON_THE_FLOOR, ARMED, FLYING], ids=["on the floor", "armed", "flying"])
def test_buzzer_requests_are_approved_whatever_the_drone_status_says(
    command_request: CommandRequest, status: DroneStatus
) -> None:
    """Nothing in the buzzer path moves the drone."""
    assert judge(command_request, snapshot(status), SAFETY_TUNING, READING_LIMITS).is_approved


@pytest.mark.parametrize("command_request", BUZZER_REQUESTS)
def test_buzzer_requests_are_approved_without_a_drone_status_or_a_charged_battery(
    command_request: CommandRequest,
) -> None:
    low_battery_and_no_status = replace(
        snapshot(battery_voltage=SAFETY_TUNING.low_battery_voltage - 0.5), drone_status=None
    )

    assert judge(command_request, low_battery_and_no_status, SAFETY_TUNING, READING_LIMITS).is_approved


class BuzzerCallNotingDrone(CallNotingDrone):
    """Also notes every command in one list, buzzer commands with their pitch."""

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
    safety_layer = safety_layer_with_defaults(drone)
    safety_layer.pre_check(snapshot(FLYING))

    assert safety_layer.request(command_request).is_approved
    assert drone.commands == []
    safety_layer.send()

    assert drone.commands == [command]


def test_a_movement_and_a_buzzer_request_in_one_tick_are_both_sent_movement_first(
    caplog: pytest.LogCaptureFixture,
) -> None:
    drone = BuzzerCallNotingDrone()
    safety_layer = safety_layer_with_defaults(drone)
    safety_layer.pre_check(snapshot(FLYING))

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
    safety_layer = safety_layer_with_defaults(drone)
    safety_layer.pre_check(snapshot(ON_THE_FLOOR))

    safety_layer.request(Tone(440.0))
    safety_layer.request(Silence())
    safety_layer.send()

    assert drone.commands == ["silence"]
    assert len(warnings_in(caplog)) == 1
    assert "Two buzzer requests in one tick: Silence() replaces Tone(pitch=440.0)" in warnings_in(caplog)[0]


def test_each_slot_has_its_own_replacement_streak(caplog: pytest.LogCaptureFixture) -> None:
    """A movement streak going on doesn't hide the start of a buzzer streak."""
    safety_layer = safety_layer_with_defaults(BuzzerCallNotingDrone())

    safety_layer.pre_check(snapshot(FLYING))
    safety_layer.request(Hover())
    safety_layer.request(Hover())  # a movement streak starts
    safety_layer.send()
    safety_layer.pre_check(snapshot(FLYING))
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
    safety_layer = safety_layer_with_defaults(drone)
    safety_layer.pre_check(snapshot(FLYING, position_age=1.0))
    safety_layer.send()

    safety_layer.pre_check(snapshot(FLYING))
    verdict = safety_layer.request(Chirp())
    safety_layer.send()

    assert verdict.reason == "the flight is over: the safety pre-check failed"
    assert drone.commands == ["land"]


# --- The failsafe ------------------------------------------------------------------


def test_a_failed_pre_check_lands_a_flying_drone_and_skips_behaviors(
    caplog: pytest.LogCaptureFixture,
) -> None:
    drone = CallNotingDrone()
    safety_layer = safety_layer_with_defaults(drone)

    behaviors_may_run = safety_layer.pre_check(snapshot(FLYING, battery_voltage=3.1))
    safety_layer.send()

    assert not behaviors_may_run
    assert drone.command_log == ["land"]
    assert safety_layer.pre_check_has_failed
    assert safety_layer.flight_end_reason is FlightEndReason.PRE_CHECK_FAILED
    assert warnings_in(caplog) == ["Safety pre-check failed: battery at 3.10 V (land below 3.20 V). Landing."]


def test_the_failsafe_lands_on_a_stale_drone_status_that_says_flying() -> None:
    drone = CallNotingDrone()
    safety_layer = safety_layer_with_defaults(drone)

    safety_layer.pre_check(snapshot(FLYING, status_age=1.0))
    safety_layer.send()

    assert drone.command_log == ["land"]


@pytest.mark.parametrize("status", [ON_THE_FLOOR, ARMED, FLYING], ids=["on the floor", "armed", "flying"])
def test_the_failsafe_always_lands_and_leaves_whether_the_drone_may_be_flying_to_the_adapter(
    status: DroneStatus, caplog: pytest.LogCaptureFixture
) -> None:
    """The status lags a take-off by about a second, so it can't gate the landing (ADR-0039)."""
    drone = CallNotingDrone()
    safety_layer = safety_layer_with_defaults(drone)

    safety_layer.pre_check(snapshot(status, position_age=1.0))
    safety_layer.send()

    assert drone.command_log == ["land"]
    assert safety_layer.pre_check_has_failed
    assert warnings_in(caplog) == [
        "Safety pre-check failed: position estimate is 1.00 s old (stale after 0.25 s). Landing."
    ]


def test_the_failsafe_lands_without_any_drone_status() -> None:
    drone = CallNotingDrone()
    safety_layer = safety_layer_with_defaults(drone)

    safety_layer.pre_check(replace(snapshot(FLYING), drone_status=None))
    safety_layer.send()

    assert drone.command_log == ["land"]


def test_after_the_failsafe_the_flight_never_resumes() -> None:
    drone = CallNotingDrone()
    safety_layer = safety_layer_with_defaults(drone)
    safety_layer.pre_check(snapshot(FLYING, position_age=1.0))
    safety_layer.send()

    behaviors_may_run = safety_layer.pre_check(snapshot(FLYING))  # fresh again
    verdict = safety_layer.request(Hover())
    safety_layer.send()

    assert not behaviors_may_run
    assert verdict.reason == "the flight is over: the safety pre-check failed"
    assert drone.command_log == ["land"]  # the failsafe's landing, sent once


# --- The flight end (ADR-0083) -------------------------------------------------------

TICK_STEP_FLIGHT_END_REASONS = [FlightEndReason.STOP_REQUEST, FlightEndReason.BEHAVIOR_DONE_IN_FLIGHT]
"""The flight end reasons the tick step sets."""


@pytest.mark.parametrize("flight_end_reason", TICK_STEP_FLIGHT_END_REASONS)
def test_a_flight_end_lands_once_skips_behaviors_and_refuses_every_later_request(
    flight_end_reason: FlightEndReason,
) -> None:
    drone = CallNotingDrone()
    safety_layer = safety_layer_with_defaults(drone)

    safety_layer.end_flight(flight_end_reason)
    behaviors_may_run = safety_layer.pre_check(snapshot(FLYING))
    verdict = safety_layer.request(Hover())
    safety_layer.send()
    safety_layer.pre_check(snapshot(FLYING))
    safety_layer.send()

    assert not behaviors_may_run
    assert verdict.reason == f"the flight is over: {flight_end_reason.value}"
    assert drone.command_log == ["land"]
    assert safety_layer.flight_end_reason is flight_end_reason


def test_after_a_stop_request_the_pre_check_never_fails_so_it_cant_count_as_the_failsafe() -> None:
    # The failsafe program's pass needs a failed pre-check (ADR-0041).
    safety_layer = safety_layer_with_defaults(CallNotingDrone())

    safety_layer.end_flight(FlightEndReason.STOP_REQUEST)
    safety_layer.pre_check(snapshot(FLYING, battery_voltage=3.1, previous_battery_voltage=3.1))

    assert not safety_layer.pre_check_has_failed
    assert safety_layer.flight_end_reason is FlightEndReason.STOP_REQUEST


@pytest.mark.parametrize("flight_end_reason", TICK_STEP_FLIGHT_END_REASONS)
def test_the_first_flight_end_stays(flight_end_reason: FlightEndReason) -> None:
    drone = CallNotingDrone()
    safety_layer = safety_layer_with_defaults(drone)
    safety_layer.pre_check(snapshot(FLYING, position_age=1.0))

    safety_layer.end_flight(flight_end_reason)
    safety_layer.send()

    assert safety_layer.flight_end_reason is FlightEndReason.PRE_CHECK_FAILED
    assert drone.command_log == ["land"]


def test_only_the_pre_check_sets_the_flight_end_for_a_failed_pre_check() -> None:
    safety_layer = safety_layer_with_defaults(CallNotingDrone())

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

    safety_layer_with_defaults(CallNotingDrone()).end_flight(flight_end_reason)

    assert [(record.levelno, record.getMessage()) for record in caplog.records] == [
        (level, f"The flight is over: {flight_end_reason.value}. Landing.")
    ]


# --- The velocity uncertainty and the estimate reset (ADR-0054) -----------------------

NO_FLOW = READING_LIMITS.flow_velocity_uncertainty * 3
"""Meters per second: a velocity uncertainty without flow."""


def with_estimate(base: Snapshot, *, position: Vector3 = Vector3.ZERO, velocity: Vector3 = Vector3.ZERO) -> Snapshot:
    assert base.position_estimate is not None
    assert base.velocity_estimate is not None
    return replace(
        base,
        position_estimate=replace(base.position_estimate, value=position),
        velocity_estimate=replace(base.velocity_estimate, value=velocity),
    )


def with_down_range(base: Snapshot, reading: RangeReading) -> Snapshot:
    down = base.range_readings.down
    assert down is not None
    return replace(base, range_readings=replace(base.range_readings, down=replace(down, value=reading)))


@pytest.mark.parametrize(
    ("height", "limit"),
    [(-0.1, 0.03), (0.0, 0.03), (0.2, 0.03), (0.3, 0.03), (0.4, 0.04), (0.5, 0.05), (1.0, 0.1), (3.0, 0.1)],
)
def test_the_in_flight_limit_is_0_03_up_to_0_3_m_then_grows_with_height_to_0_1_at_1_m(
    height: float, limit: float
) -> None:
    """ADR-0064."""
    assert compute_in_flight_velocity_uncertainty_limit(height, SAFETY_TUNING, READING_LIMITS) == pytest.approx(limit)


@pytest.mark.parametrize("height", [None, math.nan, math.inf, -math.inf])
def test_an_unknown_height_gets_the_strictest_in_flight_limit(height: float | None) -> None:
    assert compute_in_flight_velocity_uncertainty_limit(height, SAFETY_TUNING, READING_LIMITS) == 0.03


def test_in_flight_a_velocity_uncertainty_not_under_the_limit_at_its_height_fails() -> None:
    at_half_a_meter = snapshot(FLYING)  # the limit is 0.05 here
    low_down = with_estimate(snapshot(FLYING, velocity_uncertainty=0.03), position=Vector3(0.0, 0.0, 0.2))

    assert (
        get_safety_pre_check_failures(
            replace(at_half_a_meter, velocity_uncertainty=stamped(0.04, 0.0)), SAFETY_TUNING, READING_LIMITS
        )
        == []
    )
    assert (
        get_safety_pre_check_failures(
            replace(at_half_a_meter, velocity_uncertainty=stamped(0.0499, 0.0)), SAFETY_TUNING, READING_LIMITS
        )
        == []
    )
    [at_the_limit] = get_safety_pre_check_failures(
        replace(at_half_a_meter, velocity_uncertainty=stamped(0.05, 0.0)), SAFETY_TUNING, READING_LIMITS
    )
    assert at_the_limit == "velocity uncertainty 0.050 m/s in flight, must be under 0.05 at 0.50 m: no flow"
    [low_down_at_the_limit] = get_safety_pre_check_failures(low_down, SAFETY_TUNING, READING_LIMITS)
    assert low_down_at_the_limit == "velocity uncertainty 0.030 m/s in flight, must be under 0.03 at 0.20 m: no flow"


def test_in_flight_with_a_missing_stale_or_non_finite_height_the_strictest_limit_applies() -> None:
    """Each of these fails the pre-check anyway; the message shows the limit used (ADR-0064)."""
    hovering = snapshot(FLYING, velocity_uncertainty=0.04)  # under the limit at 0.5 m
    missing = replace(hovering, position_estimate=None)
    stale_snapshot = snapshot(FLYING, velocity_uncertainty=0.04, position_age=READING_LIMITS.stale_after + 0.01)
    not_finite = with_estimate(hovering, position=Vector3(0.0, 0.0, math.nan))

    for unknown_height in (missing, stale_snapshot, not_finite):
        failures = get_safety_pre_check_failures(unknown_height, SAFETY_TUNING, READING_LIMITS)
        assert "velocity uncertainty 0.040 m/s in flight, must be under 0.03 at an unknown height: no flow" in failures
        assert len(failures) == 2  # the position estimate's own failure, too


def test_the_take_off_rule_keeps_its_flow_threshold_whatever_the_height() -> None:
    """Only the in-flight check's limit grows with height (ADR-0064): 0.04 is no flow for a take-off."""
    away_from_the_reset_point = Vector3(0.0, SAFETY_TUNING.take_off_max_distance_from_reset_point + 0.01, 0.5)
    with_flow = with_estimate(
        snapshot(ARMED, velocity_uncertainty=READING_LIMITS.flow_velocity_uncertainty * 0.99),
        position=away_from_the_reset_point,
    )
    without_flow = with_estimate(snapshot(ARMED, velocity_uncertainty=0.04), position=away_from_the_reset_point)

    assert not judge(
        TakeOff(1.0), with_flow, SAFETY_TUNING, READING_LIMITS
    ).is_approved  # with flow, the estimate is checked
    assert judge(TakeOff(1.0), without_flow, SAFETY_TUNING, READING_LIMITS).is_approved  # without, it isn't


def test_a_velocity_uncertainty_at_exactly_the_flow_threshold_is_no_flow_for_a_take_off() -> None:
    away_from_the_reset_point = Vector3(0.0, SAFETY_TUNING.take_off_max_distance_from_reset_point + 0.01, 0.0)
    at_the_threshold = with_estimate(
        snapshot(ARMED, velocity_uncertainty=READING_LIMITS.flow_velocity_uncertainty),
        position=away_from_the_reset_point,
    )

    assert judge(
        TakeOff(1.0), at_the_threshold, SAFETY_TUNING, READING_LIMITS
    ).is_approved  # no flow: the estimate isn't checked


@pytest.mark.parametrize("uncertainty", [math.nan, math.inf])
def test_in_flight_a_velocity_uncertainty_that_isnt_finite_fails(uncertainty: float) -> None:
    assert (
        get_safety_pre_check_failures(snapshot(FLYING, velocity_uncertainty=uncertainty), SAFETY_TUNING, READING_LIMITS)
        != []
    )


def test_in_flight_a_missing_or_stale_velocity_uncertainty_fails() -> None:
    missing = replace(snapshot(FLYING), velocity_uncertainty=None)
    stale_snapshot = snapshot(FLYING, velocity_uncertainty_age=READING_LIMITS.stale_after + 0.01)

    assert get_safety_pre_check_failures(missing, SAFETY_TUNING, READING_LIMITS) == ["no velocity uncertainty yet"]
    assert "velocity uncertainty is" in get_safety_pre_check_failures(stale_snapshot, SAFETY_TUNING, READING_LIMITS)[0]


def test_on_the_floor_the_pre_check_ignores_the_velocity_uncertainty() -> None:
    dark_floor = snapshot(ARMED, velocity_uncertainty=NO_FLOW)

    assert get_safety_pre_check_failures(dark_floor, SAFETY_TUNING, READING_LIMITS) == []
    assert (
        get_safety_pre_check_failures(replace(dark_floor, velocity_uncertainty=None), SAFETY_TUNING, READING_LIMITS)
        == []
    )


def test_after_the_motors_stop_the_pre_check_ignores_the_velocity_uncertainty() -> None:
    # The drone status says flying for 2 s after the motors stop; "may be flying" doesn't (ADR-0060).
    landed_on_a_dark_floor = snapshot(FLYING, velocity_uncertainty=NO_FLOW, may_be_flying=False)

    assert get_safety_pre_check_failures(landed_on_a_dark_floor, SAFETY_TUNING, READING_LIMITS) == []


def test_while_the_drone_may_be_flying_the_pre_check_checks_the_velocity_uncertainty_whatever_the_status() -> None:
    assert (
        get_safety_pre_check_failures(
            snapshot(ARMED, velocity_uncertainty=NO_FLOW, may_be_flying=True), SAFETY_TUNING, READING_LIMITS
        )
        != []
    )


def test_during_the_initial_climb_the_pre_check_ignores_the_velocity_uncertainty() -> None:
    climbing_without_flow = snapshot(FLYING, velocity_uncertainty=NO_FLOW, is_in_initial_climb=True)

    assert get_safety_pre_check_failures(climbing_without_flow, SAFETY_TUNING, READING_LIMITS) == []


def test_a_take_off_is_refused_unless_the_down_range_reads_the_floor() -> None:
    above_the_floor = with_down_range(
        snapshot(ARMED), RangeReading.at_distance(READING_LIMITS.touchdown_down_range + 0.01)
    )
    no_distance = with_down_range(snapshot(ARMED), RangeReading.out_of_range())
    not_finite = with_down_range(snapshot(ARMED), RangeReading.at_distance(math.nan))
    missing = replace(snapshot(ARMED), range_readings=replace(snapshot(ARMED).range_readings, down=None))

    assert judge(
        TakeOff(1.0),
        with_down_range(snapshot(ARMED), RangeReading.at_distance(READING_LIMITS.touchdown_down_range)),
        SAFETY_TUNING,
        READING_LIMITS,
    ).is_approved
    for refused in (above_the_floor, no_distance, not_finite, missing):
        verdict = judge(TakeOff(1.0), refused, SAFETY_TUNING, READING_LIMITS)
        assert not verdict.is_approved
        assert "doesn't read the floor" in verdict.reason


def test_with_flow_a_take_off_is_refused_when_the_estimate_moves() -> None:
    moving = Vector3(
        READING_LIMITS.floor_max_speed * 0.6, READING_LIMITS.floor_max_speed * 0.8, 0.0
    )  # exactly the limit
    nearly = Vector3(READING_LIMITS.floor_max_speed * 0.9, 0.0, 0.0)

    assert judge(
        TakeOff(1.0), with_estimate(snapshot(ARMED), velocity=nearly), SAFETY_TUNING, READING_LIMITS
    ).is_approved
    verdict = judge(TakeOff(1.0), with_estimate(snapshot(ARMED), velocity=moving), SAFETY_TUNING, READING_LIMITS)
    assert not verdict.is_approved
    assert "moving" in verdict.reason


def test_with_flow_a_take_off_is_refused_away_from_the_reset_point() -> None:
    limit = SAFETY_TUNING.take_off_max_distance_from_reset_point
    at_the_limit = Vector3(limit * 0.6, -limit * 0.8, 0.02)
    past_it = Vector3(0.0, limit + 0.01, 0.0)

    assert judge(
        TakeOff(1.0), with_estimate(snapshot(ARMED), position=at_the_limit), SAFETY_TUNING, READING_LIMITS
    ).is_approved
    verdict = judge(TakeOff(1.0), with_estimate(snapshot(ARMED), position=past_it), SAFETY_TUNING, READING_LIMITS)
    assert not verdict.is_approved
    assert "reset point" in verdict.reason


def test_without_flow_a_take_off_goes_ahead_whatever_the_estimate() -> None:
    runaway = with_estimate(
        snapshot(ARMED, velocity_uncertainty=NO_FLOW), position=Vector3(-87.0, 3.0, 0.0), velocity=Vector3(1.0, 0, 0)
    )

    assert judge(TakeOff(1.0), runaway, SAFETY_TUNING, READING_LIMITS).is_approved


def test_a_take_off_is_refused_without_a_fresh_velocity_uncertainty() -> None:
    missing = replace(snapshot(ARMED), velocity_uncertainty=None)
    stale_snapshot = snapshot(ARMED, velocity_uncertainty_age=READING_LIMITS.stale_after + 0.01)
    not_a_number = snapshot(ARMED, velocity_uncertainty=math.nan)

    assert judge(TakeOff(1.0), missing, SAFETY_TUNING, READING_LIMITS) == Verdict.refused("no velocity uncertainty yet")
    assert judge(TakeOff(1.0), stale_snapshot, SAFETY_TUNING, READING_LIMITS) == Verdict.refused(
        f"velocity uncertainty is {READING_LIMITS.stale_after + 0.01:.2f} s old "
        f"(stale after {READING_LIMITS.stale_after:g} s)"
    )
    assert judge(TakeOff(1.0), not_a_number, SAFETY_TUNING, READING_LIMITS) == Verdict.refused(
        "velocity uncertainty isn't finite: nan m/s"
    )


def test_a_take_off_is_approved_on_a_velocity_uncertainty_exactly_at_its_age_limit() -> None:
    assert judge(
        TakeOff(1.0),
        snapshot(ARMED, velocity_uncertainty_age=READING_LIMITS.stale_after),
        SAFETY_TUNING,
        READING_LIMITS,
    ).is_approved


@pytest.mark.parametrize("velocity_uncertainty", [0.01, NO_FLOW], ids=["with flow", "without flow"])
def test_a_take_off_is_refused_without_a_fresh_finite_velocity_estimate(velocity_uncertainty: float) -> None:
    """A velocity estimate that isn't finite isn't written, so the last finite one can go stale
    while the position estimate stays fresh (ADR-0101)."""
    base = snapshot(ARMED, velocity_uncertainty=velocity_uncertainty)
    missing = replace(base, velocity_estimate=None)
    stale_snapshot = replace(base, velocity_estimate=stamped(Vector3.ZERO, READING_LIMITS.stale_after + 0.01))
    not_finite = with_estimate(base, velocity=Vector3(0.0, 0.0, math.inf))

    assert (
        get_safety_pre_check_failures(stale_snapshot, SAFETY_TUNING, READING_LIMITS) == []
    )  # the safety pre-check doesn't check the velocity estimate
    assert judge(TakeOff(1.0), missing, SAFETY_TUNING, READING_LIMITS) == Verdict.refused("no velocity estimate yet")
    assert judge(TakeOff(1.0), stale_snapshot, SAFETY_TUNING, READING_LIMITS) == Verdict.refused(
        f"velocity estimate is {READING_LIMITS.stale_after + 0.01:.2f} s old "
        f"(stale after {READING_LIMITS.stale_after:g} s)"
    )
    assert judge(TakeOff(1.0), not_finite, SAFETY_TUNING, READING_LIMITS) == Verdict.refused(
        "velocity estimate isn't finite: (0.00, 0.00, inf) m/s"
    )


def test_a_take_off_is_approved_on_a_velocity_estimate_exactly_at_its_age_limit() -> None:
    at_the_limit = replace(snapshot(ARMED), velocity_estimate=stamped(Vector3.ZERO, READING_LIMITS.stale_after))

    assert judge(TakeOff(1.0), at_the_limit, SAFETY_TUNING, READING_LIMITS).is_approved


def test_an_estimate_reset_is_approved_only_on_the_floor() -> None:
    assert judge(
        ResetEstimate(), snapshot(ARMED, velocity_uncertainty=NO_FLOW), SAFETY_TUNING, READING_LIMITS
    ).is_approved
    # Reading the floor, so only the drone status can refuse it.
    flying = with_down_range(snapshot(FLYING), RangeReading.at_distance(0.0))
    assert not judge(ResetEstimate(), flying, SAFETY_TUNING, READING_LIMITS).is_approved
    lifted = with_down_range(snapshot(ON_THE_FLOOR), RangeReading.at_distance(0.3))
    assert not judge(ResetEstimate(), lifted, SAFETY_TUNING, READING_LIMITS).is_approved


def test_an_approved_estimate_reset_is_sent_after_the_slots_commands_and_takes_no_slot() -> None:
    drone = CallNotingDrone()
    drone.connect()
    drone.update_take_off_and_landing(drone.take_snapshot(0.0))  # connect() dropped the snapshot (ADR-0104)
    safety_layer = safety_layer_with_defaults(drone)
    safety_layer.pre_check(snapshot(ON_THE_FLOOR))

    safety_layer.request(ResetEstimate())
    safety_layer.request(Arm())
    safety_layer.request(Chirp())
    safety_layer.send()

    assert drone.command_log[-3:] == ["arm", "chirp", "reset_estimate"]


def test_a_refused_estimate_reset_is_not_sent() -> None:
    drone = CallNotingDrone()
    safety_layer = safety_layer_with_defaults(drone)
    safety_layer.pre_check(snapshot(FLYING))

    assert not safety_layer.request(ResetEstimate()).is_approved
    safety_layer.send()

    assert "reset_estimate" not in drone.command_log


def test_an_estimate_reset_is_sent_once_per_approval() -> None:
    drone = CallNotingDrone()
    safety_layer = safety_layer_with_defaults(drone)
    safety_layer.pre_check(snapshot(ON_THE_FLOOR))
    safety_layer.request(ResetEstimate())
    safety_layer.send()
    safety_layer.pre_check(snapshot(ON_THE_FLOOR))
    safety_layer.send()

    assert drone.command_log.count("reset_estimate") == 1


# --- This tick's events, for its recording (ADR-0088) ----------------------------------

NO_EVENTS = SafetyEvents(pre_check_failures=(), replaced_requests=())


def test_a_tick_with_a_passing_pre_check_and_one_request_per_slot_has_no_events() -> None:
    safety_layer = safety_layer_with_defaults(CallNotingDrone())

    safety_layer.pre_check(snapshot(FLYING))
    safety_layer.request(Hover())
    safety_layer.request(Chirp())
    safety_layer.send()

    assert safety_layer.events_this_tick == NO_EVENTS


def test_a_failed_pre_checks_reasons_are_events_on_its_tick_only() -> None:
    """After the flight end the pre-check doesn't run, so it has no reasons either."""
    safety_layer = safety_layer_with_defaults(CallNotingDrone())

    safety_layer.pre_check(snapshot(FLYING, position_age=1.0, battery_voltage=3.1))
    failing_tick = safety_layer.events_this_tick
    safety_layer.send()
    safety_layer.pre_check(snapshot(FLYING, battery_voltage=3.1))

    assert failing_tick == SafetyEvents(
        pre_check_failures=(
            "position estimate is 1.00 s old (stale after 0.25 s)",
            "battery at 3.10 V (land below 3.20 V)",
        ),
        replaced_requests=(),
    )
    assert safety_layer.events_this_tick == NO_EVENTS


def test_each_replaced_request_is_an_event_with_its_command_slot() -> None:
    safety_layer = safety_layer_with_defaults(CallNotingDrone())

    safety_layer.pre_check(snapshot(FLYING))
    for command_request in [Hover(), Chirp(), Land(), Silence()]:
        safety_layer.request(command_request)

    assert safety_layer.events_this_tick.replaced_requests == (
        ReplacedRequest("movement", Hover(), Land()),
        ReplacedRequest("buzzer", Chirp(), Silence()),
    )


def test_the_landing_for_a_behavior_done_in_flight_replaces_its_request_that_tick() -> None:
    """The flight end's Land takes the movement slot at once (ADR-0083)."""
    safety_layer = safety_layer_with_defaults(CallNotingDrone())

    safety_layer.pre_check(snapshot(FLYING))
    safety_layer.request(Hover())
    safety_layer.end_flight(FlightEndReason.BEHAVIOR_DONE_IN_FLIGHT)

    assert safety_layer.events_this_tick.replaced_requests == (ReplacedRequest("movement", Hover(), Land()),)


def test_this_ticks_events_are_still_there_after_the_send_and_start_empty_at_the_next_pre_check() -> None:
    safety_layer = safety_layer_with_defaults(CallNotingDrone())
    safety_layer.pre_check(snapshot(FLYING))
    safety_layer.request(Hover())
    safety_layer.request(Land())

    safety_layer.send()
    after_the_send = safety_layer.events_this_tick
    safety_layer.pre_check(snapshot(FLYING))

    assert after_the_send.replaced_requests == (ReplacedRequest("movement", Hover(), Land()),)
    assert safety_layer.events_this_tick == NO_EVENTS
