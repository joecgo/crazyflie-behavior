"""Every program's tuning values (ADR-0115), checked against a committed copy.

TODO: remove this file and the copy once the tuning values are dataclasses (ADR-0115's phase 2, backlog #194).
Until then they show that the move changed no value.
"""

import json
from pathlib import Path

from crazyflie_behavior.behaviors.hover_test import TAKE_OFF_HEIGHT
from crazyflie_behavior.programs.failsafe import FAILSAFE_TAKE_OFF_HEIGHT, failsafe_tuning_groups
from crazyflie_behavior.programs.hover import hover_test_tuning_group
from crazyflie_behavior.programs.rescue_landing import rescue_landing_tuning_group
from crazyflie_behavior.programs.tuning_values import shared_tuning_groups
from crazyflie_behavior.recording.encoding import TuningGroup

DUMP = Path(__file__).parent / "tuning_values_before_phase_2.json"
"""Every tuning value before the move, one object per tuning group."""


def every_tuning_group() -> tuple[TuningGroup, ...]:
    return (
        *shared_tuning_groups(),
        hover_test_tuning_group(TAKE_OFF_HEIGHT),
        *failsafe_tuning_groups(FAILSAFE_TAKE_OFF_HEIGHT),
        rescue_landing_tuning_group(),
    )


def json_text(values_by_group: object) -> str:
    """As text, 43000 and 43000.0 differ. Compared as numbers, they're equal."""
    return json.dumps(values_by_group, indent=2, sort_keys=True)


def test_the_tuning_values_match_the_committed_dump() -> None:
    values_by_group = {group.name: dict(group.values) for group in every_tuning_group()}

    assert json_text(values_by_group) == json_text(json.loads(DUMP.read_bytes()))
