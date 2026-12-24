"""Fitness functions: the telemetry is read through snapshots, taken only where listed, and the drone package reads the
clock only where listed (ADR-0104). Every command but the emergency stop carries `@after_first_snapshot` (ADR-0105).
Every movement command goes through take-off and landing, which counts it in the flight state.

Reads `src/` without running it. Uses match by attribute name, so `x.make_snapshot()` counts as a call to every
`make_snapshot()`: a new method of that name elsewhere goes on a list or gets another name. A lambda's or a nested
function's use counts for the function around it. Diagnostic scripts in `tools/` aren't checked (ADR-0002).
"""

import ast
from pathlib import Path
from typing import NamedTuple

REPO_ROOT = Path(__file__).resolve().parents[2]
PACKAGE_ROOT = REPO_ROOT / "src" / "crazyflie_behavior"
TELEMETRY_BUFFER = PACKAGE_ROOT / "drone" / "telemetry_buffer.py"
DRONE_INTERFACE = PACKAGE_ROOT / "drone" / "interface.py"
ADAPTERS = {
    "CrazyflieAdapter": PACKAGE_ROOT / "drone" / "crazyflie" / "adapter.py",
    "MockAdapter": PACKAGE_ROOT / "drone" / "mock_adapter.py",
}

ADAPTER = "drone/crazyflie/adapter.py::CrazyflieAdapter"

TAKE_SNAPSHOT_USERS = {
    "loop/tick_step.py::BehaviorTickStep.run": "the start of each tick",
    "programs/bench.py::BenchTickStep.run": "the start of each bench tick",
    "programs/faults/fault_drone.py::FaultDrone.take_snapshot": "the tick's call, passed on to the wrapped drone",
    "programs/faults/forged_low_battery.py::ForgedLowBatteryDrone.take_snapshot": "the tick's call, passed on",
    f"{ADAPTER}._land_at_disconnect": "each pass of the landing at disconnect",
    f"{ADAPTER}._wait_for_not_flying": "each pass of disconnect()'s wait for not flying",
    f"{ADAPTER}._reset_the_estimate_and_the_telemetry_buffer": "once, just before connect()'s estimate reset",
    f"{ADAPTER}._take_over_the_flight": "once, at connect(): the time a taken-over flight counts from",
    "drone/mock_adapter.py::MockAdapter.connect": "the same, in the mock adapter",
}
"""Every function that takes a snapshot, or passes `take_snapshot` on: at the start of a tick, or of what stands in for
one outside the tick loop (ADR-0104)."""

BUFFER_READERS = {"make_snapshot", "find_missing_values"}
"""The telemetry buffer's only public methods that don't write."""
BUFFER_READER_CALLERS = {
    f"{ADAPTER}.take_snapshot": "the Crazyflie adapter's snapshot",
    "drone/mock_adapter.py::MockAdapter.take_snapshot": "the mock adapter's snapshot",
    f"{ADAPTER}._wait_for_first_telemetry": "connect()'s check that every value has arrived",
}
"""The telemetry buffer's three readers (ADR-0104)."""

READ_OUTSIDE_SNAPSHOTS = {
    "latest_drone_status_flags": {
        f"{ADAPTER}._wait_for_drone_status": "connect()'s first status, before there's a snapshot (ADR-0038)",
        f"{ADAPTER}._log_whether_the_drone_arms_itself": "a bit the drone status doesn't carry (ADR-0037)",
    },
    "latest_image_quality": {
        f"{ADAPTER}._get_low_light_warning": "kept out of the snapshot (ADR-0050), its age at the snapshot's time",
    },
    "is_velocity_cap_confirmed": {
        f"{ADAPTER}._get_velocity_cap_warning": "the link's own state, not telemetry (ADR-0126)",
    },
    "is_thrust_base_confirmed": {
        f"{ADAPTER}._get_thrust_base_warning": "the link's own state, not telemetry (ADR-0061)",
    },
}
"""The adapter's values that aren't in the snapshot, and every function that reads each (ADR-0104)."""

