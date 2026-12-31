"""A project: the settings, the logging and the project of an addon or an
application, an entry point and a test."""

__all__ = ("DESCRIPTION", "NEXT_STEPS", "Params")

import keyword
import re

from py_bootstrap import params
from py_bootstrap.errors import BootstrapError

from ingots.py_bootstrap import OPTIONAL_DOTTED

DESCRIPTION = (
    "A project: its settings and logging units, the project, an entry "
    "point and a test; with no name, a flat application"
)

NEXT_STEPS = """
Add the units of the application to the project as slots, and run it:

    @RUN_COMMAND@

Each new folder of tests up to `tests/` needs an `__init__.py`, or
`unittest discover` does not find the test.
"""

FLAT_PREFIX = "APP"
FLAT_UNITS = "extensions"
# a package of this name would shadow what the project imports
RESERVED = ("ingots",)


class Params(params.Params):
    name = params.Param(
        "",
        pattern=r"([a-z][a-z0-9]*([-_][a-z0-9]+)*)?",
        cli_help="kebab or snake case; empty: a flat application, "
        "its files straight into the destination",
    )
    parent = params.Param(
        "",
        pattern=OPTIONAL_DOTTED,
        cli_help="the package it goes into, dotted; empty is the root; needs a name",
    )
    class_prefix = params.Param(
        "",
        pattern=r"([A-Z][A-Za-z0-9]*)?",
        cli_help="what the classes begin with, as `OTel` of `ingot-otel`; "
        "empty: made of the name",
    )

    @params.computed
    def is_flat(self) -> str:
        if not self.name:
            if self.parent:
                raise BootstrapError(
                    "`parent` needs a `name`: a flat application has no package"
                )
            return "yes"
        python_name = "_".join(re.split(r"[-_]", self.name))
        if keyword.iskeyword(python_name) or python_name in RESERVED:
            raise BootstrapError(f"`{python_name}` is no name for a package")
        return ""

    @params.computed
    def class_name(self) -> str:
        made = "".join(word.title() for word in self._words.split())
        return self.class_prefix or made

    @params.computed
    def package_path(self) -> str:
        return "." if self.is_flat else self._import_path.replace(".", "/")

    @params.computed
    def tests_path(self) -> str:
        if self.is_flat:
            return "."
        _, _, rest = self._import_path.partition(".")
        return rest.replace(".", "/") if rest else "."

    @params.computed
    def units_dir(self) -> str:
        return FLAT_UNITS if self.is_flat else "."

    @params.computed
    def units_import(self) -> str:
        return f"{FLAT_UNITS}." if self.is_flat else "."

    @params.computed
    def up_import(self) -> str:
        return "" if self.is_flat else "."

    @params.computed
    def root_import(self) -> str:
        return "" if self.is_flat else "."

    @params.computed
    def project_module(self) -> str:
        return "project" if self.is_flat else self._import_path

    @params.computed
    def run_command(self) -> str:
        return "python ." if self.is_flat else f"python -m {self._import_path}"

    @params.computed
    def run_main(self) -> str:
        if self.is_flat:
            return 'runpy.run_path(".", run_name="__main__")'
        return f'runpy.run_module("{self._import_path}", run_name="__main__")'

    @params.computed
    def level_config(self) -> str:
        package = f"{self.class_prefix.upper() or self._upper_name}_LOGGING_LEVEL"
        return "LOGGING_APP_LEVEL" if self.is_flat else package

    @params.computed
    def logger_names(self) -> str:
        package = f'("{self._import_path}",)'
        return f'("{FLAT_UNITS}", "project")' if self.is_flat else package

    @params.computed
    def env_configs_prefix(self) -> str:
        if not self.is_flat:
            return "# env_configs_prefix is inherited from the project it extends"
        return f'env_configs_prefix = "{FLAT_PREFIX}"'

    @params.computed
    def init_doc(self) -> str:
        if self.is_flat:
            return "What the application extends: its settings and logging units."
        return "The project of this package: its settings and logging units."

    @params.computed
    def init_exports(self) -> str:
        if self.is_flat:
            return ""
        project = f"{self.class_name}Project"
        return f'\n__all__ = ("{project}",)\n\nfrom .project import {project}\n'

    @params.computed
    def _words(self) -> str:
        return " ".join(re.split(r"[-_]", self.name)) if self.name else "app"

    @params.computed
    def _python_name(self) -> str:
        return self._words.replace(" ", "_")

    @params.computed
    def _upper_name(self) -> str:
        return self._python_name.upper()

    @params.computed
    def _import_path(self) -> str:
        if self.is_flat:
            return FLAT_UNITS
        parent = f"{self.parent}." if self.parent else ""
        return f"{parent}{self._python_name}"
