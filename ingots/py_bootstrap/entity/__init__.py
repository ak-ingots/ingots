"""An entity, what a project is made of, in a module."""

from py_bootstrap.params import NameParams, Param, computed

DESCRIPTION = "An entity, the class of a role in a unit, and a test"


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

    @computed
    def entity_import(self) -> str:
        line = f"from {self.import_path} import {self.class_name}"
        if len(line) <= 88:
            return line
        return f"from {self.import_path} import (\n    {self.class_name},\n)"
