"""The bootstraps of the domain: what they build runs, is told and formatted."""

import os
import re
import shlex
import subprocess
import sys
import tempfile
import tomllib
import typing as t
import unittest
from importlib.util import find_spec
from pathlib import Path

from py_bootstrap.discovery import load
from py_bootstrap.errors import (
    BootstrapError,
    InvalidParamError,
    MissingParamsError,
)
from py_bootstrap.plan import apply_plan, make_plan
from py_bootstrap.testing import BootstrapContractMixin, built

black = __import__("black") if find_spec("black") else None

# a repository of an addon, its project and a part of each kind in it
BUILDS: dict[str, dict[str, str]] = {
    "ingots/project": {"name": "demo-shop", "parent": "shop"},
    "ingots/unit": {"name": "orders", "parent": "shop"},
    "ingots/entity": {"name": "order-book", "parent": "shop.orders"},
    "ingots/component": {"name": "redis-cache", "parent": "shop.orders"},
    "ingots/operation": {"name": "place-order", "parent": "shop.orders"},
    "ingots/permission-flags": {"name": "orders", "parent": "shop.orders"},
    "ingots/command": {"name": "report", "parent": "shop.cli"},
    "ingots/test-case": {
        "name": "sign-in",
        "parent": "shop.orders",
        "project": "shop.demo_shop.DemoShopProject",
    },
}

ADDON = {
    "name": "ingot-kafka",
    "description": "Kafka for Ingots",
    "author": "An Author",
    "email": "author@example.com",
}


class DomainTestCase(BootstrapContractMixin, unittest.TestCase):
    DOMAIN = "ingots"
    PARAMS = {**BUILDS, "ingots/addon": ADDON}


