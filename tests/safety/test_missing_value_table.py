"""The missing-value table (ADR-0110): what the safety pre-check and a take-off request do when one snapshot value is
missing, stale or not finite.

Each row changes one value in an otherwise good snapshot. Every snapshot field has rows, or a reason it has none, so
a new field can't skip the question.
"""

import math
from dataclasses import fields, replace
from typing import Literal, NamedTuple, cast

import pytest
from tests.default_tuning import (
    READING_LIMITS,
    SAFETY_TUNING,
    MockAdapterWithDefaults,
    safety_layer_with_defaults,
)

from crazyflie_behavior.geometry import Vector3
from crazyflie_behavior.safety.requests import TakeOff
from crazyflie_behavior.safety.safety_layer import get_safety_pre_check_failures
from crazyflie_behavior.snapshot import DroneStatus, RangeReading, RangeReadings, Snapshot, Stamped
from crazyflie_behavior.timing.clock import SimClock

NOW = 10.0
"""The tick's time in every snapshot here."""
STALE_AGE = 10.0
"""Seconds: older than every age limit."""
CHARGED = 4.0
"""Volts."""
LOW = SAFETY_TUNING.low_battery_voltage - 0.1
"""Volts: under the low-battery limit."""

ARMED = DroneStatus(is_armed=True, is_flying=False, is_crashed=False, is_tumbled=False, can_arm=False, is_locked=False)
FLYING = replace(ARMED, is_flying=True)

Case = Literal["missing", "stale", "not finite"]
PreCheck = Literal["passes", "fails"]
TakeOffVerdict = Literal["approved", "refused"]


class Row(NamedTuple):
    """One snapshot value made missing, stale or not finite, and what the safety layer does."""

    value: str
    """The snapshot field, or `range_readings.<direction>`."""
    case: Case
    pre_check_on_the_floor: PreCheck
    pre_check_in_flight: PreCheck
    take_off: TakeOffVerdict
    """A take-off request from the floor, through the safety layer: its pre-check runs first."""
    not_finite: object = None
    """For "not finite": the value it gets."""
    battery_voltage: float = CHARGED
    """The latest battery reading in this row's snapshots."""


NAN_DISTANCE = RangeReading.at_distance(math.nan)
INFINITE_DISTANCE = RangeReading.at_distance(math.inf)
OTHER_RANGES = ("front", "back", "left", "right", "up")
OTHER_RANGE_CASES: tuple[tuple[Case, object], ...] = (("missing", None), ("stale", None), ("not finite", NAN_DISTANCE))

MISSING_VALUE_TABLE: list[Row] = [
    # value, case, pre-check on the floor, pre-check in flight, take-off
    Row("position_estimate", "missing", "fails", "fails", "refused"),
    Row("position_estimate", "stale", "fails", "fails", "refused"),
    Row("position_estimate", "not finite", "fails", "fails", "refused", Vector3(math.nan, 0.0, 0.0)),
    Row("position_estimate", "not finite", "fails", "fails", "refused", Vector3(0.0, 0.0, math.inf)),
    # The pre-check doesn't check the velocity estimate (ADR-0101).
    Row("velocity_estimate", "missing", "passes", "passes", "refused"),
    Row("velocity_estimate", "stale", "passes", "passes", "refused"),
    Row("velocity_estimate", "not finite", "passes", "passes", "refused", Vector3(0.0, 0.0, math.inf)),
    # The pre-check checks the velocity uncertainty only while the drone may be flying (ADR-0060).
    Row("velocity_uncertainty", "missing", "passes", "fails", "refused"),
    Row("velocity_uncertainty", "stale", "passes", "fails", "refused"),
    Row("velocity_uncertainty", "not finite", "passes", "fails", "refused", math.nan),
    Row("velocity_uncertainty", "not finite", "passes", "fails", "refused", math.inf),
    Row("velocity_uncertainty", "not finite", "passes", "fails", "refused", -math.inf),
    Row("range_readings.down", "missing", "fails", "fails", "refused"),
    Row("range_readings.down", "stale", "fails", "fails", "refused"),
    Row("range_readings.down", "not finite", "fails", "fails", "refused", NAN_DISTANCE),
    Row("range_readings.down", "not finite", "fails", "fails", "refused", INFINITE_DISTANCE),
    # Nothing reads the other range readings yet.
    *(
        Row(f"range_readings.{direction}", case, "passes", "passes", "approved", not_finite)
        for direction in OTHER_RANGES
        for case, not_finite in OTHER_RANGE_CASES
    ),
    Row("battery_voltage", "missing", "fails", "fails", "refused"),
    Row("battery_voltage", "stale", "fails", "fails", "refused"),
    Row("battery_voltage", "not finite", "fails", "fails", "refused", math.nan),
    Row("battery_voltage", "not finite", "fails", "fails", "refused", math.inf),
    # With the latest reading low, the previous one decides (ADR-0069); its age isn't checked. The take-off rule
    # doesn't read it: the low latest reading alone refuses the take-off.
    Row("previous_battery_voltage", "missing", "fails", "fails", "refused", battery_voltage=LOW),
    Row("previous_battery_voltage", "stale", "passes", "passes", "refused", battery_voltage=LOW),
    Row("previous_battery_voltage", "not finite", "fails", "fails", "refused", math.nan, battery_voltage=LOW),
    Row("drone_status", "missing", "fails", "fails", "refused"),
    Row("drone_status", "stale", "fails", "fails", "refused"),
]

