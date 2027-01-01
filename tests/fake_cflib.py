"""A fake cflib for every test of the Crazyflie adapter (ADR-0106, ADR-0107).

pytest's monkeypatch swaps the adapter's cflib classes for the fake's for one test, then puts the real ones back.
"""

import copy
import struct
import threading
from collections.abc import Callable
from unittest.mock import MagicMock, call

import pytest

from crazyflie_behavior.drone.crazyflie import link as link_module
from crazyflie_behavior.drone.crazyflie import log_blocks as log_blocks_module
from crazyflie_behavior.timing.clock import SimClock

VELOCITY_CAP_PARAMETERS = ("posCtlPid.xVelMax", "posCtlPid.yVelMax", "posCtlPid.zVelMax")

FIRST_SAMPLES: dict[str, dict[str, float]] = {
    "state": {
        "stateEstimate.x": 0.0,
        "stateEstimate.y": 0.0,
        "stateEstimate.z": 0.0,
        "stateEstimate.vx": 0.0,
        "stateEstimate.vy": 0.0,
        "stateEstimate.vz": 0.0,
        "supervisor.info": 0.0,
    },
    "battery": {"pm.vbat": 4.0},
    "down": {"range.zrange": 20.0, "kalman.varPX": 1e-4, "kalman.varPY": 1e-4},
    "diagnostic": {
        "stateEstimate.roll": 0.0,
        "stateEstimate.pitch": 0.0,
        "stateEstimate.yaw": 0.0,
        "motor.m1": 0.0,
        "motor.m2": 0.0,
        "motor.m3": 0.0,
        "motor.m4": 0.0,
        "motion.squal": 80.0,
        "motion.shutter": 3000.0,
        "pm.vbatMV": 4000.0,
    },
    "multiranger": {
        "range.front": 8000.0,
        "range.back": 8000.0,
        "range.left": 8000.0,
        "range.right": 8000.0,
        "range.up": 8000.0,
    },
    "controller": {
        "pid_attitude.roll_outI": 0.0,
        "pid_attitude.pitch_outI": 0.0,
        "pid_rate.roll_outI": 0.0,
        "pid_rate.pitch_outI": 0.0,
        "controller.cmd_roll": 0.0,
        "controller.cmd_pitch": 0.0,
        "controller.roll": 0.0,
        "controller.pitch": 0.0,
        "gyro.x": 0.0,
        "gyro.y": 0.0,
    },
    "take_off": {
        "stateEstimate.roll": 0.0,
        "stateEstimate.pitch": 0.0,
        "stateEstimate.yaw": 0.0,
        "motor.m1": 0.0,
        "motor.m2": 0.0,
        "motor.m3": 0.0,
        "motor.m4": 0.0,
    },
}
"""Each log block's first sample, as cflib delivers it."""
PAST_EVERY_TIME_LIMIT = 3600.0
"""Seconds: longer than any time limit of connect()."""
LOST_LINK_ERROR = "The radio link to the drone was lost: Too many packets lost"
"""The adapter's error for the fake's lost link."""


def cflib_mock_class(before_each_call: Callable[[], None]) -> type[MagicMock]:
    """A MagicMock class whose mocks, their attributes and return values included, run `before_each_call` first on
    every call, magic methods such as `bool()` too."""

    class CflibMock(MagicMock):
        def __call__(self, *args: object, **kwargs: object) -> object:
            before_each_call()
            return super().__call__(*args, **kwargs)

    return CflibMock


