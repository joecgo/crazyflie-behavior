"""What the Crazyflie adapter sends to a real drone for each command, against the shared fake cflib
(`tests/fake_cflib.py`)."""

# pyright: reportMissingTypeStubs=false

import logging
from collections.abc import Callable

import pytest
from tests.command_examples import COMMAND_EXAMPLES
from tests.default_tuning import DRONE_PROFILE, READING_LIMITS, crazyflie_adapter_with_defaults
from tests.drone.crazyflie.adapter_test_helpers import describe_call, send_state
from tests.fake_cflib import FakeCflib, StreamingSimClock
from tests.limit_test_helpers import TIME_LIMIT_STEP
from tests.type_alias_helpers import one_case_per_class_in

from crazyflie_behavior.drone.crazyflie import adapter as adapter_module
from crazyflie_behavior.drone.crazyflie.adapter import CrazyflieAdapter
from crazyflie_behavior.drone.crazyflie.conversions import make_alt_hold_packet_data
from crazyflie_behavior.drone_commands import (
    Arm,
    Chirp,
    DroneCommand,
    HighLevelDescent,
    HighLevelMove,
    LevelSetpoint,
    RelativeHighLevelMove,
    ResetEstimate,
    Silence,
    StartTakeOff,
    StopMotors,
    Tone,
    VelocitySetpoint,
)
from crazyflie_behavior.geometry import Vector3


@pytest.fixture
def clock(fake_cflib: FakeCflib) -> StreamingSimClock:
    return StreamingSimClock(fake_cflib, start=10.0)


@pytest.fixture
def adapter(clock: StreamingSimClock, fake_cflib: FakeCflib) -> CrazyflieAdapter:
    """Connected, on the floor, after its first tick's snapshot. The calls a test checks start here."""
    adapter = crazyflie_adapter_with_defaults(clock)
    adapter.connect()
    adapter.take_snapshot(0.0)
    fake_cflib.mark_calls()
    return adapter


def sent(fake_cflib: FakeCflib) -> list[str]:
    """Every cflib call since the mark, as text without the Crazyflie's name."""
    calls = fake_cflib.link.mock_calls[len(fake_cflib.link.mock_calls) - len(fake_cflib.call_names_since_mark()) :]
    return [describe_call(name.removeprefix("cf."), args, kwargs) for name, args, kwargs in calls]


def level(vertical_speed: float) -> str:
    return f"send_packet(CRTPPacket(port=7, channel=0, data={make_alt_hold_packet_data(vertical_speed).hex()}))"


RELEASE = "commander.send_notify_setpoint_stop()"

SENDS: dict[type, list[str]] = {
    Arm: ["supervisor.send_arming_request(True)"],
    StartTakeOff: [level(0.4)],
    LevelSetpoint: [level(-0.3)],
    VelocitySetpoint: ["commander.send_velocity_world_setpoint(0.1, 0.2, 0.3, 180.0)"],
    HighLevelMove: ["high_level_commander.go_to(1.0, 0.5, 0.75, 0.0, 6.0)"],
    RelativeHighLevelMove: ["high_level_commander.go_to(0.0, 0.0, -0.25, 0.0, 1.5, relative=True, linear=False)"],
    HighLevelDescent: ["high_level_commander.go_to(0.0, 0.0, -1.5, 0.0, 5.0, relative=True, linear=True)"],
    StopMotors: ["high_level_commander.stop()", RELEASE],
    ResetEstimate: ["param.set_value('kalman.resetEstimation', 1)"],
    Chirp: ["param.set_value('sound.effect', 4)"],
    Tone: ["param.set_value('sound.freq', 523)", "param.set_value('sound.effect', 12)"],
    Silence: ["param.set_value('sound.effect', 0)"],
}
"""What each of `COMMAND_EXAMPLES` sends, with no setpoint stream before it."""


@pytest.mark.parametrize("command_type", one_case_per_class_in(DroneCommand))
def test_each_command_is_sent_as_its_own_cflib_calls(
    command_type: type, adapter: CrazyflieAdapter, fake_cflib: FakeCflib
) -> None:
    adapter.send(COMMAND_EXAMPLES[command_type])

    assert sent(fake_cflib) == SENDS[command_type]


# --- Handing over from a setpoint stream (ADR-0048, ADR-0056) -------------------------