NOT_IN_THE_TABLE: dict[str, str] = {
    "time": "the snapshot's own time: every age counts from it",
    "dt": "neither the pre-check nor the take-off rule reads it",
    "is_in_initial_climb": "a flag the adapter sets: never missing, stale or not finite",
    "may_be_flying": "a flag the adapter sets: never missing, stale or not finite",
}
"""Snapshot fields with no rows, and why."""

NO_NOT_FINITE_ROW: dict[str, str] = {
    "drone_status": "flags, never a number",
}
"""Values in the table with no "not finite" row, and why."""


def fresh[T](value: T, age: float = 0.0) -> Stamped[T]:
    return Stamped(value, arrival_time=NOW - age, drone_time=None)


def good_snapshot(*, is_flying: bool, battery_voltage: float) -> Snapshot:
    """Every value fresh and finite, every range read, and the battery at `battery_voltage` a second after a charged
    reading. In flight, the drone hovers at 0.5 m; on the floor, it's armed, still, at the reset point."""
    height = 0.5 if is_flying else 0.0
    side = fresh(RangeReading.at_distance(1.0))
    return Snapshot(
        time=NOW,
        dt=0.05,
        position_estimate=fresh(Vector3(0.0, 0.0, height)),
        velocity_estimate=fresh(Vector3.ZERO),
        velocity_uncertainty=fresh(0.01),
        range_readings=RangeReadings(
            front=side, back=side, left=side, right=side, up=side, down=fresh(RangeReading.at_distance(height))
        ),
        battery_voltage=fresh(battery_voltage),
        previous_battery_voltage=fresh(CHARGED, age=1.0),
        drone_status=fresh(FLYING if is_flying else ARMED),
        is_in_initial_climb=False,
        may_be_flying=is_flying,
    )


def with_one_value_changed(snapshot: Snapshot, row: Row) -> Snapshot:
    field_value: object = snapshot
    for name in row.value.split("."):
        field_value = getattr(field_value, name)
    assert isinstance(field_value, Stamped)
    original = cast(Stamped[object], field_value)
    match row.case:
        case "missing":
            replacement = None
        case "stale":
            replacement = replace(original, arrival_time=snapshot.time - STALE_AGE)
        case "not finite":
            replacement = replace(original, value=row.not_finite)
    if row.value.startswith("range_readings."):
        direction = row.value.removeprefix("range_readings.")
        return replace(snapshot, range_readings=replace(snapshot.range_readings, **{direction: replacement}))
    return replace(snapshot, **{row.value: replacement})


def row_id(row: Row) -> str:
    not_finite_shown = row.not_finite.distance if isinstance(row.not_finite, RangeReading) else row.not_finite
    return f"{row.value} {row.case}" + ("" if not_finite_shown is None else f" {not_finite_shown}")


def test_every_snapshot_value_is_in_the_missing_value_table() -> None:
    snapshot_values = {field.name for field in fields(Snapshot) if field.name != "range_readings"}
    snapshot_values |= {f"range_readings.{field.name}" for field in fields(RangeReadings)}
    in_the_table = {row.value for row in MISSING_VALUE_TABLE}

    assert in_the_table | NOT_IN_THE_TABLE.keys() == snapshot_values
    for value in in_the_table:
        cases = {row.case for row in MISSING_VALUE_TABLE if row.value == value}
        required_cases: set[Case] = {"missing", "stale"}
        if value not in NO_NOT_FINITE_ROW:
            required_cases.add("not finite")
        assert required_cases <= cases, f"{value} needs a row for each of {sorted(required_cases)}"
    assert NO_NOT_FINITE_ROW.keys() <= in_the_table


@pytest.mark.parametrize("row", [pytest.param(row, id=row_id(row)) for row in MISSING_VALUE_TABLE])
def test_the_pre_check_and_a_take_off_do_what_the_missing_value_table_says(row: Row) -> None:
    on_the_floor = with_one_value_changed(good_snapshot(is_flying=False, battery_voltage=row.battery_voltage), row)
    in_flight = with_one_value_changed(good_snapshot(is_flying=True, battery_voltage=row.battery_voltage), row)
    safety_layer = safety_layer_with_defaults(MockAdapterWithDefaults(SimClock()))
    safety_layer.pre_check(on_the_floor)
    take_off = safety_layer.request(TakeOff(1.0))

    assert (
        "fails" if get_safety_pre_check_failures(on_the_floor, SAFETY_TUNING, READING_LIMITS) else "passes",
        "fails" if get_safety_pre_check_failures(in_flight, SAFETY_TUNING, READING_LIMITS) else "passes",
        "approved" if take_off.is_approved else "refused",
    ) == (row.pre_check_on_the_floor, row.pre_check_in_flight, row.take_off)
