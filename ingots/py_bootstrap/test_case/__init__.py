"""The test case of a project, in a module of the tests."""

__all__ = ("DESCRIPTION", "NEXT_STEPS", "Params")

from py_bootstrap.params import NameParams, Param, computed

from ingots.py_bootstrap import DOTTED, OPTIONAL_DOTTED, mirrored

DESCRIPTION = "The test case of a project, run on a project of the fixture"

NEXT_STEPS = """
Each new folder of tests up to `tests/` needs an `__init__.py`, or
`unittest discover` does not find the tests.
"""


class Params(NameParams):
    project = Param(
        pattern=rf"{DOTTED}\.[A-Z][A-Za-z0-9]*",
        cli_help="the dotted path of the project class, as `shop.project.ShopProject`",
    )
    parent = Param(
        "",
        pattern=OPTIONAL_DOTTED,
        cli_help="the package the tests mirror, dotted, as of the other "
        "bootstraps: `<addon>.sessions` goes into `tests/sessions/`; empty "
        "is `tests/`",
    )

    @computed
    def tests_parent_dir(self) -> str:
        return mirrored(self.parent)

    @computed
    def project_module(self) -> str:
        module, _, _ = self.project.rpartition(".")
        return module

    @computed
    def project_class(self) -> str:
        _, _, class_name = self.project.rpartition(".")
        return class_name
