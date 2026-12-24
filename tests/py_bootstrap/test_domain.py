import re
import subprocess
import sys
import tempfile
import unittest
from dataclasses import dataclass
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


def assert_generated_files_are_formatted(
    case: unittest.TestCase, ref: str, cases: tuple[dict[str, str], ...]
) -> None:
    for params in cases:
        with case.subTest(ref=ref, params=params), built(ref, params) as out:
            for path in sorted(out.rglob("*.py")):
                text = path.read_text()
                compile(text, str(path), "exec")
                for number, line in enumerate(text.splitlines(), 1):
                    case.assertLessEqual(len(line), 88, f"{path.name}:{number}")
                if black is not None:
                    formatted = black.format_str(text, mode=black.Mode())
                    case.assertEqual(text, formatted, path.name)


NAMES: tuple[dict[str, str], ...] = (
    {"name": "shop", "parent": "ingot_shop"},
    {"name": "demo-shop", "parent": "ingot_shop.cli"},
    {"name": "payment-gateway-adapter", "parent": "ingot_notify.channels.providers"},
)


class DomainTestCase(BootstrapContractMixin, unittest.TestCase):
    DOMAIN = "ingots"
    PARAMS = {
        "ingots/unit": {"name": "demo-shop", "parent": "ingot_shop.orders"},
        "ingots/project": {"name": "demo-shop"},
        "ingots/command": {"name": "demo-shop", "parent": "ingot_shop.orders"},
        "ingots/entity": {"name": "demo-shop", "parent": "ingot_shop.orders"},
        "ingots/component": {"name": "demo-shop", "parent": "ingot_shop.orders"},
        "ingots/operation": {"name": "demo-shop", "parent": "ingot_shop.orders"},
        "ingots/permission-flags": {"name": "demo-shop", "parent": "ingot_shop.orders"},
        "ingots/test-case": {
            "name": "demo-shop",
            "project": "demo.project.DemoProject",
        },
    }


# the class each NEXT_STEPS of the domain names, as the build defines it
STEPS_CLASSES = {
    "ingots/unit": "DemoShopUnit",
    "ingots/command": "DemoShopCommandsUnit",
    "ingots/entity": "DemoShop",
    "ingots/component": "DemoShop",
    "ingots/operation": "DemoShopOperation",
    "ingots/permission-flags": "DemoShopFlags",
}


class NextStepsTestCase(unittest.TestCase):
    def test_the_next_steps_of_each_bootstrap_are_told_filled_in(self) -> None:
        for ref, params in DomainTestCase.PARAMS.items():
            with self.subTest(ref=ref), tempfile.TemporaryDirectory() as name:
                plan = make_plan(load(ref), Path(name), params)
                self.assertTrue(plan.next_steps)
                text = "\n".join(plan.next_steps)
                self.assertNotIn("@", text)
                if ref in STEPS_CLASSES:
                    self.assertIn(STEPS_CLASSES[ref], text)

    def test_the_class_the_steps_name_is_the_one_built(self) -> None:
        for ref, class_name in STEPS_CLASSES.items():
            with self.subTest(ref=ref), built(ref, DomainTestCase.PARAMS[ref]) as out:
                sources = "".join(p.read_text() for p in out.rglob("*.py"))
                self.assertIn(f"class {class_name}", sources)

    def test_a_project_tells_how_to_run_it(self) -> None:
        cases: tuple[tuple[dict[str, str], str], ...] = (
            ({"name": "demo-shop", "parent": "x.y"}, "python -m x.y.demo_shop"),
            ({}, "python ."),
        )
        for params, command in cases:
            with self.subTest(params=params), tempfile.TemporaryDirectory() as name:
                plan = make_plan(load("ingots/project"), Path(name), params)
                self.assertIn(command, "\n".join(plan.next_steps))