class FakeCflib:
    """Stands in for cflib: records what the adapter asked for.

    Each log block sends one sample when it starts, like a drone's first
    packet: at once, after `first_sample_delay` seconds, or never for blocks
    in `silent_blocks`. A real drone keeps streaming, and connect() relies on
    that after it swaps the telemetry buffer (ADR-0038): `stream_samples()`
    sends every started block's sample again, and with a delay the blocks keep
    streaming on a thread. A block's `started` is True from its start, as if the
    drone confirmed it at once, until its stop; silent blocks confirm only when a
    test calls `confirm_start()`.

    `lose_the_link()` loses the link the way cflib does, at any moment or just
    before a given call (ADR-0095).
    """

    def __init__(self) -> None:
        self.is_link_lost = False
        self._calls_made = 0
        self._lose_the_link_before: int | None = None
        """The index in `link.mock_calls` of the call the link is lost just before, when set."""
        self.lost_at: int | None = None
        """The index in `link.mock_calls` of the call the link was lost just before, once lost that way."""
        self._clock: SimClock | None = None
        """The sim clock a cflib wait that never ends lets time pass on, after a lost link."""
        self._added_block_ids: set[int] = set()
        """The `id()` of each log block cflib added. A block passed to `add_config` after a lost link isn't here:
        cflib leaves it without a Crazyflie."""
        self._mock_class = cflib_mock_class(self._before_each_call)
        self.link = self._mock_class()
        """The SyncCrazyflie: open_link, close_link, and the Crazyflie as .cf. Its `mock_calls` holds every cflib call,
        the log blocks' included, in order, but not the calls on cflib's classes, which `root` adds."""
        self.root = MagicMock(name="cflib")
        """cflib's classes. Its `mock_calls` holds every call `link` holds, and the calls on the classes, in order.
        A plain mock, so it counts no calls: its children are made from its class, and a call `link.mock_calls`
        doesn't hold must not count toward losing the link before a call (ADR-0107)."""
        self.root.SyncCrazyflie.return_value = self.link
        self.root.Crazyflie.return_value = self.link.cf  # one object, as in cflib
        self.root.LogConfig.side_effect = self.make_log_block
        self.radio_link = self.link.cf.link
        """The Crazyflie's radio link: closing it is what a safe link close does (ADR-0038)."""
        self.sync_crazyflie_class = self.root.SyncCrazyflie
        """cflib's SyncCrazyflie class: called with the URI and the Crazyflie, it returns `link`."""
        self.crazyflie_class = self.root.Crazyflie
        """cflib's Crazyflie class: called with the cache directory, it returns `link.cf`."""
        self.parameters = {"deck.bcFlow2": "1", "deck.bcMultiranger": "0"}
        """Parameter values as cflib returns them (strings). Missing means the
        firmware doesn't know the parameter, so cflib raises KeyError."""
        self.link.cf.param.get_value.side_effect = self.get_parameter
        self.link.wait_for_params.side_effect = self._wait_for_params
        self.link.cf.log.add_config.side_effect = self._add_config
        self.events: list[str] = []
        """What happened, in order: "start <block>", "stop <block>", "reset estimate" and "write thrust base"."""
        self.link.cf.param.set_value.side_effect = self._record_a_parameter_write
        self.reset_estimate_error: BaseException | None = None
        """Raised by the estimate reset's parameter write, when set."""
        self.on_reset_estimate: Callable[[], None] | None = None
        """Called by the estimate reset's parameter write, when set: what the drone does then."""
        self.thrust_base_error: BaseException | None = None
        """Raised by the thrust base's parameter write, when set."""
        self.velocity_cap_error: BaseException | None = None
        """Raised by each of the velocity cap's parameter writes, when set."""
        self.velocity_cap_writes: dict[str, object] = {}
        self.reports_written_values = True
        """Whether the drone reports each written value back, as it does when a write arrives."""
        self.parameter_callbacks: dict[str, list[Callable[[str, str], None]]] = {}
        """Update callbacks by parameter name, called with each value the drone reports, as text."""
        self.link.cf.param.add_update_callback.side_effect = self._add_parameter_callback
        self.samples = copy.deepcopy(FIRST_SAMPLES)
        """Each block's sample. A test can change one before it's sent."""
        self.timestamp_ms = 1000
        """Each packet's timestamp on the drone's clock, in milliseconds."""
        self.before_each_packet: Callable[[], None] = lambda: None
        """Runs just before each packet is sent: a fake drone that moves writes its samples and timestamp here."""
        self.log_block_names: list[str] = []
        self.log_block_periods_ms: dict[str, int] = {}
        self._log_blocks: dict[str, MagicMock] = {}
        self._log_block_callbacks: dict[str, list[Callable[[int, dict[str, float], object], None]]] = {}
        self.silent_blocks: set[str] = set()
        self.muted_blocks: set[str] = set()
        """Blocks the drone stops streaming, so their latest values age: `stream_samples()` and the streaming thread
        skip them. `send()` still sends one packet."""
        self.first_sample_delay = 0.0
        """Seconds; above zero, the blocks stream from a thread after this delay."""
        self._started_blocks: dict[str, tuple[MagicMock, list[Callable[[int, dict[str, float], object], None]]]] = {}
        self._stopped = threading.Event()
        self._calls_mark = 0
        """The length of `link.mock_calls` when `mark_calls()` last ran."""

    def mark_calls(self) -> None:
        """Mark where the calls a test checks start, such as the end of connect(). In place of `reset_mock()`, which
        would stop the fake losing the link before a call (ADR-0107)."""
        self._calls_mark = len(self.link.mock_calls)

    def call_names_since_mark(self) -> list[str]:
        """Every cflib call's name since the mark, in order, such as "cf.supervisor.send_arming_request"."""
        return [name for name, _, _ in self.link.mock_calls[self._calls_mark :]]

    def calls_since_mark(self, name: str) -> list[object]:
        """The calls to `name` since the mark, in order, each as a `unittest.mock.call` of its arguments."""
        return [call(*args, **kwargs) for n, args, kwargs in self.link.mock_calls[self._calls_mark :] if n == name]

    def get_parameter(self, name: str) -> str:
        if self.is_link_lost:
            raise KeyError(name)  # cflib empties the values once the link is lost (facts register)
        return self.parameters[name]

    def lose_the_link(self) -> None:
        """Lose the link the way cflib does (facts register): the link goes to None, the parameters and log blocks
        stop working, then the disconnected callbacks run, and the connection_lost ones last."""
        uri = "radio://0/80/2M/E7E7E7E7E7"
        self.link.cf.link = None
        self.is_link_lost = True
        for added in self.link.cf.disconnected.add_callback.call_args_list:
            added.args[0](uri)
        for added in self.link.cf.connection_lost.add_callback.call_args_list:
            added.args[0](uri, "Too many packets lost")

    def lose_the_link_before_call(self, index: int, clock: SimClock) -> None:
        """Lose the link just before the call at `index` in `link.mock_calls`. A cflib wait that never ends after it
        lets time pass on `clock`, past every time limit."""
        self._lose_the_link_before = index
        self._clock = clock

    def _before_each_call(self) -> None:
        if self._calls_made == self._lose_the_link_before:
            self.lost_at = len(self.link.mock_calls)  # the index of the call about to be made
            self.lose_the_link()
        self._calls_made += 1

    def _wait_for_params(self) -> None:
        if self.is_link_lost:
            # cflib's wait never ends once the link is lost (facts register).
            if self._clock is None:
                # pytest.fail gets through connect()'s cleanup, which reports an AssertionError as the lost link.
                pytest.fail("lose_the_link_before_call() sets the clock")
            self._clock.advance(PAST_EVERY_TIME_LIMIT)
            self._stopped.wait(timeout=10.0)

    def _add_config(self, block: MagicMock) -> None:
        if not self.is_link_lost:  # cflib adds no block once the link is lost (facts register)
            self._added_block_ids.add(id(block))

    @property
    def reset_count(self) -> int:
        return self.events.count("reset estimate")

    def report_parameter(self, name: str, value: str) -> None:
        """The drone reports a parameter's value."""
        for callback in self.parameter_callbacks.get(name, []):
            callback(name, value)

    def _add_parameter_callback(self, group: str, name: str, cb: Callable[[str, str], None]) -> None:
        self.parameter_callbacks.setdefault(f"{group}.{name}", []).append(cb)

    def _record_a_parameter_write(self, name: str, value: object) -> None:
        if self.is_link_lost:
            raise KeyError(name)  # cflib empties the parameter list once the link is lost (facts register)
        if name == "kalman.resetEstimation":
            if self.reset_estimate_error is not None:
                raise self.reset_estimate_error
            assert value == 1
            self.events.append("reset estimate")
            if self.on_reset_estimate is not None:
                self.on_reset_estimate()
        elif name == "posCtlPid.thrustBase":
            if self.thrust_base_error is not None:
                raise self.thrust_base_error
            self.events.append(f"write thrust base {value}")
        elif name in VELOCITY_CAP_PARAMETERS:
            if self.velocity_cap_error is not None:
                raise self.velocity_cap_error
            self.velocity_cap_writes[name] = value
            value = struct.unpack("<f", struct.pack("<f", value))[0]  # the drone keeps it in 32 bits
        if self.reports_written_values:
            self.report_parameter(name, str(value))

    def make_log_block(self, name: str, period_in_ms: int) -> MagicMock:
        self.log_block_names.append(name)
        self.log_block_periods_ms[name] = period_in_ms
        block = self._mock_class()
        self.link.attach_mock(block, f"log_block_{name}")  # its calls land in link.mock_calls, in order with the rest
        block.started = False
        callbacks: list[Callable[[int, dict[str, float], object], None]] = []
        self._log_blocks[name] = block
        self._log_block_callbacks[name] = callbacks
        block.data_received_cb.add_callback.side_effect = callbacks.append
        block.start.side_effect = lambda: self._start_block(name, block, callbacks)
        block.stop.side_effect = lambda: self._stop_block(name, block)
        return block

    def variables_fetched(self, block_name: str) -> list[tuple[str, str | None]]:
        """Each variable added to the block, with the type it's fetched as."""
        added = self._log_blocks[block_name].add_variable.call_args_list
        return [(variable.args[0], variable.args[1]) for variable in added]

    def confirm_start(self, block_name: str) -> None:
        """The drone confirms the start of one of the `silent_blocks` at last, and the block streams from now on."""
        assert f"start {block_name}" in self.events, f"The {block_name} block hasn't been started"
        self.silent_blocks.remove(block_name)
        self._stream_block(block_name, self._log_blocks[block_name], self._log_block_callbacks[block_name])

    def is_running(self, block_name: str) -> bool:
        """Whether the block has started, as the drone confirmed, and not stopped since."""
        return block_name in self._started_blocks

    def stream_samples(self) -> None:
        """Send every started block's sample again, as a streaming drone does, except the muted ones."""
        for name in list(self._started_blocks):
            if name not in self.muted_blocks:
                self._send(name)

    def send(self, block_name: str, sample: dict[str, float] | None = None, *, timestamp_ms: int | None = None) -> None:
        """Send one packet of a started block now. `sample` and `timestamp_ms`, when given, replace the block's sample
        and the drone's clock from this packet on, as a drone's later packets would carry them."""
        assert block_name in self._started_blocks, f"The {block_name} block hasn't started"
        if sample is not None:
            self.samples[block_name] = dict(sample)
        if timestamp_ms is not None:
            self.timestamp_ms = timestamp_ms
        self._send(block_name)

    def stop(self) -> None:
        self._stopped.set()

    def _stop_block(self, name: str, block: MagicMock) -> None:
        if self.is_link_lost:
            return  # cflib's stop does nothing once the link is lost (facts register)
        self.events.append(f"stop {name}")
        block.started = False
        self._started_blocks.pop(name, None)

    def _send(self, name: str) -> None:
        if self.is_link_lost:
            return  # no packet arrives once the link is lost
        block, callbacks = self._started_blocks[name]
        self.before_each_packet()
        for callback in callbacks:
            callback(self.timestamp_ms, self.samples[name], block)

    def _start_block(
        self,
        name: str,
        block: MagicMock,
        callbacks: list[Callable[[int, dict[str, float], object], None]],
    ) -> None:
        if id(block) not in self._added_block_ids:
            # cflib's block has no Crazyflie until it's added (facts register).
            raise AttributeError("'NoneType' object has no attribute 'link'")
        if self.is_link_lost:
            return  # cflib's start does nothing once the link is lost (facts register)
        self.events.append(f"start {name}")
        if name not in self.silent_blocks:
            self._stream_block(name, block, callbacks)

    def _stream_block(
        self,
        name: str,
        block: MagicMock,
        callbacks: list[Callable[[int, dict[str, float], object], None]],
    ) -> None:
        block.started = True
        self._started_blocks[name] = (block, callbacks)
        if self.first_sample_delay > 0.0:

            def stream_after_the_delay() -> None:
                self._stopped.wait(self.first_sample_delay)
                while not self._stopped.is_set():
                    if name not in self.muted_blocks:
                        self._send(name)
                    self._stopped.wait(0.02)

            threading.Thread(target=stream_after_the_delay, daemon=True).start()
        else:
            self._send(name)


class StreamingSimClock(SimClock):
    """A sim clock after whose every wait the fake drone has streamed, as a real drone does meanwhile."""

    def __init__(self, fake_cflib: FakeCflib, start: float) -> None:
        super().__init__(start)
        self._fake_cflib = fake_cflib

    def sleep_until(self, deadline: float) -> None:
        super().sleep_until(deadline)
        self._fake_cflib.stream_samples()


def install_fake_cflib(monkeypatch: pytest.MonkeyPatch) -> FakeCflib:
    """A fake cflib in place of the adapter's cflib classes, until `monkeypatch` puts them back."""
    fake = FakeCflib()
    monkeypatch.setattr(link_module.cflib.crtp, "init_drivers", MagicMock())
    monkeypatch.setattr(link_module, "SyncCrazyflie", fake.sync_crazyflie_class)
    monkeypatch.setattr(link_module, "Crazyflie", fake.crazyflie_class)
    monkeypatch.setattr(log_blocks_module, "LogConfig", fake.root.LogConfig)
    return fake
