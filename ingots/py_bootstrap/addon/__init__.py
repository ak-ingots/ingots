"""The repository of a new addon of the ecosystem: its checks, its workflows, its
changelog and its project, over `ingots/project`; it passes its `make check`."""

__all__ = ("DESCRIPTION", "INCLUDES", "NEXT_STEPS", "Params")

import typing as t
from importlib.metadata import version

from py_bootstrap import params

DESCRIPTION = (
    "The repository of an addon of ak-ingots: Makefile, pyproject, workflows, "
    "changelog, README and its project; passes `make check`"
)

INCLUDES = ["ingots/project"]

NEXT_STEPS = """
Make the repository and check it, in its directory:

    git init -b main && uv lock && git add -A && git commit -m "Start @NAME@"
    make check AGAINST=main

`AGAINST=main` only until there is an `origin/main`. The workflow `release`
calls those of `ak-ingots/ingots-libs`, and needs the environments `testpypi`
and `pypi` of the repository on GitHub. The library the addon integrates goes
to the `dependencies` of `pyproject.toml`, its topics to the `keywords`.
"""

# what goes inside a TOML string: no quote, no backslash, one line
TEXT = r'[^"\\\n]+'


class Params(params.Params):
    name = params.Param(
        pattern=r"ingot(-[a-z][a-z0-9]*)+",
        cli_help="`ingot-<what it integrates>`, as `ingot-kafka`",
    )
    description = params.Param(
        pattern=TEXT,
        cli_help="one line, no full stop, for PyPI, the README and CLAUDE.md",
    )
    class_prefix = params.Param(
        lambda given: _make_prefix(t.cast(Params, given)),
        pattern=r"[A-Z][A-Za-z0-9]*",
        cli_help="what the classes begin with, as `OTel` of `ingot-otel`",
    )
    author = params.Param(
        params.git_config("user.name"), pattern=TEXT, cli_help="the author's name"
    )
    email = params.Param(
        params.git_config("user.email"),
        pattern=r"[^@\s\"]+@[^@\s\"]+",
        cli_help="the author's email",
    )
    parent = params.Param(
        "", pattern="()", cli_help="none: the package is in the root of the repository"
    )

    @params.computed
    def python_name(self) -> str:
        return self.name.replace("-", "_")

    @params.computed
    def upper_name(self) -> str:
        return self.python_name.upper()

    @params.computed
    def configs_prefix(self) -> str:
        return self.class_prefix.upper()

    @params.computed
    def ingots_requirement(self) -> str:
        """The minor of `ingots` it is built by (ADR 0008)."""
        major, minor, *_ = version("ingots").split(".")
        return f"ingots>={major}.{minor}.0,<{major}.{int(minor) + 1}"


def _make_prefix(given: Params) -> str:
    return "".join(word.title() for word in given.name.split("-")[1:])