class ProjectTestCase(unittest.TestCase):
    def test_a_package_goes_into_its_parent_and_the_test_mirrors_it(self) -> None:
        params = {"name": "demo-shop", "parent": "ingot_auth.sessions"}
        with built("ingots/project", params) as out:
            package = out / "ingot_auth/sessions/demo_shop"
            for name in ("project.py", "__main__.py"):
                self.assertTrue((package / name).is_file(), name)
            test = out / "tests/sessions/demo_shop/test_project.py"
            self.assertIn(
                "from ingot_auth.sessions.demo_shop import DemoShopProject",
                test.read_text(),
            )

    def test_the_tests_of_sibling_projects_do_not_meet(self) -> None:
        for name in ("shop", "store"):
            with built("ingots/project", {"name": name, "parent": "a"}) as out:
                self.assertTrue((out / f"tests/{name}/test_project.py").is_file())

    def test_a_package_imports_relatively(self) -> None:
        with built("ingots/project", {"name": "demo-shop"}) as out:
            package = out / "demo_shop"
            self.assertIn(
                "from .project import DemoShopProject",
                (package / "__init__.py").read_text(),
            )
            self.assertIn(
                "from .project import DemoShopProject",
                (package / "__main__.py").read_text(),
            )
            self.assertIn(
                "from .logging import DemoShopLoggingUnit",
                (package / "project.py").read_text(),
            )
            self.assertIn(
                "from .project import DemoShopProject",
                (package / "logging.py").read_text(),
            )

    def test_without_a_name_the_application_is_flat(self) -> None:
        with built("ingots/project", {}) as out:
            for name in (
                "project.py",
                "__main__.py",
                "extensions/settings.py",
            ):
                self.assertTrue((out / name).is_file(), name)
            self.assertFalse((out / "__init__.py").exists())
            project = (out / "project.py").read_text()
            self.assertIn('env_configs_prefix = "APP"', project)
            self.assertIn("from extensions.logging import AppLoggingUnit", project)
            self.assertIn(
                "from project import AppProject", (out / "__main__.py").read_text()
            )

    def test_the_generated_files_are_valid_and_formatted(self) -> None:
        cases: tuple[dict[str, str], ...] = (
            {},
            {"name": "shop"},
            {"name": "demo-shop", "parent": "ingot_auth.sessions"},
        )
        for params in cases:
            with self.subTest(params=params), built("ingots/project", params) as out:
                for path in sorted(out.rglob("*.py")):
                    text = path.read_text()
                    compile(text, str(path), "exec")
                    for number, line in enumerate(text.splitlines(), 1):
                        self.assertLessEqual(len(line), 88, f"{path.name}:{number}")
                    if black is not None:
                        formatted = black.format_str(text, mode=black.Mode())
                        self.assertEqual(text, formatted, path.name)

    def test_a_parent_needs_a_name(self) -> None:
        with self.assertRaisesRegex(BootstrapError, "needs a `name`"):
            with built("ingots/project", {"parent": "ingot_auth"}):
                pass

    def test_a_name_that_cannot_be_a_package_is_refused(self) -> None:
        for name in ("for", "ingots", "class"):
            with self.subTest(name=name):
                with self.assertRaisesRegex(BootstrapError, "no name for a package"):
                    with built("ingots/project", {"name": name}):
                        pass


@dataclass(frozen=True)
class Module:
    ref: str
    name: str
    parent: str
    files: tuple[str, ...]
    test: str
    imports: str


MODULES = (
    Module(
        "ingots/unit",
        "demo-shop",
        "ingot_auth.sessions",
        ("ingot_auth/sessions/demo_shop/__init__.py",),
        "tests/sessions/demo_shop/test_demo_shop.py",
        "from ingot_auth.sessions.demo_shop import DemoShopUnit",
    ),
    Module(
        "ingots/entity",
        "repository",
        "ingot_shop.storage",
        ("ingot_shop/storage/repository.py",),
        "tests/storage/test_repository.py",
        "from ingot_shop.storage.repository import Repository",
    ),
    Module(
        "ingots/component",
        "redis-cache",
        "ingot_shop.storage",
        ("ingot_shop/storage/redis_cache.py",),
        "tests/storage/test_redis_cache.py",
        "from ingot_shop.storage.redis_cache import RedisCache",
    ),
    Module(
        "ingots/operation",
        "place-order",
        "ingot_shop.orders",
        ("ingot_shop/orders/place_order.py",),
        "tests/orders/test_place_order.py",
        "from ingot_shop.orders.place_order import",
    ),
    Module(
        "ingots/command",
        "shop",
        "ingot_shop.cli",
        ("ingot_shop/cli/shop.py",),
        "tests/cli/test_shop.py",
        "from ingot_shop.cli.shop import",
    ),
    Module(
        "ingots/permission-flags",
        "shop",
        "ingot_shop.orders",
        ("ingot_shop/orders/permissions.py",),
        "tests/orders/test_permissions.py",
        "from ingot_shop.orders.permissions import ShopFlags",
    ),
)


