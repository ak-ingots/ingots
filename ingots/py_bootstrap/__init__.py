"""The domain ``ingots`` of py-bootstrap: the parts of an application of
ingots, ``ingots/<name>``."""

__all__ = (
    "addon",
    "command",
    "component",
    "entity",
    "operation",
    "permission_flags",
    "project",
    "test_case",
    "unit",
)

from py_bootstrap.params import NameParams, Param, computed

DOTTED = r"[a-z_][a-z0-9_]*(\.[a-z_][a-z0-9_]*)*"
OPTIONAL_DOTTED = rf"({DOTTED})?"


def mirrored(parent: str) -> str:
    """The directory of the tests of a package: the package without its root."""
    _, _, rest = parent.partition(".")
    return rest.replace(".", "/") + "/" if rest else ""


class Params(NameParams):
    """What the parts of an application share: the package a part goes into,
    where its module is and where its test, mirroring the package without
    its root."""

    parent = Param(
        pattern=DOTTED,
        cli_help="the package the module goes into, dotted, as `ingot_shop.orders`",
    )

    @computed
    def import_path(self) -> str:
        return f"{self.parent}.{self.python_name}"

    @computed
    def parent_dir(self) -> str:
        return self.parent.replace(".", "/") + "/"

    @computed
    def tests_parent_dir(self) -> str:
        return mirrored(self.parent)
