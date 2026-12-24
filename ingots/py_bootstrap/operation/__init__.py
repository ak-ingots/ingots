"""An operation, a brick of the business logic with its parameters, in a module."""

from py_bootstrap.params import NameParams, Param, computed

DESCRIPTION = "An operation, its parameters and a test"


class Params(NameParams):
    parent = Param(
        "",
        pattern=r"([a-z_][a-z0-9_]*(\.[a-z_][a-z0-9_]*)*)?",
        cli_help="the package the module goes into, dotted; empty is the root",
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
