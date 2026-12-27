"""The log file check: reads a flight's log file and prints one line saying whether to go on."""

import math
from pathlib import Path

import pytest

from crazyflie_behavior.programs.log_file_check import (
    check_log_file,
    compute_thrust_command_from_motor_output,
    find_newest_flight_log,
    main,
    read_hover_balance,
)

# The firmware's battery compensation (firmware 2026.08, motors.c 180-219, platform_defaults_cf2.h 69-74),
# written out here as the firmware does it, so the check's inverse is tested against the firmware's own steps.
C0 = -0.02476537915958403
C1 = 0.06523793527519485
C2 = -0.026792504967750107
C3 = 0.006776789303971145
THRUST_MAX_N = 0.12
BATTERY_VOLTAGE = 3.55
LINE_START = "2026-12-15 10:02:11,123 {level} [MainThread] crazyflie_behavior.{name}: "


def firmware_motor_output(thrust_command: float, supply_voltage: float) -> int:
    """`motorsCompensateBatteryVoltage`: the output that gives a thrust command's thrust at this voltage."""
    thrust_n = thrust_command / 65535 * THRUST_MAX_N
    p = -C2 / (3 * C3)
    q = p**3 + (C2 * C1 - 3 * C3 * (C0 - thrust_n)) / (6 * C3 * C3)
    r = C1 / (3 * C3)
    qrp = math.sqrt(q * q + (r - p * p) ** 3)
    motor_voltage = math.cbrt(q + qrp) + math.cbrt(q - qrp) + p
    return round(65535 * motor_voltage / supply_voltage)


def log_line(name: str, message: str, level: str = "INFO") -> str:
    return LINE_START.format(level=level, name=name) + message


def diagnostic(m1: float, m2: float, m3: float, m4: float, battery_voltage: float = BATTERY_VOLTAGE) -> str:
    """A diagnostic line whose motor outputs come from these thrust commands, as the firmware sets them."""
    outputs = [firmware_motor_output(command, battery_voltage) for command in (m1, m2, m3, m4)]
    return log_line(
        "drone.crazyflie.log_blocks",
        f"Diagnostic: drone_time=12.300 roll_deg=0.10 pitch_deg=-0.20 yaw_deg=1.00 motors={outputs} squal=120 "
        f"shutter=500 battery_voltage={battery_voltage:.3f}",
        level="DEBUG",
    )


def hover_log(
    *hover_diagnostics: str, landing: str = "Touchdown confirmed; stopping the motors.", is_cut_short: bool = False
) -> str:
    """A hover log: an outlier before and after the hover window, the hover's own readings, then the landing.

    `is_cut_short`: a stop request landed the drone during the hover, so the hover's end is never logged.
    """
    lines = [
        log_line("programs.hover", "The hover program starts"),
        diagnostic(60_000, 30_000, 30_000, 60_000),  # the climb: outside the hover
        log_line("behaviors.hover_test", "Hover test: at 0.50 m. Hovering for 5 s"),
        *hover_diagnostics,
        *([] if is_cut_short else [log_line("behaviors.hover_test", "Hover test: hovered 5 s. Landing.")]),
        diagnostic(20_000, 20_000, 20_000, 20_000),  # the landing: outside the hover
    ]
    if landing:
        lines.append(log_line("drone.crazyflie.take_off_and_landing", landing))
    return "\n".join(lines) + "\n"


def write_log(directory: Path, name: str, text: str) -> Path:
    path = directory / name
    path.write_text(text, encoding="utf-8")
    return path


def test_undoing_the_battery_compensation_gives_back_the_firmwares_thrust_command() -> None:
    for thrust_command in (20_000.0, 43_300.0, 44_500.0, 60_000.0):
        for supply_voltage in (3.3, 3.7, 4.1):
            output = firmware_motor_output(thrust_command, supply_voltage)
            assert compute_thrust_command_from_motor_output(output, supply_voltage) == pytest.approx(
                thrust_command, abs=3
            )


def test_a_hand_worked_value() -> None:
    # 46,400 of 3.6 V is 2.549 V at the motor: -0.024765 + 0.166280 - 0.174066 + 0.112224 = 0.079673 N.
    assert compute_thrust_command_from_motor_output(46_400, 3.6) == pytest.approx(43_511, abs=1)


def test_the_hover_is_read_between_its_start_and_end_only() -> None:
    lines = hover_log(diagnostic(43_000, 43_400, 43_000, 43_400), diagnostic(43_400, 43_000, 43_400, 43_000))
    balance = read_hover_balance(lines.splitlines())
    assert balance is not None
    assert balance.reading_count == 2
    assert balance.hover_thrust == pytest.approx(43_200, abs=3)
    assert balance.m1_over_m3_percent == pytest.approx(0, abs=0.02)


def test_a_good_hover_goes_on(tmp_path: Path) -> None:
    path = write_log(tmp_path, "2026-12-15_10-02-11_hover.log", hover_log(diagnostic(43_400, 43_000, 43_000, 43_400)))
    line, exit_code = check_log_file(path)
    assert exit_code == 0
    assert line == (
        "2026-12-15_10-02-11_hover.log: hover thrust 43,200 (limit 44,500); M1 vs M3 +0.9% (warning 8%, limit 10%); "
        "touchdown confirmed. go on"
    )


def test_a_hover_thrust_over_the_limit_waits(tmp_path: Path) -> None:
    path = write_log(tmp_path, "a_hover.log", hover_log(diagnostic(45_000, 45_000, 45_000, 45_000)))
    line, exit_code = check_log_file(path)
    assert exit_code == 1
    assert line.endswith("wait: hover thrust too high")


