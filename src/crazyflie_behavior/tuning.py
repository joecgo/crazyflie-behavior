"""The base every tuning group inherits, and the override range a tuning value may have (ADR-0115, ADR-0116).

A tuning group is a frozen dataclass in the package that uses it. Its defaults are the values a run flies
unless `--set` overrides one, and only a value with an override range can be overridden.
"""

import math
from dataclasses import dataclass, field, fields
from typing import ClassVar

_OVERRIDE_RANGE = "override_range"
"""The key of a field's override range in its metadata."""


@dataclass(frozen=True, slots=True)
class OverrideRange:
    """The values a tuning value may be set to for one run (ADR-0116). A missing bound is infinity."""

    lowest: float
    highest: float
    unit: str
    """Printed after the bounds in a refusal, such as "m"."""

    def __post_init__(self) -> None:
        # Raised on import, where `make_overridable_field` declares the range, so every run and test fails.
        if math.isnan(self.lowest) or math.isnan(self.highest) or self.lowest > self.highest:
            raise ValueError(f"An override range needs its lowest at or below its highest: {self}")
        if math.isinf(self.lowest) and math.isinf(self.highest):
            raise ValueError("An override range needs at least one bound")

    def __contains__(self, value: float) -> bool:
        return self.lowest <= value <= self.highest

    def __str__(self) -> str:
        if math.isinf(self.highest):
            return f"{self.lowest:g} {self.unit} or more"
        if math.isinf(self.lowest):
            return f"up to {self.highest:g} {self.unit}"
        return f"{self.lowest:g}-{self.highest:g} {self.unit}"


def make_overridable_field[T: (int, float)](
    default: T, *, lowest: float = -math.inf, highest: float = math.inf, unit: str
) -> T:
    """Returns a tuning group's field whose value `--set` may override within its range (ADR-0116). `unit` is the
    value's, such as "m", so a refusal names it.

    The default must be inside the range: one outside raises ValueError on import.
    """
    override_range = OverrideRange(lowest, highest, unit)
    if default not in override_range:
        raise ValueError(f"A default must be inside its override range, {override_range}: {default}")
    return field(default=default, metadata={_OVERRIDE_RANGE: override_range})


@dataclass(frozen=True, slots=True)
class TuningGroup:
    """A named set of tuning values that do one job (ADR-0115). Each group is a frozen dataclass inheriting it."""

    NAME: ClassVar[str]
    """The group's name in the log, the recording and `--set`, such as "safety"."""


def get_tuning_values_for(group: TuningGroup) -> tuple[tuple[str, float | int], ...]:
    """Returns each of the group's tuning values with its name, in the order the group declares them."""
    values: list[tuple[str, float | int]] = []
    for value_field in fields(group):
        value: object = getattr(group, value_field.name)
        if isinstance(value, bool) or not isinstance(value, int | float):
            raise TypeError(f"{group.NAME}.{value_field.name} isn't a number: {value!r}")
        values.append((value_field.name, value))
    return tuple(values)


def get_override_range_for(group: TuningGroup, name: str) -> OverrideRange | None:
    """Returns the override range of the group's tuning value `name`, or None if it has none. Raises KeyError if
    the group has no value named `name`."""
    for value_field in fields(group):
        if value_field.name == name:
            override_range: object = value_field.metadata.get(_OVERRIDE_RANGE)
            return override_range if isinstance(override_range, OverrideRange) else None
    raise KeyError(name)
