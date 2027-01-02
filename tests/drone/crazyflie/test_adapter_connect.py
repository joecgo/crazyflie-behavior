"""The Crazyflie adapter's connect(), against the shared fake cflib (`tests/fake_cflib.py`)."""

# pyright: reportMissingTypeStubs=false

import importlib.util
import logging
import math
import signal
import threading
import time
from collections.abc import Callable, Generator
from contextlib import contextmanager, nullcontext
from dataclasses import fields, replace
from types import ModuleType
from unittest.mock import MagicMock, call

import pytest
from cflib.crazyflie.supervisor import BIT_IS_AUTO_ARMED, BIT_IS_FLYING
from tests.default_tuning import (
    DRONE_PROFILE,
    LINK_TUNING,
    LOG_PERIODS,
    READING_LIMITS,
    crazyflie_adapter_with_defaults,
)
from tests.fake_cflib import (
    FIRST_SAMPLES,
    LOST_LINK_ERROR,
    PAST_EVERY_TIME_LIMIT,
    VELOCITY_CAP_PARAMETERS,
    FakeCflib,
    StreamingSimClock,
    install_fake_cflib,
)

from crazyflie_behavior.drone.crazyflie import adapter as adapter_module
from crazyflie_behavior.drone.crazyflie import link as link_module
from crazyflie_behavior.drone.crazyflie.adapter import CrazyflieAdapter
from crazyflie_behavior.drone.crazyflie.adapter_tuning import LinkTuning
from crazyflie_behavior.drone.crazyflie.time_limit import WAIT_SLICE
from crazyflie_behavior.drone_commands import LevelSetpoint, StartTakeOff, StopMotors
from crazyflie_behavior.flight_state import FlightState, end_flight_with_motor_stop, start_flight, take_over_flight
from crazyflie_behavior.snapshot import RangeStatus
from crazyflie_behavior.timing.clock import RealClock, SimClock


def assert_only_the_radio_link_closed(fake_cflib: FakeCflib) -> None:
    """The drone is possibly flying, so no zero-thrust setpoint (cflib's close_link sends it) (ADR-0038)."""
    fake_cflib.radio_link.close.assert_called_once()
    fake_cflib.link.close_link.assert_not_called()
    fake_cflib.link.cf.close_link.assert_not_called()
    fake_cflib.link.cf.commander.send_setpoint.assert_not_called()


@pytest.fixture
def adapter(fake_cflib: FakeCflib) -> CrazyflieAdapter:
    return crazyflie_adapter_with_defaults(StreamingSimClock(fake_cflib, start=10.0))


def missing_telemetry(adapter: CrazyflieAdapter) -> list[str]:
    """The values that haven't arrived yet, by their names in the snapshot."""
    snapshot = adapter.take_snapshot(0.0)
    values = {field.name: getattr(snapshot, field.name) for field in fields(snapshot)}
    values |= {field.name: getattr(snapshot.range_readings, field.name) for field in fields(snapshot.range_readings)}
    return [name for name, value in values.items() if value is None]


def assert_no_link_left_to_close(adapter: CrazyflieAdapter, fake_cflib: FakeCflib) -> None:
    """Disconnecting makes no cflib call, so connect() has closed the link already."""
    fake_cflib.mark_calls()
    adapter.disconnect(None)
    assert fake_cflib.call_names_since_mark() == []


FLIGHT_STARTED = start_flight(FlightState(), 10.0)


def test_connecting_resets_the_estimate_and_starts_telemetry(adapter: CrazyflieAdapter, fake_cflib: FakeCflib) -> None:
    adapter.connect()

    assert fake_cflib.reset_count == 1
    # The controller block too (ADR-0063); the take-off block only with the take-off log.
    assert fake_cflib.log_block_names == ["state", "battery", "down", "diagnostic", "controller"]
    fake_cflib.link.close_link.assert_not_called()


def make_link_module_of_a_new_program(fake_cflib: FakeCflib) -> ModuleType:
    """A second copy of the link module, as a program that just started has it: no drivers initialized yet."""
    spec = importlib.util.find_spec(link_module.__name__)
    assert spec is not None
    assert spec.loader is not None
    new_module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(new_module)
    vars(new_module).update(SyncCrazyflie=fake_cflib.sync_crazyflie_class, Crazyflie=fake_cflib.crazyflie_class)
    return new_module


def test_connecting_twice_initializes_cflibs_drivers_once(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib, monkeypatch: pytest.MonkeyPatch
) -> None:
    """cflib's driver list is one for the program, and each `connect()` builds a new link part."""
    init_drivers = MagicMock()
    monkeypatch.setattr(link_module.cflib.crtp, "init_drivers", init_drivers)
    new_link_module = make_link_module_of_a_new_program(fake_cflib)
    monkeypatch.setattr(adapter_module, "CrazyflieLink", new_link_module.CrazyflieLink)

    adapter.disconnect(adapter.connect())
    adapter.connect()

    init_drivers.assert_called_once_with()


@pytest.mark.parametrize("is_link_lost", [False, True], ids=["link open", "link lost"])
def test_connecting_while_a_link_is_open_raises_and_leaves_that_link_alone(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib, is_link_lost: bool
) -> None:
    """New parts would lose track of the open link of a drone that is possibly flying, and closing it could drop the
    drone (ADR-0102)."""
    adapter.connect()
    if is_link_lost:
        fake_cflib.lose_the_link()
    fake_cflib.mark_calls()

    with pytest.raises(RuntimeError, match="disconnect"):
        adapter.connect()

    assert fake_cflib.call_names_since_mark() == []  # the radio link's calls included, as "cf.link." calls
    with pytest.raises(ConnectionError, match=LOST_LINK_ERROR) if is_link_lost else nullcontext():
        adapter.disconnect(FlightState())
    assert fake_cflib.calls_since_mark("close_link") == [call()]  # the adapter still has the link to close


def test_connecting_opens_the_link_to_the_uri_with_the_cache_directory(fake_cflib: FakeCflib) -> None:
    clock = StreamingSimClock(fake_cflib, start=10.0)

    crazyflie_adapter_with_defaults(clock, uri="radio://0/90/2M/E7E7E7E7E8", cache_directory="./test-cache").connect()

    fake_cflib.crazyflie_class.assert_called_once_with(rw_cache="./test-cache")
    fake_cflib.sync_crazyflie_class.assert_called_once_with(
        "radio://0/90/2M/E7E7E7E7E8", cf=fake_cflib.crazyflie_class.return_value
    )


