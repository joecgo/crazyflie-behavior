"""The tuning groups a run builds once at start-up, logs, records and passes down, after its tuning overrides
(ADR-0115, ADR-0116).
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass, field, fields, replace

from crazyflie_behavior.drone.crazyflie.adapter_tuning import (
    DroneProfile,
    LinkTuning,
    LogPeriods,
)
from crazyflie_behavior.loop.tick_step import TickTuning
from crazyflie_behavior.reading_limits import ReadingLimits
from crazyflie_behavior.recording.encoding import TuningGroupRecord
from crazyflie_behavior.safety.limits import DecisionTuning, SafetyTuning
from crazyflie_behavior.take_off_and_landing_tuning import TakeOffAndLandingTuning
from crazyflie_behavior.tuning import TuningGroup, get_override_range_for, get_tuning_values_for


@dataclass(frozen=True, slots=True)
class SharedFlightTuning:
    """The part of a `FlightTuning` every program shares: the tuning groups every run has, whichever adapter it uses.
    Each is built once, so the safety rules and the adapter get the same ones."""

    reading_limits: ReadingLimits = field(default_factory=ReadingLimits)
    safety: SafetyTuning = field(default_factory=SafetyTuning)
    take_off_and_landing: TakeOffAndLandingTuning = field(default_factory=TakeOffAndLandingTuning)
    link: LinkTuning = field(default_factory=LinkTuning)
    log_periods: LogPeriods = field(default_factory=LogPeriods)
    drone_profile: DroneProfile = field(default_factory=DroneProfile)
    tick: TickTuning = field(default_factory=TickTuning)

    @property
    def decision(self) -> DecisionTuning:
        """The groups the behavior and the safety rules decide with, for the tick step. The adapter gets the same
        `reading_limits` and `take_off_and_landing`."""
        return DecisionTuning(
            safety=self.safety, reading_limits=self.reading_limits, take_off_and_landing=self.take_off_and_landing
        )

    def get_groups(self) -> tuple[TuningGroup, ...]:
        """Returns the shared tuning groups, in the order the log lists them."""
        return (
            self.reading_limits,
            self.safety,
            self.take_off_and_landing,
            self.link,
            self.log_periods,
            self.drone_profile,
            self.tick,
        )


@dataclass(frozen=True, slots=True)
class TuningOverride:
    """A tuning value set for one run with `--set`, and its default (ADR-0116)."""

    group_name: str
    name: str
    value: float | int
    default: float | int


@dataclass(frozen=True, slots=True)
class FlightTuning:
    """A flight's tuning groups, after its tuning overrides: the shared ones, then its program's own."""

    shared: SharedFlightTuning
    own: tuple[TuningGroup, ...]
    overrides: tuple[TuningOverride, ...] = ()

    def get_groups(self) -> tuple[TuningGroup, ...]:
        """Returns every tuning group: the shared ones, then the program's own."""
        return (*self.shared.get_groups(), *self.own)

    def get_own_group[G: TuningGroup](self, kind: type[G]) -> G:
        """Returns the program's own tuning group of class `kind`. Raises LookupError if there is none: a bug in the
        program."""
        for group in self.own:
            if isinstance(group, kind):
                return group
        raise LookupError(f"This run has no {kind.NAME} tuning group")

    def get_group_records(self) -> tuple[TuningGroupRecord, ...]:
        """Returns every tuning group as the recording's header keeps it."""
        return tuple(TuningGroupRecord(group.NAME, get_tuning_values_for(group)) for group in self.get_groups())

    def get_override_for(self, group_name: str, name: str) -> TuningOverride | None:
        """Returns the tuning override of the value `name` in the group named `group_name`, or None if it isn't
        overridden."""
        return next(
            (override for override in self.overrides if (override.group_name, override.name) == (group_name, name)),
            None,
        )


def build_flight_tuning(
    shared: SharedFlightTuning, own: tuple[TuningGroup, ...], set_arguments: Sequence[str]
) -> FlightTuning:
    """Returns a new FlightTuning: `shared` and `own` with each `--set GROUP.NAME=VALUE` applied (ADR-0116).

    Raises ValueError with the reason for the first one refused: no such group or value, no override range,
    a value that isn't a finite number, isn't whole when it has to be or is outside the range, or the same
    value set twice.
    """
    groups = (*shared.get_groups(), *own)
    groups_by_name = {group.NAME: group for group in groups}
    if len(groups_by_name) != len(groups):
        raise RuntimeError(f"Two tuning groups share a name: {[group.NAME for group in groups]}")  # a bug
    overrides: list[TuningOverride] = []
    for argument in set_arguments:
        override = _parse_tuning_override(argument, groups_by_name)
        if any(
            (earlier_override.group_name, earlier_override.name) == (override.group_name, override.name)
            for earlier_override in overrides
        ):
            raise ValueError(f"{override.group_name}.{override.name} is set twice")
        overrides.append(override)
        group = groups_by_name[override.group_name]
        groups_by_name[override.group_name] = replace(group, **{override.name: override.value})
    overridden_shared = replace(
        shared,
        **{value_field.name: groups_by_name[getattr(shared, value_field.name).NAME] for value_field in fields(shared)},
    )
    return FlightTuning(overridden_shared, tuple(groups_by_name[group.NAME] for group in own), tuple(overrides))


def _parse_tuning_override(argument: str, groups_by_name: dict[str, TuningGroup]) -> TuningOverride:
    """Returns one `--set` argument as a tuning override. Raises ValueError with why it's refused (ADR-0116)."""
    target, equals, value_text = argument.partition("=")
    group_name, dot, name = target.partition(".")
    if not (equals and dot and group_name and name and value_text):
        raise ValueError(f"expected GROUP.NAME=VALUE: {argument}")
    group = groups_by_name.get(group_name)
    if group is None:
        raise ValueError(f"no tuning group is named {group_name}")
    try:
        value_range = get_override_range_for(group, name)
    except KeyError:
        raise ValueError(f"{group_name} has no tuning value named {name}") from None
    if value_range is None:
        raise ValueError(f"{group_name}.{name} has no override range, so it can't be set for one run")
    default: float | int = getattr(group, name)
    is_whole_number = isinstance(default, int)
    try:
        value = int(value_text) if is_whole_number else float(value_text)
    except ValueError:
        kind = "a whole number" if is_whole_number else "a number"
        raise ValueError(f"{group_name}.{name} must be {kind}: {value_text}") from None
    if not math.isfinite(value):
        raise ValueError(f"{group_name}.{name} must be finite: {value_text}")
    if value not in value_range:
        raise ValueError(f"{group_name}.{name} must be {value_range}: {value_text}")
    return TuningOverride(group_name, name, value, default)