@pytest.mark.parametrize(
    ("m1", "m3", "expected_end", "expected_exit_code"),
    [
        (46_300, 43_000, "go on", 0),  # +7.7%
        (43_000, 46_600, "go on", 0),  # -7.7%
        (46_600, 43_000, "go on, warning: M1 and M3 8.4% apart", 0),
        (43_000, 46_900, "go on, warning: M1 and M3 8.3% apart", 0),
        (47_200, 43_000, "go on, warning: M1 and M3 9.8% apart", 0),
        (43_000, 47_600, "go on, warning: M1 and M3 9.7% apart", 0),
        (47_400, 43_000, "wait: M1 and M3 too far apart, fix the motors before flying", 1),  # +10.2%
        (43_000, 47_900, "wait: M1 and M3 too far apart, fix the motors before flying", 1),  # -10.2%
    ],
)
def test_m1_and_m3_apart_warn_past_8_percent_and_wait_past_10(
    tmp_path: Path, m1: float, m3: float, expected_end: str, expected_exit_code: int
) -> None:
    path = write_log(tmp_path, "a_hover.log", hover_log(diagnostic(m1, 42_000, m3, 42_000)))
    line, exit_code = check_log_file(path)
    assert exit_code == expected_exit_code
    assert line.endswith(expected_end)


def test_a_hovers_landing_is_shown_but_doesnt_decide(tmp_path: Path) -> None:
    text = hover_log(diagnostic(43_000, 43_000, 43_000, 43_000), landing="")
    path = write_log(tmp_path, "a_hover.log", text)
    line, exit_code = check_log_file(path)
    assert exit_code == 0
    assert line.endswith("no landing in the log. go on")


def test_a_hover_with_no_readings_waits(tmp_path: Path) -> None:
    path = write_log(tmp_path, "a_hover.log", hover_log())
    line, exit_code = check_log_file(path)
    assert exit_code == 1
    assert "no hover average" in line
    assert line.endswith("wait: can't check the hover")


def test_a_hover_cut_short_waits(tmp_path: Path) -> None:
    # Its readings alone would go on, but the landing's are among them.
    text = hover_log(diagnostic(43_000, 43_000, 43_000, 43_000), is_cut_short=True)
    path = write_log(tmp_path, "a_hover.log", text)
    line, exit_code = check_log_file(path)
    assert exit_code == 1
    assert line == "a_hover.log: no hover average; touchdown confirmed. wait: can't check the hover"


@pytest.mark.parametrize(
    ("landing", "expected_end", "expected_exit_code"),
    [
        ("Touchdown confirmed; stopping the motors.", "touchdown confirmed. go on", 0),
        (
            "Touchdown never confirmed by the down range; the final descent's time limit is up, so the drone must be "
            "on the floor. Stopping the motors.",
            "descent timed out. wait: descent timed out",
            1,
        ),
        ("", "no landing in the log. wait: no landing in the log", 1),
    ],
)
def test_a_failsafe_flight_is_checked_for_its_landing_only(
    tmp_path: Path, landing: str, expected_end: str, expected_exit_code: int
) -> None:
    text = log_line("programs.failsafe", "FAULT INJECTED: battery voltage forged") + "\n"
    if landing:
        text += log_line("drone.crazyflie.take_off_and_landing", landing) + "\n"
    path = write_log(tmp_path, "2026-12-15_10-10-00_failsafe.log", text)
    line, exit_code = check_log_file(path)
    assert (line, exit_code) == (f"2026-12-15_10-10-00_failsafe.log: {expected_end}", expected_exit_code)


def test_the_newest_flight_log_is_read_and_other_programs_logs_are_not(tmp_path: Path) -> None:
    write_log(tmp_path, "2026-12-15_10-00-00_hover.log", "")
    newest = write_log(tmp_path, "2026-12-15_10-20-00_failsafe.log", "")
    write_log(tmp_path, "2026-12-15_10-30-00_bench.log", "")
    write_log(tmp_path, "program-output.log", "")
    assert find_newest_flight_log(tmp_path) == newest


def test_main_prints_the_line_and_returns_its_exit_code(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    write_log(tmp_path, "2026-12-15_10-00-00_hover.log", hover_log(diagnostic(45_000, 45_000, 45_000, 45_000)))
    assert main([], log_directory=tmp_path) == 1
    assert capsys.readouterr().out.startswith("2026-12-15_10-00-00_hover.log: hover thrust 45,000")


def test_main_reads_a_given_log_file(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    given = write_log(tmp_path, "given_failsafe.log", log_line("x", "Touchdown confirmed; stopping the motors."))
    write_log(tmp_path, "2026-12-15_23-00-00_hover.log", "")
    assert main([str(given)], log_directory=tmp_path) == 0
    assert capsys.readouterr().out == "given_failsafe.log: touchdown confirmed. go on\n"


def test_with_no_log_file_main_says_so_and_returns_2(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main([], log_directory=tmp_path) == 2
    assert "No flight log file" in capsys.readouterr().out


def test_it_reads_the_folder_the_programs_write_to() -> None:
    pytest.importorskip("cflib.crazyflie", reason="start_up needs cflib")
    from crazyflie_behavior.programs import log_file_check, start_up

    assert log_file_check.LOG_DIRECTORY == start_up.LOG_DIRECTORY