class ModulesTestCase(unittest.TestCase):
    def test_a_module_goes_into_its_parent_and_the_test_mirrors_it(self) -> None:
        for module in MODULES:
            params = {"name": module.name, "parent": module.parent}
            with self.subTest(ref=module.ref), built(module.ref, params) as out:
                for file in module.files:
                    self.assertTrue((out / file).is_file(), file)
                test = (out / module.test).read_text()
                self.assertIn(module.imports, test)

    def test_a_parent_is_required(self) -> None:
        for module in MODULES:
            with self.subTest(ref=module.ref):
                with self.assertRaisesRegex(MissingParamsError, "parent"):
                    with built(module.ref, {"name": module.name}):
                        pass

    def test_a_parent_that_is_no_package_path_is_refused(self) -> None:
        for module in MODULES:
            for parent in ("Ingot", "a..b", "a/b"):
                params = {"name": module.name, "parent": parent}
                with self.subTest(ref=module.ref, parent=parent):
                    with self.assertRaises(InvalidParamError):
                        with built(module.ref, params):
                            pass

    def test_the_generated_files_are_valid_and_formatted(self) -> None:
        for module in MODULES:
            assert_generated_files_are_formatted(self, module.ref, NAMES[:2])


class TestCaseBootstrapTestCase(unittest.TestCase):
    PROJECT = "ingot_shop.project.ShopProject"

    def test_the_test_goes_into_the_tests_mirroring_its_parent(self) -> None:
        params = {
            "name": "shop",
            "parent": "ingot_shop.orders",
            "project": self.PROJECT,
        }
        with built("ingots/test-case", params) as out:
            test = out / "tests/orders/test_shop.py"
            self.assertIn(
                "from ingot_shop.project import ShopProject", test.read_text()
            )
            self.assertIn("class ShopTestCase(ProjectTestCase)", test.read_text())

    def test_without_a_parent_the_test_is_at_the_root_of_the_tests(self) -> None:
        params = {"name": "shop", "project": self.PROJECT}
        with built("ingots/test-case", params) as out:
            self.assertTrue((out / "tests/test_shop.py").is_file())

    def test_a_parent_of_one_part_is_the_root_of_the_tests(self) -> None:
        params = {"name": "shop", "parent": "x", "project": self.PROJECT}
        with built("ingots/test-case", params) as out:
            self.assertTrue((out / "tests/test_shop.py").is_file())

    def test_the_generated_files_are_valid_and_formatted(self) -> None:
        cases = tuple({**case, "project": self.PROJECT} for case in NAMES[:2])
        assert_generated_files_are_formatted(self, "ingots/test-case", cases)

    def test_a_project_that_is_a_module_is_refused(self) -> None:
        for project in ("ingot_shop.project", "ShopProject"):
            with self.subTest(project=project):
                with self.assertRaises(BootstrapError):
                    with built(
                        "ingots/test-case", {"name": "shop", "project": project}
                    ):
                        pass


class GeneratedProjectTestCase(unittest.TestCase):
    def test_the_tests_of_all_the_bootstraps_built_together_pass(self) -> None:
        builds = (
            ("ingots/unit", {"name": "ab", "parent": "x.y"}),
            ("ingots/project", {"name": "app", "parent": "x"}),
            ("ingots/entity", {"name": "ent", "parent": "x.y.z"}),
            ("ingots/component", {"name": "comp", "parent": "x.y.z"}),
            ("ingots/operation", {"name": "oper", "parent": "x.y.z"}),
            ("ingots/permission-flags", {"name": "perm", "parent": "x.y.z"}),
            ("ingots/command", {"name": "cmd", "parent": "x.y.z"}),
            (
                "ingots/test-case",
                {"name": "case", "parent": "x.y.z", "project": "x.app.AppProject"},
            ),
        )
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            for ref, params in builds:
                apply_plan(make_plan(load(ref), root, params))
            # the folders the NEXT_STEPS of the bootstraps ask for
            for folder in ("x", "x/y", "x/y/z", "tests", "tests/y", "tests/y/z"):
                (root / folder / "__init__.py").touch()
            done = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "unittest",
                    "discover",
                    "-s",
                    "tests",
                    "-t",
                    ".",
                ],
                cwd=root,
                capture_output=True,
                text=True,
            )
        self.assertEqual(done.returncode, 0, done.stderr)
        ran = re.search(r"Ran (\d+) tests?", done.stderr)
        self.assertIsNotNone(ran, done.stderr)
        assert ran is not None
        self.assertGreater(int(ran.group(1)), 0, done.stderr)
