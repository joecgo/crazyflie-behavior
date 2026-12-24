"""The log file check: reads a flight's log file and prints one line saying whether to go on. Never connects.

For Airworthy 1, so nobody reads a log by hand during a session. It reads the
newest hover, failsafe or rescue landing log file in logs/, or the one given:

    .venv\\Scripts\\python -m crazyflie_behavior.programs.log_file_check
    .venv\\Scripts\\python -m crazyflie_behavior.programs.log_file_check logs\\2026-12-15_10-02-11_hover.log

The line ends in "go on", or in "wait" and why. A hover's log is decided by the
hover alone. It says "wait" if the hover thrust is over 44,500 (First flight 6's
proposed limit, set by Joe on 2026-12-14), or if M1 and M3 are more than 10%
apart: fix the motors before flying. More than 8% apart only adds a warning (both
set by Joe on 2026-12-15, after Airworthy 1). Every other flight's log is decided
by how it landed. It says "go on" if touchdown was confirmed, and "wait" if the
final descent's time limit ran out or the log has no landing (a kill). A hover's
line shows its landing too, but that doesn't decide. Exit code 0 means go on, 1
wait, 2 no log file to read.

The diagnostic block logs motor outputs, which the firmware has adjusted for the
battery voltage. The thrust command is each output with that adjustment undone,
averaged over the four motors; M1 and M3 are compared the same way. See the
facts register for the firmware's formula and its constants.
"""

import argparse
import math
import re
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

LOG_DIRECTORY = Path("logs")
"""Where the programs write their log files: the same folder as `start_up.LOG_DIRECTORY`, written out again because
importing `start_up` needs cflib."""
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
    """The hover's averages: the thrust command, and how far M1 is above M3 (negative: below), in percent."""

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


def read_landing_message(lines: Sequence[str]) -> str:
    """How the flight ended, by the last landing line in the log."""
    for line in reversed(lines):
        if _TOUCHDOWN_CONFIRMED in line:
            return "touchdown confirmed"
        if _DESCENT_TIMED_OUT in line:
            return "descent timed out"
    return "no landing in the log"


@dataclass(frozen=True, slots=True)
class _FlightLog:
    """What the check reads in one flight's log file."""

    is_hover_log: bool
    """Whether the hover program wrote the log, by its file name."""
    hover_balance: HoverBalance | None
    """None with no hover or no readings."""
    landing_message: str
    """How the flight ended, from `read_landing_message`."""


def _read_flight_log(log_path: Path) -> _FlightLog:
    lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()
    is_hover_log = log_path.stem.endswith("_hover")
    return _FlightLog(is_hover_log, read_hover_balance(lines) if is_hover_log else None, read_landing_message(lines))


# --- Rule lists (ADR-0124) ------------------------------------------------
# A rule returns why the log breaks it, or None. The list it's in says what a broken rule means: wait, or a warning.


def _require_hover_readings(log: _FlightLog) -> str | None:
    """Returns a message saying why this rule is broken, or None if it isn't."""
    return "can't check the hover" if log.hover_balance is None else None


def _require_low_hover_thrust(log: _FlightLog) -> str | None:
    """Returns a message saying why this rule is broken, or None if it isn't."""
    is_too_high = log.hover_balance is not None and log.hover_balance.hover_thrust > HOVER_THRUST_LIMIT
    return "hover thrust too high" if is_too_high else None


def _require_m1_and_m3_in_limit(log: _FlightLog) -> str | None:
    """Returns a message saying why this rule is broken, or None if it isn't."""
    is_too_far = log.hover_balance is not None and abs(log.hover_balance.m1_over_m3_percent) > M1_M3_LIMIT_PERCENT
    return "M1 and M3 too far apart, fix the motors before flying" if is_too_far else None


def _require_m1_and_m3_close(log: _FlightLog) -> str | None:
    """Returns a message saying why this rule is broken, or None if it isn't."""
    if log.hover_balance is not None and abs(log.hover_balance.m1_over_m3_percent) > M1_M3_WARNING_PERCENT:
        return f"M1 and M3 {abs(log.hover_balance.m1_over_m3_percent):.1f}% apart"
    return None


def _require_touchdown_confirmed(log: _FlightLog) -> str | None:
    """Returns a message saying why this rule is broken, or None if it isn't."""
    # TODO: this compares a message's text. The landing becomes an enum once pull request #85 is merged.
    return None if log.landing_message == "touchdown confirmed" else log.landing_message


type _Rule = Callable[[_FlightLog], str | None]

_HOVER_RULES: tuple[_Rule, ...] = (_require_hover_readings, _require_low_hover_thrust, _require_m1_and_m3_in_limit)
"""A hover's log is decided by these alone: its landing is shown but doesn't decide."""
_HOVER_WARNING_RULES: tuple[_Rule, ...] = (_require_m1_and_m3_close,)
"""Broken, one of these only adds a warning to "go on"."""
_OTHER_FLIGHT_RULES: tuple[_Rule, ...] = (_require_touchdown_confirmed,)
"""Every other flight's log is decided by these."""


def _get_broken_rule_messages(rules: tuple[_Rule, ...], log: _FlightLog) -> list[str]:
    messages = [rule(log) for rule in rules]
    return [message for message in messages if message is not None]


def _format_flight_log(log: _FlightLog) -> str:
    """What the log says, whatever the check decides: a hover's thrust and balance, and any flight's landing."""
    if not log.is_hover_log:
        return log.landing_message
    if log.hover_balance is None:
        return f"no hover readings; {log.landing_message}"
    return (
        f"hover thrust {log.hover_balance.hover_thrust:,.0f} (limit {HOVER_THRUST_LIMIT:,}); "
        f"M1 vs M3 {log.hover_balance.m1_over_m3_percent:+.1f}% "
        f"(warning {M1_M3_WARNING_PERCENT:g}%, limit {M1_M3_LIMIT_PERCENT:g}%); {log.landing_message}"
    )


def check_log_file(log_path: Path) -> tuple[str, int]:
    """The one line to print, and the exit code: 0 go on, 1 wait."""
    log = _read_flight_log(log_path)
    messages = _get_broken_rule_messages(_HOVER_RULES if log.is_hover_log else _OTHER_FLIGHT_RULES, log)
    if messages:
        return f"{log_path.name}: {_format_flight_log(log)}. wait: {', '.join(messages)}", 1
    warnings = [f", warning: {warning}" for warning in _get_broken_rule_messages(_HOVER_WARNING_RULES, log)]
    return f"{log_path.name}: {_format_flight_log(log)}. go on{''.join(warnings)}", 0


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