class BuiltTestCase(unittest.TestCase):
    """What is built is run, by the commands its author would type."""

    @t.override
    def setUp(self) -> None:
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def build(self, ref: str, params: dict[str, str]) -> str:
        """Builds into the root; the next steps told."""
        plan = make_plan(load(ref), self.root, params)
        apply_plan(plan)
        return "\n".join(plan.next_steps)

    def run_python(self, command: str, code: int = 0, **env: str) -> str:
        done = subprocess.run(
            [sys.executable, *shlex.split(command)],
            cwd=self.root,
            env={**os.environ, **env},
            capture_output=True,
            text=True,
        )
        self.assertEqual(done.returncode, code, done.stderr)
        return done.stdout + done.stderr

    def list_files(self) -> set[str]:
        paths = (path for path in self.root.rglob("*") if path.is_file())
        return {str(path.relative_to(self.root)) for path in paths}

    def test_the_parts_built_into_one_repository_pass_their_tests(self) -> None:
        steps = {ref: self.build(ref, params) for ref, params in BUILDS.items()}
        self.assertEqual(
            self.list_files(),
            {
                "shop/demo_shop/__init__.py",
                "shop/demo_shop/__main__.py",
                "shop/demo_shop/logging.py",
                "shop/demo_shop/project.py",
                "shop/demo_shop/settings.py",
                "shop/orders/__init__.py",
                "shop/orders/order_book.py",
                "shop/orders/permissions.py",
                "shop/orders/place_order.py",
                "shop/orders/redis_cache.py",
                "shop/cli/report.py",
                # they mirror the package without its root
                "tests/demo_shop/__init__.py",
                "tests/demo_shop/test_project.py",
                "tests/orders/__init__.py",
                "tests/orders/test_order_book.py",
                "tests/orders/test_orders.py",
                "tests/orders/test_permissions.py",
                "tests/orders/test_place_order.py",
                "tests/orders/test_redis_cache.py",
                "tests/orders/test_sign_in.py",
                "tests/cli/test_report.py",
            },
        )
        # what the next steps ask for, and the class each names is the one built
        for ref, text in steps.items():
            for cls in re.findall(r"= \w+\((\w+)\)$", text, re.M):
                sources = "".join(p.read_text() for p in self.root.rglob("*.py"))
                self.assertIn(f"class {cls}(", sources, ref)
        for folder in ("shop", "shop/cli", "tests", "tests/cli"):
            (self.root / folder / "__init__.py").touch()
        ran = self.run_python("-m unittest discover -s tests -t . -v")
        for path in self.root.rglob("test_*.py"):
            self.assertIn(f"{path.parent.name}.{path.stem}.", ran)

    def test_a_project_with_no_name_is_a_flat_application(self) -> None:
        steps = self.build("ingots/project", {})
        self.assertEqual(
            self.list_files(),
            {
                "__main__.py",
                "project.py",
                "extensions/__init__.py",
                "extensions/logging.py",
                "extensions/settings.py",
                "tests/__init__.py",
                "tests/test_project.py",
            },
        )
        self.run_python("-m unittest discover -s tests -t .")
        self.assertIn("    python .\n", steps)
        shown = self.run_python(". settings list", APP_LOGGING_APP_LEVEL="ERROR")
        self.assertRegex(shown, "LOGGING_APP_LEVEL = ERROR")
        self.run_python(". --config IS_STRICT_CONFIGS=x settings list", code=1)
        (self.root / "show.py").write_text(
            "from project import AppProject\n"
            "project = AppProject()\n"
            "print(*project.logging.build_loggers())\n"
        )
        loggers = self.run_python("show.py")
        self.assertLessEqual({"extensions", "project"}, set(loggers.split()))

    def test_a_named_project_is_a_package_run_by_its_path(self) -> None:
        steps = self.build("ingots/project", BUILDS["ingots/project"])
        self.assertIn("    python -m shop.demo_shop\n", steps)
        shown = self.run_python(
            "-m shop.demo_shop settings list", INGOT_DEMO_SHOP_LOGGING_LEVEL="ERROR"
        )
        self.assertRegex(shown, "DEMO_SHOP_LOGGING_LEVEL = ERROR")

    def test_the_classes_of_a_project_take_the_prefix_given(self) -> None:
        params = {"name": "ingot-otel", "class_prefix": "OTel"}
        self.build("ingots/project", params)
        for path, told in (
            ("project.py", "class OTelProject(Project)"),
            ("settings.py", "    OTEL_LOGGING_LEVEL = "),
            ("logging.py", 'for name in ("ingot_otel",):'),
        ):
            self.assertIn(told, (self.root / "ingot_otel" / path).read_text())
        (self.root / "tests/__init__.py").touch()
        self.run_python("-m unittest discover -s tests -t .")

    def test_an_addon_is_a_repository_with_its_project(self) -> None:
        self.build("ingots/addon", ADDON)
        self.assertEqual(
            self.list_files(),
            {
                ".github/workflows/ci.yml",
                ".github/workflows/release.yml",
                ".gitignore",
                "CHANGELOG.md",
                "CLAUDE.md",
                "LICENSE",
                "Makefile",
                "README.md",
                "changelog.d/+project.added.md",
                "changelog.d/README.md",
                "changelog.d/_template.md",
                "ingot_kafka/__init__.py",
                "ingot_kafka/__main__.py",
                "ingot_kafka/logging.py",
                "ingot_kafka/project.py",
                "ingot_kafka/py.typed",
                "ingot_kafka/settings.py",
                "pyproject.toml",
                "tests/__init__.py",
                "tests/test_canary.py",
                "tests/test_project.py",
            },
        )
        self.run_python("-m unittest tests.test_project")
        shown = self.run_python(
            "-m ingot_kafka settings list", INGOT_KAFKA_LOGGING_LEVEL="ERROR"
        )
        self.assertRegex(shown, "KAFKA_LOGGING_LEVEL = ERROR")
        project = tomllib.loads((self.root / "pyproject.toml").read_text())["project"]
        self.assertEqual(project["name"], "ingot-kafka")
        self.assertEqual(
            project["authors"], [{"name": "An Author", "email": "author@example.com"}]
        )
        [ingots] = project["dependencies"]
        self.assertRegex(ingots, r"^ingots>=0\.\d+\.0,<0\.\d+$")

    def test_the_readme_of_an_addon_integrates_it(self) -> None:
        self.build("ingots/addon", {**ADDON, "class_prefix": "KAFKA"})
        [code] = re.findall(
            r"```python\n(.*?)```", (self.root / "README.md").read_text(), re.S
        )
        (self.root / "show.py").write_text(f"{code}\nprint(AppProject())\n")
        self.assertIn("AppProject", self.run_python("show.py"))
        configs = (self.root / "ingot_kafka/settings.py").read_text()
        self.assertIn("class KAFKAConfigs(Configs)", configs)

    def test_the_project_is_imported_for_its_types_from_where_it_is(self) -> None:
        # under TYPE_CHECKING: running it does not tell
        for params, path, imported in (
            ({}, "extensions/logging.py", "from project import AppProject"),
            ({"name": "shop"}, "shop/logging.py", "from .project import ShopProject"),
        ):
            with self.subTest(path), built("ingots/project", params) as out:
                self.assertIn(f"    {imported}\n", (out / path).read_text())

    def test_a_test_case_with_no_package_to_mirror_goes_to_the_tests(self) -> None:
        params = {"name": "shop", "project": "shop.project.ShopProject"}
        for parent in ({}, {"parent": "shop"}):
            with (
                self.subTest(parent),
                built("ingots/test-case", {**params, **parent}) as out,
            ):
                self.assertTrue((out / "tests/test_shop.py").is_file())


