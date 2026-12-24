"""A command of the command line and its group, in a module."""

__all__ = ("DESCRIPTION", "Params")

from py_bootstrap.params import Param

from ingots.py_bootstrap import DOTTED
from ingots.py_bootstrap import Params as DomainParams

DESCRIPTION = "A command with its group of the command line, and a test"


class Params(DomainParams):
    parent = Param(
        pattern=DOTTED,
        cli_help="the package the module goes into, dotted: `<addon>.cli` in an "
        "addon, `extensions` in an application",
    )
