"""The rescue landing program (ADR-0038), on the mock adapter.

Every test except the one that runs it as a program uses the sim clock (ADR-0076).
"""

import signal
import subprocess
import sys
from pathlib import Path

import pytest
from tests.default_tuning import MockAdapterWithDefaults

from crazyflie_behavior.drone.interface import DroneInterface
from crazyflie_behavior.drone.mock_adapter import MockAdapter
from crazyflie_behavior.programs import rescue_landing as rescue_landing_program
from crazyflie_behavior.programs.rescue_landing import main
from crazyflie_behavior.programs.tuning_values import SharedFlightTuning
from crazyflie_behavior.snapshot import Snapshot
from crazyflie_behavior.timing.clock import Clock, SimClock


def the_log_file_text(log_directory: Path) -> str:
    log_files = list(log_directory.glob("*.log"))
    assert len(log_files) == 1
    return log_files[0].read_text(encoding="utf-8")


def test_the_rescue_landing_program_lands_the_hovering_mock_drone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sim_clock: SimClock
) -> None:
    monkeypatch.chdir(tmp_path)

    exit_code = main([], clock=sim_clock)

    assert exit_code == 0
    log_text = the_log_file_text(tmp_path / "logs")
    assert "Rescue landing program, the mock adapter" in log_text
    assert "Sending Land()" in log_text
    assert "Rescue landing: the drone reports it's no longer flying. Done." in log_text
    assert "Sending Arm()" not in log_text  # it never arms or takes off
    assert "Sending TakeOff" not in log_text


def test_the_rescue_landing_program_lands_before_disconnecting(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sim_clock: SimClock
) -> None:
    monkeypatch.chdir(tmp_path)
    drones: list[MockAdapter] = []

    def make_mock_adapter(
        use_crazyflie: bool, clock: Clock, shared_tuning: SharedFlightTuning, *, take_over_flight: bool = False
    ) -> DroneInterface:
        drones.append(MockAdapterWithDefaults(clock, take_over_flight=take_over_flight))
        return drones[-1]

    monkeypatch.setattr(rescue_landing_program, "make_drone", make_mock_adapter)

    assert main([], clock=sim_clock) == 0

    (drone,) = drones
    assert drone.command_log == ["connect", "land", "disconnect"]  # no landing in disconnect() (ADR-0083)


def test_the_rescue_landing_program_runs_as_a_program(tmp_path: Path) -> None:
    finished = subprocess.run(
        [sys.executable, "-m", "crazyflie_behavior.programs.rescue_landing"],
        cwd=tmp_path,
        capture_output=True,
        timeout=60.0,
        check=False,
    )

    assert finished.returncode == 0
    assert "Done." in the_log_file_text(tmp_path / "logs")


class UnlandableMockAdapter(MockAdapterWithDefaults):
    """A mock drone that ignores land requests, so it keeps reporting flying."""

    def land(self) -> None:
        self.command_log.append("land (ignored)")


def test_a_rescue_that_fails_exits_with_1_though_the_program_itself_ran_fine(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sim_clock: SimClock
) -> None:
    monkeypatch.chdir(tmp_path)

    def make_unlandable_drone(
        use_crazyflie: bool, clock: Clock, shared_tuning: SharedFlightTuning, *, take_over_flight: bool = False
    ) -> DroneInterface:
        assert take_over_flight
        return UnlandableMockAdapter(clock, take_over_flight=True)

    monkeypatch.setattr(rescue_landing_program, "make_drone", make_unlandable_drone)

    exit_code = main([], clock=sim_clock)

    assert exit_code == 1
    assert "Rescue landing failed: the drone still reports flying" in the_log_file_text(tmp_path / "logs")


class IgnoresFirstLandMockAdapter(MockAdapterWithDefaults):
    """A mock drone that ignores the rescue's land request and obeys the flight end's."""

    def land(self) -> None:
        if "land (ignored)" in self.command_log:
            super().land()
        else:
            self.command_log.append("land (ignored)")


def test_a_failed_rescue_exits_with_1_though_the_flight_end_then_lands_the_drone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sim_clock: SimClock
) -> None:
    """The run ends without an error, so only the rescue's failed status gives the 1 (ADR-0122)."""
    monkeypatch.chdir(tmp_path)

    def make_drone(
        use_crazyflie: bool, clock: Clock, shared_tuning: SharedFlightTuning, *, take_over_flight: bool = False
    ) -> DroneInterface:
        return IgnoresFirstLandMockAdapter(clock, take_over_flight=take_over_flight)

    monkeypatch.setattr(rescue_landing_program, "make_drone", make_drone)

    exit_code = main([], clock=sim_clock)

    assert exit_code == 1
    log_text = the_log_file_text(tmp_path / "logs")
    assert "Rescue landing failed: the drone still reports flying" in log_text
    assert "after the flight end" not in log_text  # the tick step's time limit didn't raise


class StopRequestWhileLandingMockAdapter(MockAdapterWithDefaults):
    """A mock drone that sends the interrupt signal once, on its third tick: the rescue's landing has started."""

    def __init__(self, clock: Clock, *, take_over_flight: bool) -> None:
        super().__init__(clock, take_over_flight=take_over_flight)
        self._tick_count = 0

    def update_take_off_and_landing(self, snapshot: Snapshot) -> None:
        super().update_take_off_and_landing(snapshot)
        self._tick_count += 1
        if self._tick_count == 3:
            signal.raise_signal(signal.SIGINT)


def test_a_rescue_a_stop_request_cuts_short_exits_with_1(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sim_clock: SimClock
) -> None:
    """The flight end lands the drone, but the rescue didn't finish on its own (ADR-0122)."""
    monkeypatch.chdir(tmp_path)

    def make_drone(
        use_crazyflie: bool, clock: Clock, shared_tuning: SharedFlightTuning, *, take_over_flight: bool = False
    ) -> DroneInterface:
        return StopRequestWhileLandingMockAdapter(clock, take_over_flight=take_over_flight)

    monkeypatch.setattr(rescue_landing_program, "make_drone", make_drone)

    exit_code = main([], clock=sim_clock)

    assert exit_code == 1
    log_text = the_log_file_text(tmp_path / "logs")
    assert "The behavior was interrupted: a stop request" in log_text
