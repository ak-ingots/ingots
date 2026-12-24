"""The permission flags of a unit, in the module ``permissions`` of its package."""

__all__ = ("DESCRIPTION", "Params")

import typing as t

from py_bootstrap.params import Param, computed

from ingots.py_bootstrap import DOTTED
from ingots.py_bootstrap import Params as DomainParams

DESCRIPTION = "The permission flags of a unit, in its package, and a test"


class Params(DomainParams):
    parent = Param(
        pattern=DOTTED,
        cli_help="the package of the unit the module goes into, dotted",
    )

    @computed
    @t.override
    def import_path(self) -> str:
        return f"{self.parent}.permissions"
