"""Helpers for log messages, shared by the drone package and the programs: the text of a value, such as "yes" or
"no", and whether a once-per-streak line is due (ADR-0100, ADR-0111)."""


def format_yes_or_no(is_yes: bool) -> str:
    """The word "yes" or "no", for a log message."""
    return "yes" if is_yes else "no"


class Streak:
    """Whether a repeating condition is new: true once, then false until it ends (ADR-0111)."""

    def __init__(self) -> None:
        self._is_running = False

    def start(self) -> bool:
        """Call each time the condition holds: it marks the streak running. True only the first time in a streak."""
        is_new = not self._is_running
        self._is_running = True
        return is_new

    def end(self) -> None:
        """Call each time the condition doesn't hold, or at an event that starts a new streak."""
        self._is_running = False
