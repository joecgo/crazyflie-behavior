"""The log file check: reads a flight's log file and prints one line saying whether to go on. Never connects.

For Airworthy 1, so nobody reads a log by hand during a session. It reads the
newest hover, failsafe or rescue landing log file in logs/, or the one given:

    .venv\\Scripts\\python -m crazyflie_behavior.programs.log_file_check
    .venv\\Scripts\\python -m crazyflie_behavior.programs.log_file_check logs\\2026-12-15_10-02-11_hover.log

A hover's log gets the hardware check, which alone decides: a hover thrust over
about 44,500 waits (First flight 6's proposed limit, set by Joe on 2026-12-14),
and so do M1 and M3 more than 10% apart: fix the motors before flying. More than
8% apart is only a warning: it still goes on (both set by Joe on 2026-12-15, after
Airworthy 1). Every other flight's log is decided by how it landed: touchdown confirmed goes on; the
final descent's time limit, or no landing in the log (a kill), waits. A hover's
line shows its landing too. Exit code 0 means go on, 1 wait, 2 no log file to
read.

The diagnostic block logs motor outputs, which the firmware has adjusted for the
battery voltage. The thrust command is each output with that adjustment undone,
averaged over the four motors; M1 and M3 are compared the same way. See the
facts register for the firmware's formula and its constants.
"""

import argparse
import math
import re
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

LOG_DIRECTORY = Path("logs")
"""Where the programs write their log files: start_up's folder, named again so reading a log needs no cflib."""
FLIGHT_PROGRAMS = ("hover", "failsafe", "rescue_landing")
"""The programs whose log files the check reads when it isn't given one."""
HOVER_THRUST_LIMIT = 44_500
"""A hover thrust above this waits (First flight 6's proposed limit, set by Joe on 2026-12-14)."""
M1_M3_LIMIT_PERCENT = 10.0
"""M1 more than this far above or below M3 waits: the motors are fixed before flying (Joe, 2026-12-15)."""
M1_M3_WARNING_PERCENT = 8.0
"""M1 more than this far above or below M3 goes on with a warning (Joe, 2026-12-15)."""

# The firmware's battery compensation for the Crazyflie 2.1+ propellers (firmware 2026.08,
# platform_defaults_cf2.h 69-74; motors.c 180-219): a motor's thrust in newtons is this cubic in its voltage.
_VOLTAGE_TO_THRUST_N = (-0.02476537915958403, 0.06523793527519485, -0.026792504967750107, 0.006776789303971145)
_THRUST_MAX_N = 0.12
"""Each motor's thrust at a thrust command of 65,535."""
_FULL_SCALE = 65_535

_HOVER_START = "Hover test: at "
_HOVER_END = "Hover test: hovered "
_TOUCHDOWN_CONFIRMED = "Touchdown confirmed; stopping the motors."
_DESCENT_TIMED_OUT = "Touchdown never confirmed by the down range"
_DIAGNOSTIC = re.compile(r"Diagnostic: .*motors=\[(\d+), (\d+), (\d+), (\d+)\].*battery_voltage=([0-9.]+)")


@dataclass(frozen=True, slots=True)
class HoverBalance:
    """The hover's means: the thrust command, and how far M1 is above M3 (negative: below), in percent."""

    hover_thrust: float
    m1_over_m3_percent: float
    reading_count: int


def compute_thrust_command_from_motor_output(motor_output: int, battery_voltage: float) -> float:
    """The thrust command behind one logged motor output: the firmware's battery compensation, undone.

    The firmware sets the output so the motor's voltage (output/65,535 of the battery's) gives the thrust the
    command asks for. It uses its own smoothed battery voltage; the logged one is close but not the same.
    """
    motor_voltage = motor_output / _FULL_SCALE * battery_voltage
    c0, c1, c2, c3 = _VOLTAGE_TO_THRUST_N
    thrust_n = c0 + c1 * motor_voltage + c2 * motor_voltage**2 + c3 * motor_voltage**3
    return thrust_n / _THRUST_MAX_N * _FULL_SCALE


