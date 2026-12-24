"""The permission flags of a unit, in the module ``permissions`` of its package."""

__all__ = ("DESCRIPTION", "NEXT_STEPS", "Params")

import typing as t

from py_bootstrap.params import Param, computed

from ingots.py_bootstrap import DOTTED
from ingots.py_bootstrap import Params as DomainParams

DESCRIPTION = "The permission flags of a unit, in its package, and a test"

NEXT_STEPS = """
Bind the flags in the unit that owns the operations, one declared as
`class ...(OperationsOwner, Unit)`:

    from ingots.defaults.operations import PermissionsSlot

    permissions = PermissionsSlot(@CLASS_NAME@Flags)

A new package `@PARENT@` needs an `__init__.py` too.

Each new folder of tests up to `tests/` needs an `__init__.py`, or
`unittest discover` does not find the test.
"""


class Params(DomainParams):
    parent = Param(
        pattern=DOTTED,
        cli_help="the package of the unit the module goes into, dotted",
    )

    @computed
    @t.override
    def import_path(self) -> str:
        return f"{self.parent}.permissions"