CLOCK_READERS = {
    f"{ADAPTER}._land_at_disconnect": "each pass's start, for its dt, and the pause between passes (ADR-0105)",
    f"{ADAPTER}._wait_for_not_flying": "each pass's start, for its dt (ADR-0105)",
    f"{ADAPTER}._silence_and_keep_the_link_open": "disconnect()'s wait after the silence (ADR-0085)",
    f"{ADAPTER}._wait_until": "the deadlines of connect()'s and disconnect()'s waits",
    "drone/crazyflie/commands.py::land_as_a_last_resort": "the last-resort landing's fixed time, at disconnect()",
    "drone/crazyflie/time_limit.py::run_with_time_limit": "a cflib call's time limit, in connect() and disconnect()",
    "drone/crazyflie/log_blocks.py::LogBlocks._on_diagnostic": "image quality's arrival time: it isn't in the buffer",
    "drone/telemetry_buffer.py::TelemetryBuffer.make_snapshot": "the snapshot's own time (ADR-0007)",
    "drone/mock_adapter.py::MockAdapter._publish_state": "the fake drone's own time stamp on its telemetry",
    "drone/mock_adapter.py::MockAdapter.set_battery_voltage": "a test's value, stamped as the fake drone's telemetry",
    "drone/mock_adapter.py::MockAdapter.set_range_reading": "a test's value, stamped as the fake drone's telemetry",
}
"""Every function in the drone package that reads the clock, apart from the telemetry buffer's writes, which stamp each
value's arrival time. Commands and a tick's update take their times from the snapshot instead (ADR-0104)."""


TAKE_OFF_AND_LANDING = "drone/crazyflie/take_off_and_landing.py::TakeOffAndLanding"
SENDS = {
    "send_level_setpoint": {f"{TAKE_OFF_AND_LANDING}.send"},
    "send_velocity_setpoint": {f"{TAKE_OFF_AND_LANDING}.send"},
    "go_to": {f"{TAKE_OFF_AND_LANDING}.send"},
    "go_to_relative": {f"{TAKE_OFF_AND_LANDING}.send"},
    "stop_motors": {
        f"{TAKE_OFF_AND_LANDING}._execute_step",
        f"{ADAPTER}.disarm",  # these two call take-off and landing's own `stop_motors`
        "drone/mock_adapter.py::MockAdapter.disarm",
    },
}
"""Each send that moves the drone or stops its motors, and every function that calls it, outside the two classes that
make the sends."""


class AttributeUse(NamedTuple):
    name: str
    function: str
    """Where, as "file::Class.method", with the file relative to the package. Outside any function, "file::<module>"."""
    is_call: bool


def _scan(
    node: ast.AST, file_name: str, classes: tuple[str, ...], function: str | None, uses: list[AttributeUse]
) -> None:
    match node:
        case ast.ClassDef() if function is None:
            classes = (*classes, node.name)
        case ast.FunctionDef() | ast.AsyncFunctionDef() if function is None:
            function = f"{file_name}::{'.'.join([*classes, node.name])}"
        case ast.Call(func=ast.Attribute() as callee):
            uses.append(AttributeUse(callee.attr, function or f"{file_name}::<module>", is_call=True))
            for child in [callee.value, *node.args, *node.keywords]:
                _scan(child, file_name, classes, function, uses)
            return
        case ast.Attribute():
            uses.append(AttributeUse(node.attr, function or f"{file_name}::<module>", is_call=False))
        case _:
            pass
    for child in ast.iter_child_nodes(node):
        _scan(child, file_name, classes, function, uses)


def attribute_uses(root: Path = PACKAGE_ROOT) -> list[AttributeUse]:
    """Every attribute that the code under `root` reads or calls, with the function it's in."""
    uses: list[AttributeUse] = []
    for path in sorted(root.rglob("*.py")):
        _scan(ast.parse(path.read_text(encoding="utf-8")), path.relative_to(root).as_posix(), (), None, uses)
    return uses


