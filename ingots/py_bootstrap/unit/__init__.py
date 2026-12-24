"""A unit, the domain of an application or of an addon, in its own package."""

__all__ = ("DESCRIPTION", "NEXT_STEPS", "Params")

from py_bootstrap.params import Param

from ingots.py_bootstrap import DOTTED
from ingots.py_bootstrap import Params as DomainParams

DESCRIPTION = "A unit: the package of a domain, its unit and a test of it"

NEXT_STEPS = """
Put the unit in a slot of the project, or of the unit owning this domain:

    @PYTHON_NAME@ = Slot(@CLASS_NAME@Unit)

Each new folder of tests up to `tests/` needs an `__init__.py`, or
`unittest discover` does not find the test.
"""


class Params(DomainParams):
    parent = Param(
        pattern=DOTTED,
        cli_help="the package the unit goes into, dotted, as `ingot_shop`",
    )