def test_connecting_logs_that_the_drone_arms_itself(
    adapter: CrazyflieAdapter,
    fake_cflib: FakeCflib,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_cflib.samples["state"]["supervisor.info"] = float(1 << BIT_IS_AUTO_ARMED)

    with caplog.at_level(logging.INFO, logger=adapter_module.__package__):
        adapter.connect()

    assert [r.getMessage() for r in caplog.records if "arms itself" in r.getMessage()] == [
        "The drone arms itself (auto-arming is on)."
    ]


def test_connecting_logs_that_the_drone_does_not_arm_itself(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO, logger=adapter_module.__package__):
        adapter.connect()

    assert [r.getMessage() for r in caplog.records if "arm itself" in r.getMessage()] == [
        "The drone doesn't arm itself: it needs an arm request before it can fly."
    ]


def buzzer_deck_logs(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [r.getMessage() for r in caplog.records if "Buzzer deck" in r.getMessage()]


def test_connecting_logs_a_buzzer_deck(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture
) -> None:
    fake_cflib.parameters["deck.bcBuzzer"] = "1"

    with caplog.at_level(logging.INFO, logger=adapter_module.__package__):
        adapter.connect()

    assert buzzer_deck_logs(caplog) == ["Buzzer deck detected."]


@pytest.mark.parametrize("deck_parameter", ["0", None], ids=["not attached", "unknown to the firmware"])
def test_connecting_without_a_buzzer_deck_logs_that_buzzer_commands_make_no_sound(
    deck_parameter: str | None, adapter: CrazyflieAdapter, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture
) -> None:
    """Flying doesn't need the buzzer, so the connect goes on (ADR-0053)."""
    if deck_parameter is not None:
        fake_cflib.parameters["deck.bcBuzzer"] = deck_parameter

    with caplog.at_level(logging.INFO, logger=adapter_module.__package__):
        adapter.connect()

    assert buzzer_deck_logs(caplog) == ["No Buzzer deck: buzzer commands will make no sound."]
    fake_cflib.link.close_link.assert_not_called()


def test_a_multi_ranger_adds_its_own_log_block(adapter: CrazyflieAdapter, fake_cflib: FakeCflib) -> None:
    fake_cflib.parameters["deck.bcMultiranger"] = "1"

    adapter.connect()

    assert "multiranger" in fake_cflib.log_block_names


def test_connect_does_not_wait_for_the_diagnostic_block(adapter: CrazyflieAdapter, fake_cflib: FakeCflib) -> None:
    # It's for the debug log only, not telemetry (ADR-0050).
    fake_cflib.silent_blocks.add("diagnostic")

    adapter.connect()

    assert missing_telemetry(adapter) == []
    assert fake_cflib.log_block_periods_ms["diagnostic"] == 100


def test_the_diagnostic_block_carries_the_battery_voltage(adapter: CrazyflieAdapter, fake_cflib: FakeCflib) -> None:
    """10 times a second, for the debug log only (ADR-0053)."""
    adapter.connect()

    assert ("pm.vbatMV", None) in fake_cflib.variables_fetched("diagnostic")


def test_log_periods_are_ones_the_firmware_accepts(fake_cflib: FakeCflib) -> None:
    fake_cflib.parameters["deck.bcMultiranger"] = "1"
    adapter = crazyflie_adapter_with_defaults(
        StreamingSimClock(fake_cflib, start=10.0), is_take_off_log_enabled=True
    )  # every block

    adapter.connect()

    assert set(fake_cflib.log_block_periods_ms) == {*FIRST_SAMPLES}
    for period_ms in fake_cflib.log_block_periods_ms.values():
        assert 10 <= period_ms <= 2540  # the firmware counts periods in 10 ms steps
        assert period_ms % 10 == 0
    # The firmware reads the Multi-ranger every 100 ms (ADR-0022); faster only repeats.
    assert fake_cflib.log_block_periods_ms["multiranger"] >= 100


def test_without_a_multi_ranger_its_directions_read_invalid_never_clear(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib
) -> None:
    adapter.connect()

    readings = adapter.take_snapshot(0.0).range_readings
    for reading in (readings.front, readings.back, readings.left, readings.right, readings.up):
        assert reading is not None
        assert reading.value.status is RangeStatus.INVALID


def test_the_older_flow_deck_counts_too(adapter: CrazyflieAdapter, fake_cflib: FakeCflib) -> None:
    del fake_cflib.parameters["deck.bcFlow2"]  # firmware without the v2 parameter
    fake_cflib.parameters["deck.bcFlow"] = "1"

    adapter.connect()

    assert fake_cflib.reset_count == 1


def test_without_a_flow_deck_it_refuses_to_fly_and_closes_only_the_radio_link(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib
) -> None:
    fake_cflib.parameters["deck.bcFlow2"] = "0"

    with pytest.raises(RuntimeError, match="Flow deck"):
        adapter.connect()

    assert_only_the_radio_link_closed(fake_cflib)
    assert fake_cflib.reset_count == 0


class BlockingStep:
    """A fake cflib call that blocks like a stuck wait, until the test releases it.

    It can send the interrupt signal first: a real one arrives while cflib waits.
    """

    def __init__(self, send_interrupt_signal: bool = False) -> None:
        self.release = threading.Event()
        self._send_interrupt_signal = send_interrupt_signal

    def __call__(self, *_arguments: object) -> None:
        if self._send_interrupt_signal:
            signal.raise_signal(signal.SIGINT)
        self.release.wait(timeout=10.0)


@pytest.fixture
def blocking_step() -> Generator[BlockingStep]:
    step = BlockingStep()
    yield step
    step.release.set()  # let the abandoned helper thread finish


@pytest.fixture
def interrupt_signal_step() -> Generator[BlockingStep]:
    step = BlockingStep(send_interrupt_signal=True)
    yield step
    step.release.set()


SHORT_TIME_LIMITS = replace(LINK_TUNING, open_link_time_limit=0.2, parameters_time_limit=0.2)
"""Short enough that a test waits them out in real time."""


def real_time_adapter(link_tuning: LinkTuning = LINK_TUNING) -> CrazyflieAdapter:
    # Time limits count on the injected clock, and a stuck step needs real time to pass.
    return crazyflie_adapter_with_defaults(RealClock(), link_tuning=link_tuning)


def test_opening_the_link_has_a_time_limit_then_stops_the_connection_under_way_without_a_setpoint(
    fake_cflib: FakeCflib, blocking_step: BlockingStep
) -> None:
    fake_cflib.link.open_link.side_effect = blocking_step

    with pytest.raises(TimeoutError, match=r"Opening the link took longer than 0\.2 s\. Check the"):
        real_time_adapter(SHORT_TIME_LIMITS).connect()

    assert_only_the_radio_link_closed(fake_cflib)


def test_the_time_limit_itself_stops_the_connection_under_way_before_connect_cleans_up(
    fake_cflib: FakeCflib, blocking_step: BlockingStep, caplog: pytest.LogCaptureFixture
) -> None:
    # connect()'s cleanup closes the radio link too, so one close wouldn't show who made it. Here the first close fails:
    # the time limit logs that and keeps its own error, while the cleanup would raise it.
    fake_cflib.link.open_link.side_effect = blocking_step
    fake_cflib.radio_link.close.side_effect = [RuntimeError("the link was half open"), None]

    with pytest.raises(TimeoutError, match="Opening the link"):
        real_time_adapter(SHORT_TIME_LIMITS).connect()

    assert "Cleaning up after Opening the link failed" in caplog.messages
    assert fake_cflib.radio_link.close.call_count == 2  # the cleanup's too, since the first one failed
    fake_cflib.link.close_link.assert_not_called()
    fake_cflib.link.cf.close_link.assert_not_called()
    fake_cflib.link.cf.commander.send_setpoint.assert_not_called()


def test_reading_the_parameters_has_a_time_limit_then_closes_only_the_radio_link(
    fake_cflib: FakeCflib, blocking_step: BlockingStep
) -> None:
    fake_cflib.link.wait_for_params.side_effect = blocking_step

    with pytest.raises(TimeoutError, match=r"Reading the parameters took longer than 0\.2 s"):
        real_time_adapter(SHORT_TIME_LIMITS).connect()

    assert_only_the_radio_link_closed(fake_cflib)


def test_connecting_resets_the_estimate_without_waiting_for_it_to_settle(fake_cflib: FakeCflib) -> None:
    clock = StreamingSimClock(fake_cflib, start=10.0)
    # The velocity uncertainty never settles, as on a dark floor (ADR-0054).
    fake_cflib.samples["down"]["kalman.varPX"] = 1.0

    crazyflie_adapter_with_defaults(clock).connect()

    assert fake_cflib.reset_count == 1
    assert clock.now() - 10.0 <= WAIT_SLICE  # one wait for the first telemetry after the reset, no more


def test_the_estimate_reset_logs_the_estimate_it_erases(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture
) -> None:
    fake_cflib.samples["state"]["stateEstimate.x"] = -87.0

    def stream_the_reset_estimate() -> None:
        fake_cflib.samples["state"]["stateEstimate.x"] = 0.0
        fake_cflib.stream_samples()

    fake_cflib.on_reset_estimate = stream_the_reset_estimate  # telemetry from after the reset, during the write

    with caplog.at_level(logging.INFO):
        adapter.connect()

    [record] = [record for record in caplog.records if record.getMessage().startswith("Estimate reset")]
    assert record.levelno == logging.INFO
    assert "position (-87.000, 0.000, 0.000) m" in record.getMessage()


@pytest.mark.parametrize(
    ("speed", "level"),
    [(READING_LIMITS.floor_max_speed * 0.99, logging.INFO), (READING_LIMITS.floor_max_speed, logging.WARNING)],
)
def test_the_estimate_reset_warns_unless_the_estimate_it_erases_was_under_the_floor_speed_limit(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture, speed: float, level: int
) -> None:
    fake_cflib.samples["state"]["stateEstimate.vy"] = speed

    with caplog.at_level(logging.INFO):
        adapter.connect()

    [record] = [record for record in caplog.records if record.getMessage().startswith("Estimate reset")]
    assert record.levelno == level
    assert ("implausible" in record.getMessage()) == (level == logging.WARNING)


def test_the_interrupt_signal_while_the_link_opens_gets_through_and_stops_the_connection_under_way(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib, interrupt_signal_step: BlockingStep
) -> None:
    fake_cflib.link.open_link.side_effect = interrupt_signal_step

    with pytest.raises(KeyboardInterrupt):
        adapter.connect()

    assert_only_the_radio_link_closed(fake_cflib)


def test_the_interrupt_signal_while_reading_the_parameters_gets_through_and_closes_only_the_radio_link(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib, interrupt_signal_step: BlockingStep
) -> None:
    fake_cflib.link.wait_for_params.side_effect = interrupt_signal_step

    with pytest.raises(KeyboardInterrupt):
        adapter.connect()

    assert_only_the_radio_link_closed(fake_cflib)


def test_a_connect_that_fails_on_its_own_is_left_to_cflib_to_close(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib
) -> None:
    fake_cflib.link.open_link.side_effect = Exception("Couldn't find a Crazyflie")

    with pytest.raises(Exception, match="Couldn't find a Crazyflie"):
        adapter.connect()

    # cflib's open_link closes the link itself before raising.
    fake_cflib.link.cf.close_link.assert_not_called()


def test_any_failing_setup_step_closes_the_link(adapter: CrazyflieAdapter, fake_cflib: FakeCflib) -> None:
    fake_cflib.reset_estimate_error = TimeoutError("parameter write failed")

    with pytest.raises(TimeoutError):
        adapter.connect()

    fake_cflib.link.close_link.assert_called_once()


ABANDONED_LINK_CLOSE_WARNING = (
    f"Closing the link took longer than {LINK_TUNING.close_link_time_limit:g} s. Abandoned: the drone is on the floor, "
    "and the Crazyradio is freed when the program exits."
)


@contextmanager
def link_close_held_past_its_time_limit(fake_cflib: FakeCflib, clock: SimClock) -> Generator[None]:
    """cflib's link close held in its wait until the block ends, as a link lost during the close can leave it
    (ADR-0114). Time passes on `clock` meanwhile, past the close's time limit."""
    release = threading.Event()

    def stuck_close() -> None:
        clock.advance(PAST_EVERY_TIME_LIMIT)
        release.wait(timeout=10.0)

    fake_cflib.link.close_link.side_effect = stuck_close
    try:
        yield
    finally:
        release.set()  # let the abandoned helper thread finish


def link_close_warnings(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [
        record.getMessage()
        for record in caplog.records
        if record.levelno == logging.WARNING and record.getMessage().startswith("Closing the link")
    ]


def test_a_link_close_past_its_time_limit_ends_disconnect_with_a_warning_and_no_radio_only_close_after_it(
    fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture
) -> None:
    clock = StreamingSimClock(fake_cflib, start=10.0)
    adapter = crazyflie_adapter_with_defaults(clock)
    adapter.connect()

    with (
        link_close_held_past_its_time_limit(fake_cflib, clock),
        caplog.at_level(logging.WARNING, logger=adapter_module.__package__),
    ):
        adapter.disconnect(FlightState())

    assert link_close_warnings(caplog) == [ABANDONED_LINK_CLOSE_WARNING]
    # Closing the radio link only would close it again: a wait with no time limit that a stuck close may be in too.
    fake_cflib.radio_link.close.assert_not_called()


def test_a_link_close_that_fails_raises_its_own_error(adapter: CrazyflieAdapter, fake_cflib: FakeCflib) -> None:
    adapter.connect()
    fake_cflib.link.close_link.side_effect = RuntimeError("the Crazyradio was unplugged")

    with pytest.raises(RuntimeError, match="the Crazyradio was unplugged"):
        adapter.disconnect(FlightState())


def test_a_disconnect_after_a_link_close_cut_short_by_the_interrupt_signal_does_nothing(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib, interrupt_signal_step: BlockingStep
) -> None:
    # connect()'s cleanup closes the link while the interrupt signal still raises KeyboardInterrupt (ADR-0114).
    fake_cflib.reset_estimate_error = TimeoutError("parameter write failed")

    def close_cut_short_once() -> None:
        fake_cflib.link.close_link.side_effect = None  # a second close returns at once: a plant fails, never hangs
        interrupt_signal_step()

    fake_cflib.link.close_link.side_effect = close_cut_short_once
    with pytest.raises(KeyboardInterrupt):
        adapter.connect()
    calls_after_the_connect = list(fake_cflib.link.mock_calls)

    adapter.disconnect(None)

    assert fake_cflib.link.mock_calls == calls_after_the_connect


def test_a_disconnect_after_a_radio_only_close_cut_short_by_the_interrupt_signal_does_nothing(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib
) -> None:
    # The drone's state isn't known yet, so connect()'s cleanup closes only the radio link (ADR-0038).
    fake_cflib.parameters["deck.bcFlow2"] = "0"
    # The interrupt signal lands while the radio link closes; a second close returns at once.
    fake_cflib.radio_link.close.side_effect = [KeyboardInterrupt(), None]
    with pytest.raises(KeyboardInterrupt):
        adapter.connect()
    calls_after_the_connect = list(fake_cflib.link.mock_calls)

    adapter.disconnect(None)

    assert fake_cflib.link.mock_calls == calls_after_the_connect


def test_a_missing_log_variable_says_to_update_the_firmware(adapter: CrazyflieAdapter, fake_cflib: FakeCflib) -> None:
    fake_cflib.link.cf.log.add_config.side_effect = KeyError("Variable supervisor.info not in TOC")

    with pytest.raises(RuntimeError, match="Update the firmware"):
        adapter.connect()

    assert_only_the_radio_link_closed(fake_cflib)


def test_connect_returns_only_once_every_telemetry_value_has_arrived(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib
) -> None:
    adapter.connect()

    assert missing_telemetry(adapter) == []


def test_connect_waits_for_telemetry_that_arrives_late(fake_cflib: FakeCflib) -> None:
    fake_cflib.first_sample_delay = 0.3
    adapter = real_time_adapter()
    started = time.perf_counter()

    adapter.connect()

    assert missing_telemetry(adapter) == []
    # Noticed soon after arriving, not only when the 3 s limit ends the wait.
    assert time.perf_counter() - started < 2.0


class BoundedSimClock(StreamingSimClock):
    """A sim clock that fails the test instead of letting a broken wait loop forever.

    With pytest.fail, which raises a BaseException that connect()'s `except Exception` lets through. After a lost
    link, connect()'s cleanup would raise the lost link's error in place of an AssertionError."""

    MAX_SLEEPS = 1000

    def __init__(self, fake_cflib: FakeCflib, start: float) -> None:
        super().__init__(fake_cflib, start)
        self._sleeps = 0

    def sleep_until(self, deadline: float) -> None:
        self._sleeps += 1
        if self._sleeps > self.MAX_SLEEPS:
            pytest.fail("still waiting after 1000 sleeps: the wait never ends")
        super().sleep_until(deadline)


def test_a_value_that_never_arrives_has_a_time_limit_then_closes_the_link(
    fake_cflib: FakeCflib,
) -> None:
    fake_cflib.silent_blocks.add("battery")
    adapter = crazyflie_adapter_with_defaults(BoundedSimClock(fake_cflib, start=10.0))

    with pytest.raises(TimeoutError, match=r"Still missing: battery voltage\. Check"):
        adapter.connect()

    fake_cflib.link.close_link.assert_called_once()


def test_the_interrupt_signal_while_waiting_for_telemetry_gets_through_and_closes_the_link(
    fake_cflib: FakeCflib,
) -> None:
    fake_cflib.silent_blocks.add("battery")
    adapter = real_time_adapter()
    send_interrupt_signal = threading.Timer(0.2, signal.raise_signal, [signal.SIGINT])
    send_interrupt_signal.start()

    started = time.perf_counter()
    try:
        with pytest.raises(KeyboardInterrupt):
            adapter.connect()  # waits up to 3 s for the battery
        assert time.perf_counter() - started < 2.0  # at once, not when the 3 s limit ends it
    finally:
        # If connect() returned early, a later interrupt signal would stop the whole run.
        send_interrupt_signal.cancel()
        send_interrupt_signal.join()
    fake_cflib.link.close_link.assert_called_once()


def test_connecting_again_forgets_the_last_connections_setpoint_stream(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib
) -> None:
    """Nothing carries over (ADR-0093): on the new link there's no stream to stop."""
    adapter.connect()
    adapter.send(LevelSetpoint(0.4))
    adapter.disconnect(FLIGHT_STARTED)
    adapter.connect()  # a drone on the floor
    fake_cflib.mark_calls()

    adapter.send(StopMotors())

    assert "cf.commander.send_stop_setpoint" not in fake_cflib.call_names_since_mark()


# --- Connecting to a flying drone (ADR-0038) --------------------------------------

FLYING = float(1 << BIT_IS_FLYING)
"""A `supervisor.info` value whose flying bit is set."""


def test_the_state_log_block_starts_before_the_estimate_reset(adapter: CrazyflieAdapter, fake_cflib: FakeCflib) -> None:
    adapter.connect()

    assert fake_cflib.events.index("start state") < fake_cflib.events.index("reset estimate")


def test_a_flying_drone_is_refused_before_the_estimate_reset_and_without_a_zero_thrust_setpoint(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib
) -> None:
    fake_cflib.samples["state"]["supervisor.info"] = FLYING

    with pytest.raises(RuntimeError, match=r"still flying: run the rescue landing, or wait .* if it just landed"):
        adapter.connect()

    assert fake_cflib.reset_count == 0
    assert_only_the_radio_link_closed(fake_cflib)


def test_a_status_that_never_arrives_is_a_time_limit_error_that_closes_only_the_radio_link(
    fake_cflib: FakeCflib,
) -> None:
    fake_cflib.silent_blocks.add("state")
    adapter = crazyflie_adapter_with_defaults(BoundedSimClock(fake_cflib, start=10.0))

    with pytest.raises(TimeoutError, match=r"Waiting for the drone's status took longer than 3 s\. Check"):
        adapter.connect()

    assert fake_cflib.reset_count == 0
    assert_only_the_radio_link_closed(fake_cflib)


def test_a_status_that_arrives_during_the_waits_last_sleep_still_counts(
    fake_cflib: FakeCflib, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_cflib.silent_blocks.add("state")
    clock = BoundedSimClock(fake_cflib, start=10.0)
    last_sleep_ends_at = clock.now() + LINK_TUNING.telemetry_wait_time_limit
    sleep_until = clock.sleep_until

    def sleep_until_the_status_arrives(deadline: float) -> None:
        sleep_until(deadline)
        if deadline == last_sleep_ends_at:
            fake_cflib.confirm_start("state")

    monkeypatch.setattr(clock, "sleep_until", sleep_until_the_status_arrives)

    adapter = crazyflie_adapter_with_defaults(clock)

    adapter.connect()

    assert missing_telemetry(adapter) == []


def test_a_drone_on_the_floor_is_connected_and_a_later_failure_closes_the_link_normally(
    fake_cflib: FakeCflib,
) -> None:
    fake_cflib.silent_blocks.add("battery")
    adapter = crazyflie_adapter_with_defaults(BoundedSimClock(fake_cflib, start=10.0))

    with pytest.raises(TimeoutError, match="Still missing: battery voltage"):
        adapter.connect()

    fake_cflib.link.close_link.assert_called_once()  # the drone is known to be on the floor


def test_telemetry_from_before_the_estimate_reset_is_not_used(adapter: CrazyflieAdapter, fake_cflib: FakeCflib) -> None:
    fake_cflib.samples["state"]["stateEstimate.x"] = 5.0  # where the drone thought it was before the reset

    def reset_the_estimate() -> None:
        fake_cflib.samples["state"]["stateEstimate.x"] = 0.0

    fake_cflib.on_reset_estimate = reset_the_estimate

    adapter.connect()

    position_estimate = adapter.take_snapshot(0.0).position_estimate
    assert position_estimate is not None
    assert position_estimate.value.x == 0.0


@pytest.fixture
def taking_over_adapter(fake_cflib: FakeCflib) -> CrazyflieAdapter:
    return crazyflie_adapter_with_defaults(StreamingSimClock(fake_cflib, start=10.0), take_over_flight=True)


def test_taking_over_accepts_a_flying_drone_and_never_resets_its_estimate(
    taking_over_adapter: CrazyflieAdapter, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture
) -> None:
    fake_cflib.samples["state"]["supervisor.info"] = FLYING

    with caplog.at_level(logging.WARNING, logger=adapter_module.__package__):
        flight_state = taking_over_adapter.connect()

    assert flight_state == take_over_flight(10.0)
    assert fake_cflib.reset_count == 0
    fake_cflib.link.close_link.assert_not_called()
    assert "Taking over the flight" in caplog.text


def test_taking_over_starts_no_diagnostic_or_controller_block(
    taking_over_adapter: CrazyflieAdapter, fake_cflib: FakeCflib
) -> None:
    """The drone is possibly flying: a missing debug-only variable mustn't fail the connect (ADR-0067)."""
    fake_cflib.samples["state"]["supervisor.info"] = FLYING
    fake_cflib.parameters["deck.bcMultiranger"] = "1"

    taking_over_adapter.connect()

    assert fake_cflib.log_block_names == ["state", "battery", "down", "multiranger"]


def test_taking_over_keeps_the_position_the_drone_already_reported(
    taking_over_adapter: CrazyflieAdapter, fake_cflib: FakeCflib
) -> None:
    fake_cflib.samples["state"]["stateEstimate.z"] = 0.4
    fake_cflib.samples["state"]["supervisor.info"] = FLYING

    taking_over_adapter.connect()

    position_estimate = taking_over_adapter.take_snapshot(0.0).position_estimate
    assert position_estimate is not None
    assert position_estimate.value.z == pytest.approx(0.4)


def test_a_link_lost_before_the_first_tick_after_taking_over_says_the_drone_may_still_be_flying(
    taking_over_adapter: CrazyflieAdapter, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture
) -> None:
    """A taken-over flight counts as started from the connect on."""
    fake_cflib.samples["state"]["supervisor.info"] = FLYING
    flight_state = taking_over_adapter.connect()
    fake_cflib.lose_the_link()

    with caplog.at_level(logging.ERROR, logger=adapter_module.__package__), pytest.raises(ConnectionError):
        taking_over_adapter.disconnect(flight_state)

    assert caplog.messages[-1] == (
        "Closing without landing: the link is lost and the drone is possibly still flying. "
        "Run the rescue landing, or tools/emergency_stop.py with something soft under the drone."
    )


def test_a_failure_while_connecting_to_take_over_closes_only_the_radio_link(fake_cflib: FakeCflib) -> None:
    fake_cflib.silent_blocks.add("battery")
    fake_cflib.samples["state"]["supervisor.info"] = FLYING
    adapter = crazyflie_adapter_with_defaults(BoundedSimClock(fake_cflib, start=10.0), take_over_flight=True)

    with pytest.raises(TimeoutError, match="Still missing: battery voltage"):
        adapter.connect()

    assert_only_the_radio_link_closed(fake_cflib)


@pytest.mark.parametrize("estimate_variable", ["stateEstimate.z", "stateEstimate.vz"])
def test_taking_over_a_drone_with_no_finite_estimate_points_to_the_emergency_stop(
    fake_cflib: FakeCflib, estimate_variable: str
) -> None:
    # A flying drone with a NaN estimate can't follow our landings, which are position commands (ADR-0045).
    fake_cflib.samples["state"][estimate_variable] = math.nan
    fake_cflib.samples["state"]["supervisor.info"] = FLYING
    adapter = crazyflie_adapter_with_defaults(BoundedSimClock(fake_cflib, start=10.0), take_over_flight=True)

    with pytest.raises(
        TimeoutError, match=r"estimate\. If the drone is in the air, it can't land under control.*emergency_stop\.py"
    ):
        adapter.connect()

    assert_only_the_radio_link_closed(fake_cflib)


def test_a_normal_connect_with_no_finite_estimate_does_not_point_to_the_emergency_stop(fake_cflib: FakeCflib) -> None:
    # A normal connect has already refused a flying drone, so this one is on the floor: only a take-over
    # points to the emergency stop (ADR-0045).
    fake_cflib.samples["state"]["stateEstimate.z"] = math.nan
    adapter = crazyflie_adapter_with_defaults(BoundedSimClock(fake_cflib, start=10.0))

    with pytest.raises(TimeoutError, match="Still missing: position estimate") as error:
        adapter.connect()

    assert "emergency_stop" not in str(error.value)


def test_a_take_over_that_misses_other_telemetry_says_to_check_the_crazyflie_is_in_range(fake_cflib: FakeCflib) -> None:
    fake_cflib.silent_blocks.add("battery")
    fake_cflib.samples["state"]["supervisor.info"] = FLYING
    adapter = crazyflie_adapter_with_defaults(BoundedSimClock(fake_cflib, start=10.0), take_over_flight=True)

    with pytest.raises(TimeoutError, match="Check the Crazyflie is in range") as error:
        adapter.connect()

    assert "emergency_stop" not in str(error.value)


class ValueArrivesAtTheDeadlineClock(BoundedSimClock):
    """A missing value arrives the moment the first-telemetry wait reads the clock at its deadline: after the
    wait's last check, before its error message is written. `arrive` sends its packet.

    A reading during a sleep doesn't count: the packets streamed after the last sleep read the clock at the deadline,
    before the last check."""

    def __init__(self, fake_cflib: FakeCflib, start: float, arrive: Callable[[], None]) -> None:
        super().__init__(fake_cflib, start)
        self._arrive = arrive
        self._wait_started_at: float | None = None
        self._has_arrived = False
        self._is_sleeping = False

    def sleep_until(self, deadline: float) -> None:
        self._is_sleeping = True
        try:
            super().sleep_until(deadline)
        finally:
            self._is_sleeping = False

    def now(self) -> float:
        now = super().now()
        if self._has_arrived or self._is_sleeping or "start battery" not in self._fake_cflib.events:
            return now
        if self._wait_started_at is None:
            # The first clock reading after the battery block starts. Simulated time doesn't move between
            # then and the start of the wait, so it is the wait's start time.
            self._wait_started_at = now
        elif now >= self._wait_started_at + LINK_TUNING.telemetry_wait_time_limit:
            self._has_arrived = True  # set first: the write reads the clock too
            self._arrive()
        return now


def test_the_time_limit_message_names_what_was_missing_when_the_wait_ran_out(fake_cflib: FakeCflib) -> None:
    fake_cflib.silent_blocks.add("battery")
    clock = ValueArrivesAtTheDeadlineClock(fake_cflib, 10.0, lambda: fake_cflib.confirm_start("battery"))
    adapter = crazyflie_adapter_with_defaults(clock)

    with pytest.raises(TimeoutError, match=r"Still missing: battery voltage\. "):
        adapter.connect()

    assert missing_telemetry(adapter) == []  # it did arrive, after the check that timed out


def test_an_estimate_arriving_after_a_take_over_times_out_still_points_to_the_emergency_stop(
    fake_cflib: FakeCflib,
) -> None:
    # The advice follows the check that timed out, not a finite estimate that turned up a moment later (ADR-0045).
    fake_cflib.samples["state"]["stateEstimate.z"] = math.nan
    fake_cflib.samples["state"]["supervisor.info"] = FLYING
    finite_sample = {**fake_cflib.samples["state"], "stateEstimate.z": 0.3}
    clock = ValueArrivesAtTheDeadlineClock(fake_cflib, 10.0, lambda: fake_cflib.send("state", finite_sample))
    adapter = crazyflie_adapter_with_defaults(clock, take_over_flight=True)

    with pytest.raises(TimeoutError, match=r"Still missing: position estimate\. If the drone is in the air"):
        adapter.connect()

    assert missing_telemetry(adapter) == []
    assert_only_the_radio_link_closed(fake_cflib)


def test_connecting_again_waits_for_a_new_status_not_the_last_connections(fake_cflib: FakeCflib) -> None:
    adapter = crazyflie_adapter_with_defaults(BoundedSimClock(fake_cflib, start=10.0))
    adapter.disconnect(adapter.connect())
    fake_cflib.silent_blocks.add("state")

    with pytest.raises(TimeoutError, match="Waiting for the drone's status"):
        adapter.connect()


# --- The thrust base (ADR-0061) -----------------------------------------------------

UNCONFIRMED_TAKE_OFF_WARNING = "Taking off without a confirmed thrust base: the climb may be slow."


def thrust_base_writes(fake_cflib: FakeCflib) -> list[str]:
    return [event for event in fake_cflib.events if event.startswith("write thrust base")]


def thrust_base_logs(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [record.getMessage() for record in caplog.records if "thrust base" in record.getMessage().lower()]


def take_off_logs(adapter: CrazyflieAdapter, caplog: pytest.LogCaptureFixture) -> list[str]:
    """Take off from the floor, in a tick after the update, and return what the adapter logged about the thrust base
    meanwhile."""
    adapter.take_snapshot(0.0)
    caplog.clear()
    with caplog.at_level(logging.WARNING, logger=adapter_module.__package__):
        adapter.send(StartTakeOff(0.4))
    return thrust_base_logs(caplog)


def test_connecting_writes_the_thrust_base(adapter: CrazyflieAdapter, fake_cflib: FakeCflib) -> None:
    adapter.connect()

    assert thrust_base_writes(fake_cflib) == [f"write thrust base {DRONE_PROFILE.thrust_base}"]


def test_a_flying_drone_is_refused_without_a_thrust_base_write(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib
) -> None:
    fake_cflib.samples["state"]["supervisor.info"] = FLYING

    with pytest.raises(RuntimeError, match="still flying"):
        adapter.connect()

    assert thrust_base_writes(fake_cflib) == []


@pytest.mark.parametrize("status", [FLYING, 0.0], ids=["flying", "on the floor"])
def test_taking_over_leaves_the_thrust_base_as_it_is(
    taking_over_adapter: CrazyflieAdapter, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture, status: float
) -> None:
    fake_cflib.samples["state"]["supervisor.info"] = status

    with caplog.at_level(logging.INFO, logger=adapter_module.__package__):
        taking_over_adapter.connect()

    assert thrust_base_writes(fake_cflib) == []
    assert thrust_base_logs(caplog) == ["Thrust base and velocity cap left as they are: the drone is possibly flying."]


@pytest.mark.parametrize(
    ("value", "level", "message"),
    [
        (
            str(DRONE_PROFILE.thrust_base),
            logging.INFO,
            f"Thrust base confirmed: the drone reports {DRONE_PROFILE.thrust_base}.",
        ),
        (
            "36000",
            logging.WARNING,
            f"Thrust base not confirmed: the drone reports 36000, not {DRONE_PROFILE.thrust_base}.",
        ),
    ],
    ids=["the written value", "another value"],
)
def test_each_thrust_base_report_is_logged_with_whether_it_confirms_the_write(
    adapter: CrazyflieAdapter,
    fake_cflib: FakeCflib,
    caplog: pytest.LogCaptureFixture,
    value: str,
    level: int,
    message: str,
) -> None:
    fake_cflib.reports_written_values = False
    adapter.connect()
    caplog.clear()

    with caplog.at_level(logging.INFO, logger=adapter_module.__package__):
        fake_cflib.report_parameter("posCtlPid.thrustBase", value)

    assert [(record.levelno, record.getMessage()) for record in caplog.records] == [(level, message)]


def test_a_take_off_after_the_drone_confirmed_the_thrust_base_does_not_warn(
    adapter: CrazyflieAdapter, caplog: pytest.LogCaptureFixture
) -> None:
    adapter.connect()

    assert take_off_logs(adapter, caplog) == []


@pytest.mark.parametrize("reports_the_write", [False, True], ids=["instead of the write", "after the write"])
def test_a_report_of_the_old_thrust_base_is_not_a_confirmation(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture, reports_the_write: bool
) -> None:
    """Only the latest report counts, and only the drone profile's thrust base confirms: a parameter read can report
    the old value."""
    fake_cflib.reports_written_values = reports_the_write
    adapter.connect()
    fake_cflib.report_parameter("posCtlPid.thrustBase", "36000")

    assert take_off_logs(adapter, caplog) == [UNCONFIRMED_TAKE_OFF_WARNING]


@pytest.mark.parametrize(
    "error",
    [KeyError("posCtlPid.thrustBase not in param TOC"), AttributeError("posCtlPid.thrustBase is read-only!")],
    ids=["missing", "read-only"],
)
def test_a_thrust_base_the_firmware_cannot_write_is_warned_and_the_drone_still_flies(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture, error: Exception
) -> None:
    """A missing write never stops a flight (ADR-0061)."""
    fake_cflib.thrust_base_error = error

    with caplog.at_level(logging.WARNING, logger=adapter_module.__package__):
        adapter.connect()

    assert thrust_base_logs(caplog) == ["Thrust base not sent: the firmware can't write it."]
    assert take_off_logs(adapter, caplog) == [UNCONFIRMED_TAKE_OFF_WARNING]
    fake_cflib.link.cf.send_packet.assert_called_once()


def test_a_thrust_base_write_after_the_link_is_lost_says_the_link_is_closed(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture
) -> None:
    fake_cflib.on_reset_estimate = fake_cflib.lose_the_link  # the write just before the thrust base's

    with (
        caplog.at_level(logging.WARNING, logger=adapter_module.__package__),
        pytest.raises(ConnectionError, match=LOST_LINK_ERROR),
    ):
        adapter.connect()

    assert thrust_base_logs(caplog) == ["Thrust base not sent: the link is closed."]


def test_connecting_again_needs_a_new_report_of_the_thrust_base(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture
) -> None:
    adapter.disconnect(adapter.connect())  # the drone reports the thrust base
    fake_cflib.reports_written_values = False
    adapter.connect()

    assert take_off_logs(adapter, caplog) == [UNCONFIRMED_TAKE_OFF_WARNING]


def test_the_thrust_base_report_never_raises_on_cflibs_receive_thread(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture
) -> None:
    """An exception there would block every later parameter write in cflib."""
    adapter.connect()

    fake_cflib.report_parameter("posCtlPid.thrustBase", "not a number")  # raises what the adapter's callback raises

    assert take_off_logs(adapter, caplog) == [UNCONFIRMED_TAKE_OFF_WARNING]


# --- The velocity cap (ADR-0126) ----------------------------------------------------

UNCONFIRMED_CAP_WARNING = "Taking off without a confirmed velocity cap: moves may be faster than planned."


def take_off_cap_logs(adapter: CrazyflieAdapter, caplog: pytest.LogCaptureFixture) -> list[str]:
    adapter.take_snapshot(0.0)
    caplog.clear()
    with caplog.at_level(logging.WARNING, logger=adapter_module.__package__):
        adapter.send(StartTakeOff(0.4))
    return [record.getMessage() for record in caplog.records if "velocity cap" in record.getMessage().lower()]


def test_connecting_writes_the_velocity_cap_on_all_three_axes(adapter: CrazyflieAdapter, fake_cflib: FakeCflib) -> None:
    adapter.connect()

    assert fake_cflib.velocity_cap_writes == dict.fromkeys(VELOCITY_CAP_PARAMETERS, 0.5)


def test_taking_over_leaves_the_velocity_cap_as_it_is(
    taking_over_adapter: CrazyflieAdapter, fake_cflib: FakeCflib
) -> None:
    fake_cflib.samples["state"]["supervisor.info"] = FLYING

    taking_over_adapter.connect()

    assert fake_cflib.velocity_cap_writes == {}


@pytest.mark.parametrize("velocity_cap", [0.5, 0.4], ids=["exact in 32 bits", "rounded in 32 bits"])
def test_a_take_off_after_the_drone_confirmed_the_velocity_cap_does_not_warn(
    fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture, velocity_cap: float
) -> None:
    profile = replace(DRONE_PROFILE, velocity_cap=velocity_cap)
    adapter = crazyflie_adapter_with_defaults(StreamingSimClock(fake_cflib, start=10.0), drone_profile=profile)
    adapter.connect()

    assert take_off_cap_logs(adapter, caplog) == []


@pytest.mark.parametrize("name", VELOCITY_CAP_PARAMETERS)
def test_a_take_off_warns_when_one_axis_reports_another_velocity_cap(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture, name: str
) -> None:
    adapter.connect()
    fake_cflib.report_parameter(name, "1.0")

    assert take_off_cap_logs(adapter, caplog) == [UNCONFIRMED_CAP_WARNING]
    fake_cflib.link.cf.send_packet.assert_called_once()  # only a log line: it never refuses


def test_a_velocity_cap_the_firmware_cannot_write_is_warned_and_the_drone_still_flies(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture
) -> None:
    fake_cflib.velocity_cap_error = KeyError("not in param TOC")
    with caplog.at_level(logging.WARNING, logger=adapter_module.__package__):
        adapter.connect()

    assert [record.getMessage() for record in caplog.records if "Velocity cap" in record.getMessage()] == [
        f"Velocity cap on {axis} not sent: the firmware can't write it." for axis in "xyz"
    ]
    assert take_off_cap_logs(adapter, caplog) == [UNCONFIRMED_CAP_WARNING]
    fake_cflib.link.cf.send_packet.assert_called_once()


@pytest.mark.parametrize("is_all_well", [True, False], ids=["no warning applies", "all three apply"])
def test_a_take_off_logs_every_warning_that_applies_and_no_others(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture, is_all_well: bool
) -> None:
    limit = DRONE_PROFILE.low_light_image_quality
    image_quality = limit if is_all_well else limit - 1
    fake_cflib.reports_written_values = is_all_well  # the thrust base and the velocity cap
    adapter.connect()
    fake_cflib.send("diagnostic", {**fake_cflib.samples["diagnostic"], "motion.squal": float(image_quality)})
    adapter.take_snapshot(0.0)
    caplog.clear()

    with caplog.at_level(logging.WARNING, logger=adapter_module.__package__):
        adapter.send(StartTakeOff(0.4))

    all_three = [
        f"Low light: the Flow deck's image quality is {image_quality} (under {limit}). "
        "The take-off may drift sideways until flow arrives.",
        UNCONFIRMED_TAKE_OFF_WARNING,
        UNCONFIRMED_CAP_WARNING,
    ]
    assert [record.getMessage() for record in caplog.records] == ([] if is_all_well else all_three)


def test_a_take_offs_warnings_are_logged_before_its_first_command(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture
) -> None:
    # So a send that hangs or raises can't lose them.
    fake_cflib.reports_written_values = False
    adapter.connect()
    adapter.take_snapshot(0.0)
    caplog.clear()
    fake_cflib.link.cf.send_packet.side_effect = ConnectionError("the send broke")

    with pytest.raises(ConnectionError, match="the send broke"):
        adapter.send(StartTakeOff(0.4))

    warnings = [record.getMessage() for record in caplog.records if record.levelno == logging.WARNING]
    assert warnings == [UNCONFIRMED_TAKE_OFF_WARNING, UNCONFIRMED_CAP_WARNING]


# --- The controller block and the take-off block (ADR-0063, ADR-0065) -------------------

TICK = 0.05
WORK_TIME = 0.02
"""Seconds of a tick's work time before its commands: a time read from the clock then would be this much late."""


def test_connect_does_not_wait_for_the_controller_block(adapter: CrazyflieAdapter, fake_cflib: FakeCflib) -> None:
    # It's for the debug log only, not telemetry (ADR-0063).
    fake_cflib.silent_blocks.add("controller")

    adapter.connect()

    assert missing_telemetry(adapter) == []
    assert fake_cflib.log_block_periods_ms["controller"] == 100


def test_only_the_controller_block_fetches_its_variables_as_fp16(fake_cflib: FakeCflib) -> None:
    """10 floats in 20 bytes (ADR-0063); every other variable comes as the type the drone stores."""
    fake_cflib.parameters["deck.bcMultiranger"] = "1"
    adapter = crazyflie_adapter_with_defaults(StreamingSimClock(fake_cflib, start=10.0), is_take_off_log_enabled=True)

    adapter.connect()

    for name in fake_cflib.log_block_names:
        fetched_as = {fetch_as for _, fetch_as in fake_cflib.variables_fetched(name)}
        assert fetched_as == ({"FP16"} if name == "controller" else {None}), name


def test_with_every_block_the_drones_limits_hold(fake_cflib: FakeCflib) -> None:
    """The firmware takes up to 16 log blocks and 128 variables, and cflib raises past either."""
    fake_cflib.parameters["deck.bcMultiranger"] = "1"
    adapter = crazyflie_adapter_with_defaults(StreamingSimClock(fake_cflib, start=10.0), is_take_off_log_enabled=True)

    adapter.connect()

    assert len(fake_cflib.log_block_names) <= 16
    assert sum(len(fake_cflib.variables_fetched(name)) for name in fake_cflib.log_block_names) <= 128


FIRST_TICK_AFTER_CONNECT = 0.5
"""Seconds from the end of connect to the first tick in the take-off block's tests: a run counted from connect would end
this much before one counted from the first tick."""


def tick_at(adapter: CrazyflieAdapter, clock: SimClock, time: float) -> None:
    """The snapshot of a tick at `time`."""
    clock.sleep_until(time)
    adapter.take_snapshot(TICK)


def connected_with_the_take_off_log(fake_cflib: FakeCflib) -> tuple[CrazyflieAdapter, StreamingSimClock, float]:
    """A connected adapter with the take-off log after its first tick, its clock, and when the take-off block's run from
    connect ends: it counts from the first tick (ADR-0065, ADR-0104)."""
    clock = StreamingSimClock(fake_cflib, start=10.0)
    adapter = crazyflie_adapter_with_defaults(clock, is_take_off_log_enabled=True)
    adapter.connect()
    first_tick_at = clock.now() + FIRST_TICK_AFTER_CONNECT
    tick_at(adapter, clock, first_tick_at)
    return adapter, clock, first_tick_at + LOG_PERIODS.take_off_block_duration


def take_off_block_events(fake_cflib: FakeCflib) -> list[str]:
    return [event for event in fake_cflib.events if event in {"start take_off", "stop take_off"}]


def test_with_the_take_off_log_the_take_off_block_is_created_last_in_connect(fake_cflib: FakeCflib) -> None:
    """After the wait for the first telemetry, so it starts just before the first tick, which its run counts from
    (ADR-0065, ADR-0104)."""
    adapter = crazyflie_adapter_with_defaults(StreamingSimClock(fake_cflib, start=10.0), is_take_off_log_enabled=True)
    missing_at_its_packets: list[list[str]] = []

    def record_what_is_missing() -> None:
        if fake_cflib.is_running("take_off"):
            missing_at_its_packets.append(missing_telemetry(adapter))

    fake_cflib.before_each_packet = record_what_is_missing

    adapter.connect()

    assert fake_cflib.log_block_names[-1] == "take_off"
    assert fake_cflib.events[-1] == "start take_off"
    assert missing_at_its_packets == [[]]  # one packet, its first, after every telemetry value has arrived
    assert fake_cflib.log_block_periods_ms["take_off"] == 10


def test_the_tick_stops_the_take_off_block_once_its_run_from_connect_is_over(fake_cflib: FakeCflib) -> None:
    """The run counts from the first tick, not the create request (ADR-0065, ADR-0104)."""
    adapter, clock, run_ends = connected_with_the_take_off_log(fake_cflib)

    tick_at(adapter, clock, run_ends - TICK)
    events_before_the_end = take_off_block_events(fake_cflib)
    tick_at(adapter, clock, run_ends)
    events_at_the_end = take_off_block_events(fake_cflib)
    tick_at(adapter, clock, run_ends + TICK)

    assert events_before_the_end == ["start take_off"]
    assert events_at_the_end == ["start take_off", "stop take_off"]
    assert take_off_block_events(fake_cflib) == ["start take_off", "stop take_off"]  # once


def test_the_take_off_block_is_never_stopped_before_the_drone_confirms_its_start(fake_cflib: FakeCflib) -> None:
    """cflib sends the start only once the drone confirms the create: a stop sent earlier would arrive first."""
    fake_cflib.silent_blocks.add("take_off")  # no confirmation
    adapter, clock, run_ends = connected_with_the_take_off_log(fake_cflib)

    tick_at(adapter, clock, run_ends)
    tick_at(adapter, clock, run_ends + 1.0)
    events_while_unconfirmed = take_off_block_events(fake_cflib)
    fake_cflib.confirm_start("take_off")
    tick_at(adapter, clock, run_ends + 1.0 + TICK)

    assert events_while_unconfirmed == ["start take_off"]
    assert take_off_block_events(fake_cflib) == ["start take_off", "stop take_off"]


def test_a_take_off_while_the_take_off_block_runs_restarts_its_run_with_no_packet(fake_cflib: FakeCflib) -> None:
    adapter, clock, run_ends = connected_with_the_take_off_log(fake_cflib)
    tick_at(adapter, clock, run_ends - 1.0)  # the take-off's tick

    adapter.send(StartTakeOff(0.4))
    tick_at(adapter, clock, run_ends)  # the run that starts at connect would stop here alone
    tick_at(adapter, clock, run_ends + 1.0 - TICK)
    events_before_the_end = take_off_block_events(fake_cflib)
    tick_at(adapter, clock, run_ends + 1.0)

    assert events_before_the_end == ["start take_off"]  # only the create's
    assert take_off_block_events(fake_cflib) == ["start take_off", "stop take_off"]


def test_a_take_off_after_the_run_starts_the_take_off_block_again_after_its_own_commands(
    fake_cflib: FakeCflib,
) -> None:
    """One start packet, after the initial climb's first setpoint: the drone kept the block (ADR-0065)."""
    adapter, clock, run_ends = connected_with_the_take_off_log(fake_cflib)
    tick_at(adapter, clock, run_ends)  # stops it

    def record_the_packet(packet: object) -> None:
        fake_cflib.events.append("send packet")

    fake_cflib.link.cf.send_packet.side_effect = record_the_packet
    take_off_time = run_ends + 3.0
    tick_at(adapter, clock, take_off_time)  # the take-off's tick
    clock.sleep_until(take_off_time + WORK_TIME)  # its work time: the run still counts from its snapshot (ADR-0104)

    adapter.send(StartTakeOff(0.4))
    events_of_the_take_off = fake_cflib.events[-2:]
    tick_at(adapter, clock, take_off_time + LOG_PERIODS.take_off_block_duration - TICK)
    events_before_the_end = take_off_block_events(fake_cflib)
    tick_at(adapter, clock, take_off_time + LOG_PERIODS.take_off_block_duration)

    assert events_of_the_take_off == ["send packet", "start take_off"]
    assert events_before_the_end == ["start take_off", "stop take_off", "start take_off"]
    assert take_off_block_events(fake_cflib) == ["start take_off", "stop take_off"] * 2


@pytest.mark.parametrize("is_confirmed", [True, False], ids=["start confirmed", "start not confirmed"])
def test_disconnecting_stops_the_take_off_block_before_anything_it_waits_for(
    fake_cflib: FakeCflib, is_confirmed: bool
) -> None:
    """No tick runs any more, so nothing else would stop the block (ADR-0065)."""
    if not is_confirmed:
        fake_cflib.silent_blocks.add("take_off")
    adapter, _clock, _run_ends = connected_with_the_take_off_log(fake_cflib)
    fake_cflib.mark_calls()

    adapter.disconnect(end_flight_with_motor_stop(FLIGHT_STARTED, 10.0))

    calls = fake_cflib.call_names_since_mark()
    assert calls.index("log_block_take_off.stop") < calls.index("cf.param.set_value")  # the silence, then its wait


# --- A lost link (ADR-0084) -----------------------------------------------------------


def test_connect_listens_for_a_lost_link_before_the_link_opens(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib
) -> None:
    adapter.connect()

    calls = [name for name, _, _ in fake_cflib.link.mock_calls]
    assert calls.index("cf.connection_lost.add_callback") < calls.index("open_link")


def test_a_lost_link_is_logged_once_as_an_error_and_the_next_call_raises(
    adapter: CrazyflieAdapter, fake_cflib: FakeCflib, caplog: pytest.LogCaptureFixture
) -> None:
    adapter.connect()

    with caplog.at_level(logging.ERROR, logger=adapter_module.__package__):
        fake_cflib.lose_the_link()

    assert [record.getMessage() for record in caplog.records if record.levelno >= logging.ERROR] == [LOST_LINK_ERROR]
    with pytest.raises(ConnectionError, match=LOST_LINK_ERROR):
        adapter.take_snapshot(0.05)


# --- A link lost while connecting (ADR-0095) ------------------------------------------


def adapter_with_every_block(fake_cflib: FakeCflib, clock: SimClock) -> CrazyflieAdapter:
    """An adapter whose connect makes every cflib call it can: with the Multi-ranger's block and the take-off block."""
    fake_cflib.parameters["deck.bcMultiranger"] = "1"
    return crazyflie_adapter_with_defaults(clock, is_take_off_log_enabled=True)


def described_call(name: str, args: tuple[object, ...], kwargs: dict[str, object]) -> str:
    """A cflib call as `name(arguments)`, with `...` for arguments that are mocks or callbacks."""
    if kwargs or not all(isinstance(arg, str | int | float | None) for arg in args):
        return f"{name}(...)"
    return f"{name}({', '.join(repr(arg) for arg in args)})"


def list_the_cflib_calls_once_the_link_is_open() -> list[tuple[int, str]] | Exception:
    """Each cflib call a connect with every block makes once the link is open, against the fake: its index in
    `link.mock_calls`, and the call. Or the error that stopped the listing."""
    with pytest.MonkeyPatch.context() as monkeypatch:
        fake = install_fake_cflib(monkeypatch)
        try:
            adapter_with_every_block(fake, StreamingSimClock(fake, start=10.0)).connect()
            calls = [described_call(name, args, kwargs) for name, args, kwargs in fake.link.mock_calls]
            after_the_link_opens = calls.index("open_link()") + 1
        except Exception as error:  # noqa: BLE001  # raised again by test_a_connect_with_every_block_is_listed
            return error
        finally:
            fake.stop()
    return list(enumerate(calls))[after_the_link_opens:]


LISTED_CALLS = list_the_cflib_calls_once_the_link_is_open()
"""Listed when the tests are collected, so a new cflib call in connect() is covered with no new test. An error while
listing fails one test, not the whole run's collection."""
CALLS_ONCE_THE_LINK_IS_OPEN = [] if isinstance(LISTED_CALLS, Exception) else LISTED_CALLS


def test_a_connect_with_every_block_is_listed() -> None:
    """Without the list, the two tests that take their cases from it have none."""
    if isinstance(LISTED_CALLS, Exception):
        raise LISTED_CALLS


def call_index(call: str) -> int:
    """The index of the first of CALLS_ONCE_THE_LINK_IS_OPEN that is `call`."""
    return next(index for index, listed in CALLS_ONCE_THE_LINK_IS_OPEN if listed == call)


@pytest.mark.parametrize(
    ("lost_before", "call"),
    CALLS_ONCE_THE_LINK_IS_OPEN,
    ids=[f"{index} {call}" for index, call in CALLS_ONCE_THE_LINK_IS_OPEN],
)
def test_a_link_lost_before_any_cflib_call_of_connect_once_the_link_is_open_ends_the_run_with_the_lost_links_error(
    fake_cflib: FakeCflib, lost_before: int, call: str
) -> None:
    """connect() raises it, after the link close (ADR-0095). A loss after its last step that would notice it is raised
    by the first snapshot instead (ADR-0086)."""
    clock = StreamingSimClock(fake_cflib, start=10.0)
    adapter = adapter_with_every_block(fake_cflib, clock)
    fake_cflib.lose_the_link_before_call(lost_before, clock)
    has_connected = False

    def connect_then_take_the_first_snapshot() -> None:
        nonlocal has_connected
        adapter.connect()
        has_connected = True
        adapter.take_snapshot(TICK)

    with pytest.raises(ConnectionError, match=LOST_LINK_ERROR) as raised:
        connect_then_take_the_first_snapshot()

    assert fake_cflib.lost_at == lost_before  # the fake's count of calls agrees with link.mock_calls
    name, args, kwargs = fake_cflib.link.mock_calls[lost_before]
    assert described_call(name, args, kwargs) == call  # so the link was lost just before the call its ID names
    # The cleanup may raise the lost link's error while the failed step's error is being handled, but never a second
    # time while the lost link's own is.
    assert not isinstance(raised.value.__context__, ConnectionError)
    if not has_connected:
        calls = fake_cflib.call_names_since_mark()  # with no mark, all of them
        assert (
            calls.count("close_link") + calls.count("cf.disconnected.call") == 1
        )  # the full close, or the radio link's
        assert_no_link_left_to_close(adapter, fake_cflib)  # connect() raised it only after the link close


@pytest.mark.parametrize(
    ("lost_before", "step_error"),
    [
        ("wait_for_params()", TimeoutError),  # the wait never ends, so its time limit ends it (ADR-0029)
        ("cf.param.get_value('deck.bcFlow2')", RuntimeError),  # the Flow deck check reads it as no deck
        ("cf.log.add_config(...)", AttributeError),  # the state block isn't added, so its start raises
    ],
    ids=["reading the parameters", "the Flow deck check", "the first log block"],
)
def test_the_lost_links_error_from_connect_is_raised_while_handling_the_failed_steps_error(
    fake_cflib: FakeCflib, lost_before: str, step_error: type[Exception]
) -> None:
    """So the traceback shows the step's error first, and not as the lost link's cause (ADR-0095)."""
    clock = StreamingSimClock(fake_cflib, start=10.0)
    adapter = adapter_with_every_block(fake_cflib, clock)
    fake_cflib.lose_the_link_before_call(call_index(lost_before), clock)

    with pytest.raises(ConnectionError, match=LOST_LINK_ERROR) as raised:
        adapter.connect()

    assert isinstance(raised.value.__context__, step_error)
    assert raised.value.__cause__ is None
    assert not raised.value.__suppress_context__


@pytest.mark.parametrize(
    "lost_before",
    [index for index, _ in CALLS_ONCE_THE_LINK_IS_OPEN],
    ids=[f"{index} {call}" for index, call in CALLS_ONCE_THE_LINK_IS_OPEN],
)
def test_connect_closes_a_link_lost_before_any_cflib_call_before_it_raises_the_lost_links_error(
    fake_cflib: FakeCflib, lost_before: int
) -> None:
    """An interrupt signal during the link close shows which error was being handled then: Python keeps it as the
    interrupt's `__context__`. It's the failed step's error, or the lost link's if a wait raised that, with no other
    error behind it (ADR-0095)."""
    clock = StreamingSimClock(fake_cflib, start=10.0)
    adapter = adapter_with_every_block(fake_cflib, clock)
    fake_cflib.lose_the_link_before_call(lost_before, clock)
    fake_cflib.link.close_link.side_effect = KeyboardInterrupt  # the full close
    fake_cflib.link.cf.disconnected.call.side_effect = KeyboardInterrupt  # the close of the radio link only
    handled_at_the_close: BaseException | None = None

    try:
        adapter.connect()
    except KeyboardInterrupt as interrupt:
        handled_at_the_close = interrupt.__context__
        assert handled_at_the_close is not None
    else:
        with pytest.raises(ConnectionError, match=LOST_LINK_ERROR):
            adapter.take_snapshot(TICK)  # lost too late for connect() to notice, so it closed nothing

    if isinstance(handled_at_the_close, ConnectionError):
        assert handled_at_the_close.__context__ is None


def test_a_lost_link_that_a_wait_of_connect_raises_is_passed_on_as_it_is(fake_cflib: FakeCflib) -> None:
    """Not raised a second time while handling the first (ADR-0095)."""
    clock = StreamingSimClock(fake_cflib, start=10.0)
    adapter = adapter_with_every_block(fake_cflib, clock)
    # The state block is added, so its start does nothing, and the wait for the drone's status raises.
    fake_cflib.lose_the_link_before_call(call_index("log_block_state.start()"), clock)

    with pytest.raises(ConnectionError, match=LOST_LINK_ERROR) as raised:
        adapter.connect()

    assert raised.value.__context__ is None


def test_the_interrupt_signal_after_a_lost_link_gets_through_and_closes_the_link(fake_cflib: FakeCflib) -> None:
    """Never replaced by the lost link's error (ADR-0094, ADR-0095)."""
    clock = StreamingSimClock(fake_cflib, start=10.0)
    adapter = adapter_with_every_block(fake_cflib, clock)
    fake_cflib.lose_the_link_before_call(call_index("cf.param.get_value('deck.bcFlow2')"), clock)
    fake_cflib.link.cf.param.get_value.side_effect = KeyboardInterrupt  # it arrives during the Flow deck check

    with pytest.raises(KeyboardInterrupt):
        adapter.connect()

    assert_no_link_left_to_close(adapter, fake_cflib)
    with pytest.raises(ConnectionError, match=LOST_LINK_ERROR):
        adapter.take_snapshot(TICK)  # the link was lost, and the adapter knows it
