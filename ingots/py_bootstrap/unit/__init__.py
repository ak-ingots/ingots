"""A unit, the domain of an application or of an addon, in its own package."""

__all__ = ("DESCRIPTION", "Params")

from py_bootstrap.params import Param

from ingots.py_bootstrap import DOTTED
from ingots.py_bootstrap import Params as DomainParams

DESCRIPTION = "A unit: the package of a domain, its unit and a test of it"


class Params(DomainParams):
    parent = Param(
        pattern=DOTTED,
        cli_help="the package the unit goes into, dotted, as `ingot_shop`",
    )
