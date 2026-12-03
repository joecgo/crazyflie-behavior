"""Helpers that put values into words for log messages, shared by the drone package and the programs."""


def yes_or_no(is_yes: bool) -> str:
    """The word "yes" or "no", for a log message."""
    return "yes" if is_yes else "no"