def users_of(name: str, *, calls_only: bool = False) -> set[str]:
    return {use.function for use in attribute_uses() if use.name == name and (use.is_call or not calls_only)}


def public_methods(path: Path, class_name: str) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == class_name)
    return {node.name for node in cls.body if isinstance(node, ast.FunctionDef) and not node.name.startswith("_")}


WITHOUT_THE_FIRST_SNAPSHOT_RULE = {
    "connect",
    "disconnect",
    "take_snapshot",
    "get_flight_state",
    "update_take_off_and_landing",
    "drain_events",
    "emergency_stop",
}
"""The drone interface's methods that don't carry `@after_first_snapshot`: those that aren't commands, and the
emergency stop, which goes out at any time (ADR-0013)."""


def methods_with_decorator(path: Path, class_name: str, decorator: str) -> set[str]:
    """The methods of `class_name` that carry `@decorator`, imported by name."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == class_name)
    return {
        node.name
        for node in cls.body
        if isinstance(node, ast.FunctionDef)
        and any(isinstance(found, ast.Name) and found.id == decorator for found in node.decorator_list)
    }


def test_snapshots_are_taken_only_where_listed() -> None:
    """A new place that takes a snapshot changes the list, so the change shows in review."""
    assert users_of("take_snapshot") == set(TAKE_SNAPSHOT_USERS)


def test_the_telemetry_buffer_has_two_reading_methods_and_every_other_public_method_writes() -> None:
    """A new way to read the buffer fails here until it's a reader on the list below."""
    methods = public_methods(TELEMETRY_BUFFER, "TelemetryBuffer")

    assert {method for method in methods if not method.startswith("write_")} == BUFFER_READERS


def test_the_telemetry_buffer_is_read_only_by_the_snapshots_and_connects_first_telemetry_check() -> None:
    callers = set[str]().union(*(users_of(reader, calls_only=True) for reader in BUFFER_READERS))

    assert callers == set(BUFFER_READER_CALLERS)


def test_the_values_kept_out_of_the_snapshot_are_read_only_where_listed() -> None:
    readers = {name: users_of(name) for name in READ_OUTSIDE_SNAPSHOTS}

    assert readers == {name: set(functions) for name, functions in READ_OUTSIDE_SNAPSHOTS.items()}


def test_the_drone_package_reads_the_clock_only_where_listed() -> None:
    """A clock read in a command or an update fails here, where a test that takes its snapshot at the clock's own time
    couldn't tell the two times apart. Matches `now` by name, also passed on uncalled. Sees only direct reads: a command
    that calls a function on the list reads the clock unseen."""
    buffer_writes = {
        f"drone/telemetry_buffer.py::TelemetryBuffer.{method}"
        for method in public_methods(TELEMETRY_BUFFER, "TelemetryBuffer")
        if method.startswith("write_")
    }
    readers = {function for function in users_of("now") if function.startswith("drone/")}

    assert readers - buffer_writes == set(CLOCK_READERS)


def test_every_movement_command_and_motor_stop_goes_through_take_off_and_landing() -> None:
    """It counts each one in the flight state. One sent past it would leave the flight state wrong: a touchdown or a
    final descent's time limit judged on a movement that had already been replaced."""
    makes_the_sends = ("drone/crazyflie/commands.py::", "drone/fake_drone.py::")
    senders = {name: {user for user in users_of(name) if not user.startswith(makes_the_sends)} for name in SENDS}

    assert senders == SENDS


def test_every_command_but_the_emergency_stop_carries_the_first_snapshot_check_in_both_adapters() -> None:
    """A new command fails here until it raises before the first snapshot, and the emergency stop never may
    (ADR-0105)."""
    with_the_rule = public_methods(DRONE_INTERFACE, "DroneInterface") - WITHOUT_THE_FIRST_SNAPSHOT_RULE
    decorated = {
        class_name: methods_with_decorator(path, class_name, "after_first_snapshot")
        for class_name, path in ADAPTERS.items()
    }

    assert decorated == {class_name: with_the_rule for class_name in ADAPTERS}
