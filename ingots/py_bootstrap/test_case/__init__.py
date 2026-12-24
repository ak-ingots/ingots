"""The test case of a project, in a module of the tests."""

from py_bootstrap.params import NameParams, Param, computed

DESCRIPTION = "The test case of a project, run on a project of the fixture"


class Params(NameParams):
    project = Param(
        pattern=r"[a-z_][a-z0-9_]*(\.[a-z_][a-z0-9_]*)*\.[A-Z][A-Za-z0-9]*",
        cli_help="the dotted path of the project class, as `shop.project.ShopProject`",
    )
    parent = Param(
        "",
        pattern=r"([a-z_][a-z0-9_]*(\.[a-z_][a-z0-9_]*)*)?",
        cli_help="the package the tests mirror, dotted, as of the other "
        "bootstraps: `<addon>.sessions` goes into `tests/sessions/`; empty "
        "is `tests/`",
    )

    @computed
    def project_module(self) -> str:
        module, _, _ = self.project.rpartition(".")
        return module

    @computed
    def project_class(self) -> str:
        _, _, class_name = self.project.rpartition(".")
        return class_name

    @computed
    def tests_parent_dir(self) -> str:
        _, _, rest = self.parent.partition(".")
        return rest.replace(".", "/") + "/" if rest else ""