class ToldAndFormattedTestCase(unittest.TestCase):
    def test_the_next_steps_are_told_filled_in(self) -> None:
        for ref, params in BUILDS.items():
            with self.subTest(ref):
                steps = make_plan(load(ref), Path("nowhere"), params).next_steps
                self.assertTrue(steps)
                self.assertNotRegex("\n".join(steps), r"@[A-Z_]+@")

    def test_the_files_built_are_formatted(self) -> None:
        cases = [*BUILDS.items(), ("ingots/project", {})]
        cases += [("ingots/project", {"name": "ingot-otel", "class_prefix": "OTel"})]
        cases += [("ingots/addon", ADDON)]
        # a name of one word and a short parent wrap the lines otherwise
        cases += [
            (ref, {**params, "name": "shop", "parent": "ingot_shop"})
            for ref, params in BUILDS.items()
        ]
        for ref, params in cases:
            with self.subTest(ref=ref, params=params), built(ref, params) as out:
                for path in sorted(out.rglob("*.py")):
                    text = path.read_text()
                    for number, line in enumerate(text.splitlines(), 1):
                        self.assertLessEqual(len(line), 88, f"{path.name}:{number}")
                    if black is not None:
                        formatted = black.format_str(text, mode=black.Mode())
                        self.assertEqual(text, formatted, path.name)


class RefusedTestCase(unittest.TestCase):
    def assertRefused(
        self, ref: str, error: type[BootstrapError], told: str, **params: str
    ) -> None:
        with (
            self.subTest(ref=ref, params=params),
            self.assertRaisesRegex(error, told),
            built(ref, params),
        ):
            pass

    def test_a_part_needs_the_package_it_goes_into(self) -> None:
        for ref in BUILDS.keys() - {"ingots/project", "ingots/test-case"}:
            self.assertRefused(ref, MissingParamsError, "parent", name="shop")
            for parent in ("Shop", "a..b", "a/b"):
                self.assertRefused(
                    ref, InvalidParamError, "parent", name="shop", parent=parent
                )

    def test_a_project_in_a_package_needs_a_name_of_one(self) -> None:
        ref = "ingots/project"
        self.assertRefused(ref, BootstrapError, "needs a `name`", parent="shop")
        for name in ("for", "ingots"):  # a keyword, a package it would shadow
            self.assertRefused(ref, BootstrapError, "no name for a package", name=name)

    def test_an_addon_is_named_so_and_is_in_the_root(self) -> None:
        for given in (
            {"name": "kafka"},
            {"name": "ingot_kafka"},
            {"parent": "shop"},
            {"description": 'Kafka "for" Ingots'},
        ):
            [param] = given
            self.assertRefused(
                "ingots/addon", InvalidParamError, param, **{**ADDON, **given}
            )

    def test_a_test_case_needs_the_path_of_a_class(self) -> None:
        for project in ("shop.project", "ShopProject"):
            self.assertRefused(
                "ingots/test-case",
                InvalidParamError,
                "project",
                name="shop",
                project=project,
            )
