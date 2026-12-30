"""The classes in a type alias, for tests that need a case for each of them."""

import typing

import pytest
from _pytest.mark.structures import ParameterSet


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


def one_case_per_class_in(alias: object) -> list[ParameterSet]:
    """One test case per class, for `pytest.mark.parametrize`. A test that looks up its example by the class fails for a
    new class until it has one."""
    return [
        pytest.param(a_class, id=a_class.__name__) for a_class in sorted(classes_in(alias), key=lambda c: c.__name__)
    ]