@pytest.mark.parametrize("command_type", [HighLevelMove, RelativeHighLevelMove, HighLevelDescent])
@pytest.mark.parametrize(
    ("stream", "sent_again"),
    [
        ([LevelSetpoint(0.4)], [level(0.4)]),
        ([LevelSetpoint(0.4), VelocitySetpoint(Vector3(0.2, 0.0, 0.0), 0.0)], []),
    ],
    ids=["level", "velocity after level"],
)
def test_a_high_level_move_goes_out_before_the_setpoint_stream_is_released(
    stream: list[DroneCommand],
    sent_again: list[str],
    command_type: type,
    adapter: CrazyflieAdapter,
    fake_cflib: FakeCflib,
) -> None:
    """Released first, the high-level commander, stopped by the stream, would command the motors off. A second move has
    nothing left to release."""
    for setpoint in stream:
        adapter.send(setpoint)
    fake_cflib.mark_calls()

    adapter.send(COMMAND_EXAMPLES[command_type])
    adapter.send(COMMAND_EXAMPLES[command_type])

    move = SENDS[command_type]
    assert sent(fake_cflib) == [*sent_again, *move, RELEASE, *move]


def test_a_motor_stop_ends_the_setpoint_stream_and_releases_the_setpoint_priority_last(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib
) -> None:
    """Without the release, the firmware refuses the stopped high-level commander's setpoints and locks, as it
    did after First flight 2 (ADR-0058)."""
    adapter.send(LevelSetpoint(-0.3))
    fake_cflib.mark_calls()

    adapter.send(StopMotors())
    adapter.send(StopMotors())
    adapter.send(COMMAND_EXAMPLES[HighLevelMove])

    stop = SENDS[StopMotors]
    assert sent(fake_cflib) == ["commander.send_stop_setpoint()", *stop, *stop, *SENDS[HighLevelMove]]


VELOCITY_SETPOINT = VelocitySetpoint(Vector3(0.2, 0.0, 0.0), 0.0)


@pytest.mark.parametrize(
    ("stream", "command", "raising_call", "sent_again"),
    [
        ([], LevelSetpoint(0.4), "send_packet", [level(0.4)]),
        ([], VELOCITY_SETPOINT, "commander.send_velocity_world_setpoint", []),
        ([VELOCITY_SETPOINT], StopMotors(), "commander.send_notify_setpoint_stop", []),
        ([VELOCITY_SETPOINT], COMMAND_EXAMPLES[HighLevelMove], "commander.send_notify_setpoint_stop", []),
        ([VELOCITY_SETPOINT], COMMAND_EXAMPLES[HighLevelMove], "high_level_commander.go_to", []),
    ],
    ids=[
        "a level setpoint",
        "a velocity setpoint",
        "a motor stop's release",
        "a high-level move's release",
        "a high-level move",
    ],
)
def test_after_a_send_that_raised_the_next_high_level_move_still_releases_the_setpoint_stream(
    stream: list[DroneCommand],
    command: DroneCommand,
    raising_call: str,
    sent_again: list[str],
    adapter: CrazyflieAdapter,
    fake_cflib: FakeCflib,
) -> None:
    """The drone may have received the setpoint, or may not have received the release. It ignores a high-level move
    until the stream is released, so it would never start to land."""
    for setpoint in stream:
        adapter.send(setpoint)
    crazyflie = fake_cflib.link.cf
    crazyflie.configure_mock(**{f"{raising_call}.side_effect": RuntimeError("the send broke")})
    with pytest.raises(RuntimeError, match="the send broke"):
        adapter.send(command)
    crazyflie.configure_mock(**{f"{raising_call}.side_effect": None})
    fake_cflib.mark_calls()

    adapter.send(COMMAND_EXAMPLES[HighLevelMove])

    assert sent(fake_cflib) == [*sent_again, *SENDS[HighLevelMove], RELEASE]


def test_an_emergency_stop_cuts_the_motors_and_ends_the_setpoint_stream(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib
) -> None:
    adapter.send(LevelSetpoint(0.4))
    fake_cflib.mark_calls()

    adapter.emergency_stop()
    adapter.send(COMMAND_EXAMPLES[HighLevelMove])

    assert sent(fake_cflib) == ["supervisor.send_emergency_stop()", *SENDS[HighLevelMove]]


USES: dict[str, Callable[[CrazyflieAdapter], object]] = {
    "a command": lambda adapter: adapter.send(Arm()),
    "a snapshot": lambda adapter: adapter.take_snapshot(0.05),
    "an emergency stop": lambda adapter: adapter.emergency_stop(),
}


