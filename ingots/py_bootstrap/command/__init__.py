"""A command of the command line and its group, in a module."""

from py_bootstrap.params import NameParams, Param, computed

DESCRIPTION = "A command with its group of the command line, and a test"


class Params(NameParams):
    parent = Param(
        "",
        pattern=r"([a-z_][a-z0-9_]*(\.[a-z_][a-z0-9_]*)*)?",
        cli_help="the package the module goes into, dotted: `<addon>.cli` in an "
        "addon, `extensions` in an application; empty is the root",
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
    def unit_import(self) -> str:
        line = f"from {self.import_path} import {self.class_name}CommandsUnit"
        if len(line) <= 88:
            return line
        return (
            f"from {self.import_path} import (\n    {self.class_name}CommandsUnit,\n)"
        )