def find_newest_flight_log(log_directory: Path) -> Path | None:
    """The newest hover, failsafe or rescue landing log file, by the start time in its name."""
    logs = [path for program in FLIGHT_PROGRAMS for path in log_directory.glob(f"*_{program}.log")]
    return max(logs, key=lambda path: path.name, default=None)


def read_hover_balance(lines: Sequence[str]) -> HoverBalance | None:
    """Means over the diagnostic lines between the hover's start and end; None with no hover or no readings."""
    in_hover = False
    thrusts: list[float] = []
    m1_over_m3: list[float] = []
    for line in lines:
        if _HOVER_START in line:
            in_hover = True
        elif _HOVER_END in line:
            break
        elif in_hover and (match := _DIAGNOSTIC.search(line)):
            *outputs, battery_voltage_text = match.groups()
            battery_voltage = float(battery_voltage_text)
            commands = [compute_thrust_command_from_motor_output(int(output), battery_voltage) for output in outputs]
            if not all(math.isfinite(command) and command > 0 for command in commands):
                continue
            thrusts.append(sum(commands) / len(commands))
            m1_over_m3.append((commands[0] / commands[2] - 1) * 100)
    if not thrusts:
        return None
    return HoverBalance(sum(thrusts) / len(thrusts), sum(m1_over_m3) / len(m1_over_m3), len(thrusts))


def read_landing(lines: Sequence[str]) -> str:
    """How the flight ended, by the last landing line in the log."""
    for line in reversed(lines):
        if _TOUCHDOWN_CONFIRMED in line:
            return "touchdown confirmed"
        if _DESCENT_TIMED_OUT in line:
            return "descent timed out"
    return "no landing in the log"


def check_log_file(log_path: Path) -> tuple[str, int]:
    """The one line to print, and the exit code: 0 go on, 1 wait."""
    lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()
    landing = read_landing(lines)
    reasons: list[str] = []
    warning = ""
    parts: list[str] = []
    if log_path.stem.endswith("_hover"):
        balance = read_hover_balance(lines)
        if balance is None:
            parts.append("no hover readings")
            reasons.append("can't check the hover")
        else:
            parts.append(f"hover thrust {balance.hover_thrust:,.0f} (limit {HOVER_THRUST_LIMIT:,})")
            parts.append(
                f"M1 vs M3 {balance.m1_over_m3_percent:+.1f}% "
                f"(warning {M1_M3_WARNING_PERCENT:g}%, limit {M1_M3_LIMIT_PERCENT:g}%)"
            )
            if balance.hover_thrust > HOVER_THRUST_LIMIT:
                reasons.append("hover thrust too high")
            if abs(balance.m1_over_m3_percent) > M1_M3_LIMIT_PERCENT:
                reasons.append("M1 and M3 too far apart, fix the motors before flying")
            elif abs(balance.m1_over_m3_percent) > M1_M3_WARNING_PERCENT:
                warning = f", warning: M1 and M3 {abs(balance.m1_over_m3_percent):.1f}% apart"
    elif landing != "touchdown confirmed":
        reasons.append(landing)
    parts.append(landing)
    verdict = f"wait: {', '.join(reasons)}" if reasons else f"go on{warning}"
    return f"{log_path.name}: {'; '.join(parts)}. {verdict}", 1 if reasons else 0


def main(argv: Sequence[str] | None = None, log_directory: Path = LOG_DIRECTORY) -> int:
    """Prints the check's line for the given or newest flight log file; returns the exit code."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("log_file", nargs="?", type=Path, help="the log file to read (default: the newest flight's)")
    parsed_arguments = parser.parse_args(argv)
    given_log_path: Path | None = parsed_arguments.log_file
    log_path = given_log_path or find_newest_flight_log(log_directory)
    if log_path is None or not log_path.is_file():
        print(f"No flight log file to read in {log_directory}" if log_path is None else f"No log file at {log_path}")
        return 2
    line, exit_code = check_log_file(log_path)
    print(line)
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
