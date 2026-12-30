"""How log messages put a value into words, shared by the drone package, the tick step and the programs (ADR-0100)."""


def format_yes_or_no(is_yes: bool) -> str:
    """The word "yes" or "no", for a log message."""
    return "yes" if is_yes else "no"
