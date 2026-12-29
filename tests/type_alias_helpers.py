"""The classes in a type alias, for tests that need a case for each of them."""

import typing


def classes_in(alias: object) -> set[type]:
    """Every class in a type alias's union, through the aliases inside it."""
    if isinstance(alias, typing.TypeAliasType):
        return classes_in(alias.__value__)
    arguments = typing.get_args(alias)
    if not arguments:
        assert isinstance(alias, type)
        return {alias}
    classes: set[type] = set()
    for argument in arguments:
        classes |= classes_in(argument)
    return classes
