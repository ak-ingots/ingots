"""A unit, the domain of an application or of an addon, in its own package."""

from py_bootstrap.params import NameParams, Param, computed

DESCRIPTION = "A unit: the package of a domain, its unit and a test of it"


class Params(NameParams):
    parent = Param(
        "",
        pattern=r"([a-z_][a-z0-9_]*(\.[a-z_][a-z0-9_]*)*)?",
        cli_help="the package the unit goes into, dotted; empty is the root",
    )

    @computed
    def import_path(self) -> str:
        return f"{self.parent}.{self.python_name}" if self.parent else self.python_name

    @computed
    def parent_dir(self) -> str:
        return self.parent.replace(".", "/") + "/" if self.parent else ""

    @computed
    def tests_parent_dir(self) -> str:
        _, _, rest = self.parent.partition(".")
        return rest.replace(".", "/") + "/" if rest else ""