@pytest.mark.parametrize("has_been_connected", [False, True], ids=["before connect", "after disconnect"])
@pytest.mark.parametrize("use", USES.values(), ids=USES)
def test_using_the_drone_without_a_connection_says_so(
    use: Callable[[CrazyflieAdapter], object], has_been_connected: bool, clock: StreamingSimClock
) -> None:
    adapter = crazyflie_adapter_with_defaults(clock)
    if has_been_connected:
        adapter.disconnect(adapter.connect())

    with pytest.raises(RuntimeError, match="Not connected"):
        use(adapter)


# --- The low-light warning at a take-off (ADR-0054) -------------------------------------


@pytest.mark.parametrize(
    ("quality", "age", "warning"),
    [
        (DRONE_PROFILE.low_light_image_quality, 0.0, None),
        (DRONE_PROFILE.low_light_image_quality - 1, 0.0, "Low light: the Flow deck's image quality is "),
        (DRONE_PROFILE.low_light_image_quality, READING_LIMITS.stale_after, None),
        (DRONE_PROFILE.low_light_image_quality, READING_LIMITS.stale_after + TIME_LIMIT_STEP, "it may be low light"),
    ],
    ids=["enough light", "low light", "at its age limit", "too old"],
)
def test_a_take_off_warns_of_low_light_or_an_unknown_image_quality_and_still_goes_out(
    quality: int,
    age: float,
    warning: str | None,
    adapter: CrazyflieAdapter,
    clock: StreamingSimClock,
    fake_cflib: FakeCflib,
    caplog: pytest.LogCaptureFixture,
) -> None:
    fake_cflib.send("diagnostic", {**fake_cflib.samples["diagnostic"], "motion.squal": float(quality)})
    fake_cflib.muted_blocks.add("diagnostic")
    clock.advance(age)
    adapter.take_snapshot(age)

    adapter.send(StartTakeOff(0.4))

    warnings = [message for message in caplog.messages if "low light" in message.lower()]
    assert len(warnings) == (warning is not None)
    assert warning is None or warning in warnings[0]
    assert sent(fake_cflib) == [level(0.4)]


# --- Parameter writes that can't go out ----------------------------------------------------


@pytest.mark.parametrize("command", [Chirp(), Tone(523.25), Silence()])
def test_a_buzzer_command_on_a_closed_link_is_skipped_with_a_warning(
    command: DroneCommand, adapter: CrazyflieAdapter, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture
) -> None:
    """cflib's parameter write raises once the link is lost, unlike a movement command (ADR-0053)."""
    fake_cflib.link.cf.link = None

    adapter.send(command)

    assert sent(fake_cflib) == []
    assert set(caplog.messages) == {"Buzzer command not sent: the link is closed."}


def test_an_estimate_reset_logs_the_estimate_in_its_ticks_snapshot(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture
) -> None:
    """Telemetry that arrives after the snapshot may already show the reset."""
    send_state(fake_cflib, position=Vector3(0.1, -0.2, 0.3))
    adapter.take_snapshot(0.05)
    send_state(fake_cflib, position=Vector3.ZERO)

    with caplog.at_level(logging.INFO, logger=adapter_module.__package__):
        adapter.send(ResetEstimate())

    [message] = caplog.messages
    assert message.startswith("Estimate reset. Before it: position (0.100, -0.200, 0.300) m")


@pytest.mark.parametrize("error", [KeyError, AttributeError])
@pytest.mark.parametrize(
    ("loses_the_link", "cause"),
    [(True, "the link is closed"), (False, "the firmware can't write it")],
    ids=["link lost", "firmware"],
)
def test_an_estimate_reset_whose_write_fails_logs_only_that_it_wasnt_sent_and_why(
    adapter: CrazyflieAdapter,
    fake_cflib: FakeCflib,
    caplog: pytest.LogCaptureFixture,
    error: type[Exception],
    loses_the_link: bool,
    cause: str,
) -> None:
    def fail(*_: object) -> None:
        if loses_the_link:
            fake_cflib.link.cf.link = None  # cflib closes the link, then forgets the parameter list
        raise error

    fake_cflib.link.cf.param.set_value.side_effect = fail

    with caplog.at_level(logging.INFO, logger=adapter_module.__package__):
        adapter.send(ResetEstimate())

    assert caplog.messages == [f"Estimate reset not sent: {cause}."]


def test_an_estimate_reset_on_a_closed_link_is_skipped_with_a_warning(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture
) -> None:
    fake_cflib.link.cf.link = None

    with caplog.at_level(logging.INFO, logger=adapter_module.__package__):
        adapter.send(ResetEstimate())

    assert sent(fake_cflib) == []
    assert caplog.messages == ["Estimate reset not sent: the link is closed."]
