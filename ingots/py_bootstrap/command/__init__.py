"""A command of the command line and its group, in a module."""

__all__ = ("DESCRIPTION", "NEXT_STEPS", "Params")

from py_bootstrap.params import Param

from ingots.py_bootstrap import DOTTED
from ingots.py_bootstrap import Params as DomainParams

DESCRIPTION = "A command with its group of the command line, and a test"

NEXT_STEPS = """
Put the group in a slot of the `CommandsUnit` above it: the one of the
addon, or, in an application, a subclass of `CliUnit` set as the slot `cli`
of the project:

    @PYTHON_NAME@ = Slot(@CLASS_NAME@CommandsUnit)

The command is then run as `@HYPHEN_NAME@ run` under that group.

A new package `@PARENT@` needs an `__init__.py` too.

Each new folder of tests up to `tests/` needs an `__init__.py`, or
`unittest discover` does not find the test.
"""


class Params(DomainParams):
    parent = Param(
        pattern=DOTTED,
        cli_help="the package the module goes into, dotted: `<addon>.cli` in an "
        "addon, `extensions` in an application",
    )
