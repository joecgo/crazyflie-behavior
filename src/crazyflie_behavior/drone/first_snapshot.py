"""Every command but the emergency stop raises before the first snapshot, in both adapters: `@after_first_snapshot`
checks before the command's body runs (ADR-0104, ADR-0105)."""

import functools
from collections.abc import Callable
from typing import Concatenate, Protocol

NO_SNAPSHOT_MESSAGE = "No snapshot yet: a command comes after update_take_off_and_landing()."


class HasSnapshot(Protocol):
    @property
    def has_snapshot(self) -> bool:
        """Whether an update has been given a snapshot since `connect()`."""
        ...


def after_first_snapshot[A: HasSnapshot, **P, R](
    command: Callable[Concatenate[A, P], R],
) -> Callable[Concatenate[A, P], R]:
    """Raise `RuntimeError` until the first snapshot, before the command checks its arguments or sends anything."""

    @functools.wraps(command)
    def checked(adapter: A, /, *args: P.args, **kwargs: P.kwargs) -> R:
        if not adapter.has_snapshot:
            raise RuntimeError(NO_SNAPSHOT_MESSAGE)
        return command(adapter, *args, **kwargs)

    return checked
