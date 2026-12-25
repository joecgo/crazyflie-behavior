"""Fitness function: the mock adapter forwards each command to take-off and landing as the Crazyflie adapter does
(ADR-0118).

Reads both adapters without running them. For each method of the drone interface, it collects the members of
`self._take_off_and_landing` the method uses, in its own body and in the private methods of its class that it calls,
however deep. A mock that skips a step the Crazyflie adapter takes, such as cancelling a landing before a move, would
let tests pass that the drone would fail.
"""

import ast
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DRONE_ROOT = REPO_ROOT / "src" / "crazyflie_behavior" / "drone"
DRONE_INTERFACE = DRONE_ROOT / "interface.py"
CRAZYFLIE_ADAPTER = DRONE_ROOT / "crazyflie" / "adapter.py"
MOCK_ADAPTER = DRONE_ROOT / "mock_adapter.py"
TAKE_OFF_AND_LANDING_ATTRIBUTE = "_take_off_and_landing"

EXEMPT_METHODS = {
    "connect": "the Crazyflie adapter waits for the drone; the mock builds take-off and landing afresh",
    "disconnect": "the Crazyflie adapter lands tick by tick; the mock lands at once",
}
"""The drone interface's methods whose forwarding may differ, each with why."""

READS_OF_THE_SNAPSHOT = {"snapshot", "get_snapshot_for_commands"}
"""Members that only read the latest snapshot, which changes nothing: the Crazyflie adapter also reads it to log the
drone's status at `arm` and to start its log blocks at `take_off`."""


def find_class(path: Path, name: str) -> ast.ClassDef:
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ClassDef) and node.name == name:
            return node
    raise AssertionError(f"no class {name} in {path.name}")


def methods_of(class_node: ast.ClassDef) -> dict[str, ast.FunctionDef]:
    return {node.name: node for node in class_node.body if isinstance(node, ast.FunctionDef)}


def is_on_self(node: ast.expr, attribute: str) -> bool:
    """Whether `node` is `self.<attribute>`."""
    return (
        isinstance(node, ast.Attribute)
        and node.attr == attribute
        and isinstance(node.value, ast.Name)
        and node.value.id == "self"
    )


def members_used_by_each_method(class_node: ast.ClassDef) -> dict[str, set[str]]:
    """For each method, the members of take-off and landing it uses, with those of the private methods it calls."""
    methods = methods_of(class_node)

    def collect(name: str, seen: set[str]) -> set[str]:
        seen.add(name)
        members: set[str] = set()
        for node in ast.walk(methods[name]):
            if not isinstance(node, ast.Attribute):
                continue
            if is_on_self(node.value, TAKE_OFF_AND_LANDING_ATTRIBUTE):
                if node.attr not in READS_OF_THE_SNAPSHOT:
                    members.add(node.attr)
            elif (
                node.attr.startswith("_")
                and node.attr in methods
                and node.attr not in seen
                and is_on_self(node, node.attr)
            ):
                members |= collect(node.attr, seen)
        return members

    return {name: collect(name, set()) for name in methods}


def drone_interface_methods() -> set[str]:
    return {name for name in methods_of(find_class(DRONE_INTERFACE, "DroneInterface")) if not name.startswith("_")}


def test_both_adapters_call_the_same_take_off_and_landing_members_for_each_command() -> None:
    crazyflie = members_used_by_each_method(find_class(CRAZYFLIE_ADAPTER, "CrazyflieAdapter"))
    mock = members_used_by_each_method(find_class(MOCK_ADAPTER, "MockAdapter"))

    differences = {
        name: (sorted(crazyflie[name]), sorted(mock[name]))
        for name in sorted(drone_interface_methods() - EXEMPT_METHODS.keys())
        if crazyflie[name] != mock[name]
    }

    assert differences == {}


def test_the_fitness_function_finds_real_calls_to_take_off_and_landing() -> None:
    """Guards the fitness function itself: if it silently found nothing, the rule above would pass for the
    wrong reason."""
    crazyflie = members_used_by_each_method(find_class(CRAZYFLIE_ADAPTER, "CrazyflieAdapter"))
    assert {"cancel_landing", "log_if_ignored_while_crossing_the_bad_flow_zone"} <= crazyflie["move_to"]
    assert "take_over_flight" in crazyflie["connect"]  # through a private method
    assert "is_possibly_flying" in crazyflie["hover"]  # judged from a snapshot read, which isn't counted
    assert {"connect", "take_off", "land", "update_take_off_and_landing"} <= drone_interface_methods()
