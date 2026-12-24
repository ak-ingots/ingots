"""The permission flags of a unit, in the module ``permissions`` of its package."""

from py_bootstrap.params import NameParams, Param, computed

DESCRIPTION = "The permission flags of a unit, in its package, and a test"


class Params(NameParams):
    parent = Param(
        "",
        pattern=r"([a-z_][a-z0-9_]*(\.[a-z_][a-z0-9_]*)*)?",
        cli_help="the package of the unit the module goes into, dotted; "
        "empty is the root",
    )

    @computed
    def import_path(self) -> str:
        return f"{self.parent}.permissions" if self.parent else "permissions"

    @computed
    def parent_dir(self) -> str:
        return self.parent.replace(".", "/") + "/" if self.parent else ""

    @computed
    def tests_parent_dir(self) -> str:
        _, _, rest = self.parent.partition(".")
        return rest.replace(".", "/") + "/" if rest else ""
