import unittest
from importlib.util import find_spec

from py_bootstrap.errors import BootstrapError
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
    {"name": "shop"},
    {"name": "demo-shop", "parent": "ingot_shop.cli"},
    {"name": "payment-gateway-adapter", "parent": "ingot_notify.channels.providers"},
)


class DomainTestCase(BootstrapContractMixin, unittest.TestCase):
    DOMAIN = "ingots"
    PARAMS = {
        "ingots/unit": {"name": "demo-shop"},
        "ingots/project": {"name": "demo-shop"},
        "ingots/command": {"name": "demo-shop"},
        "ingots/entity": {"name": "demo-shop"},
        "ingots/component": {"name": "demo-shop"},
        "ingots/operation": {"name": "demo-shop"},
        "ingots/permissions": {"name": "demo-shop"},
        "ingots/test_case": {
            "name": "demo-shop",
            "project": "demo.project.DemoProject",
        },
    }


class UnitTestCase(unittest.TestCase):
    def test_the_unit_goes_into_its_parent_and_the_test_mirrors_it(self) -> None:
        params = {"name": "demo-shop", "parent": "ingot_auth.sessions"}
        with built("ingots/unit", params) as out:
            self.assertTrue(
                (out / "ingot_auth/sessions/demo_shop/__init__.py").is_file()
            )
            test = out / "tests/sessions/demo_shop/test_demo_shop.py"
            self.assertIn(
                "from ingot_auth.sessions.demo_shop import DemoShopUnit",
                test.read_text(),
            )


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
            {
                "name": "payment-gateway-adapter",
                "parent": "ingot_notify.channels.providers",
            },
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
        for name in ("for", "ingots", "class-x"[:5]):
            with self.subTest(name=name):
                with self.assertRaisesRegex(BootstrapError, "no name for a package"):
                    with built("ingots/project", {"name": name}):
                        pass


class CommandTestCase(unittest.TestCase):
    def test_a_module_goes_into_its_parent_and_the_test_mirrors_it(self) -> None:
        params = {"name": "shop", "parent": "ingot_shop.cli"}
        with built("ingots/command", params) as out:
            self.assertTrue((out / "ingot_shop/cli/shop.py").is_file())
            test = out / "tests/cli/test_shop.py"
            self.assertIn("from ingot_shop.cli.shop import", test.read_text())

    def test_the_generated_files_are_valid_and_formatted(self) -> None:
        assert_generated_files_are_formatted(self, "ingots/command", NAMES)


class EntityTestCase(unittest.TestCase):
    def test_a_module_goes_into_its_parent_and_the_test_mirrors_it(self) -> None:
        params = {"name": "repository", "parent": "ingot_shop.storage"}
        with built("ingots/entity", params) as out:
            self.assertTrue((out / "ingot_shop/storage/repository.py").is_file())
            test = out / "tests/storage/test_repository.py"
            self.assertIn(
                "from ingot_shop.storage.repository import Repository", test.read_text()
            )

    def test_the_generated_files_are_valid_and_formatted(self) -> None:
        assert_generated_files_are_formatted(self, "ingots/entity", NAMES)


class ComponentTestCase(unittest.TestCase):
    def test_a_module_goes_into_its_parent_and_the_test_mirrors_it(self) -> None:
        params = {"name": "redis-cache", "parent": "ingot_shop.storage"}
        with built("ingots/component", params) as out:
            self.assertTrue((out / "ingot_shop/storage/redis_cache.py").is_file())
            test = out / "tests/storage/test_redis_cache.py"
            self.assertIn(
                "from ingot_shop.storage.redis_cache import RedisCache",
                test.read_text(),
            )

    def test_without_a_parent_the_module_and_its_test_are_at_the_root(self) -> None:
        with built("ingots/component", {"name": "shop"}) as out:
            self.assertTrue((out / "shop.py").is_file())
            test = out / "tests/test_shop.py"
            self.assertIn("from shop import Shop", test.read_text())

    def test_the_generated_files_are_valid_and_formatted(self) -> None:
        assert_generated_files_are_formatted(self, "ingots/component", NAMES[:2])


class OperationTestCase(unittest.TestCase):
    def test_a_module_goes_into_its_parent_and_the_test_mirrors_it(self) -> None:
        params = {"name": "place-order", "parent": "ingot_shop.orders"}
        with built("ingots/operation", params) as out:
            self.assertTrue((out / "ingot_shop/orders/place_order.py").is_file())
            test = out / "tests/orders/test_place_order.py"
            self.assertIn(
                "from ingot_shop.orders.place_order import",
                test.read_text(),
            )
            for name in ("PlaceOrderOperation", "PlaceOrderParameters"):
                self.assertIn(name, test.read_text())

    def test_without_a_parent_the_module_and_its_test_are_at_the_root(self) -> None:
        with built("ingots/operation", {"name": "shop"}) as out:
            self.assertTrue((out / "shop.py").is_file())
            test = out / "tests/test_shop.py"
            self.assertIn("from shop import", test.read_text())

    def test_the_generated_files_are_valid_and_formatted(self) -> None:
        assert_generated_files_are_formatted(self, "ingots/operation", NAMES[:2])


class PermissionsTestCase(unittest.TestCase):
    def test_the_module_goes_into_its_parent_and_the_test_mirrors_it(self) -> None:
        params = {"name": "shop", "parent": "ingot_shop.orders"}
        with built("ingots/permissions", params) as out:
            self.assertTrue((out / "ingot_shop/orders/permissions.py").is_file())
            test = out / "tests/orders/test_permissions.py"
            self.assertIn(
                "from ingot_shop.orders.permissions import ShopFlags",
                test.read_text(),
            )

    def test_without_a_parent_the_module_and_its_test_are_at_the_root(self) -> None:
        with built("ingots/permissions", {"name": "shop"}) as out:
            self.assertTrue((out / "permissions.py").is_file())
            test = out / "tests/test_permissions.py"
            self.assertIn("from permissions import ShopFlags", test.read_text())

    def test_the_generated_files_are_valid_and_formatted(self) -> None:
        assert_generated_files_are_formatted(self, "ingots/permissions", NAMES[:2])


class TestCaseBootstrapTestCase(unittest.TestCase):
    PROJECT = "ingot_shop.project.ShopProject"

    def test_the_test_goes_into_the_tests_mirroring_its_parent(self) -> None:
        params = {
            "name": "shop",
            "parent": "ingot_shop.orders",
            "project": self.PROJECT,
        }
        with built("ingots/test_case", params) as out:
            test = out / "tests/orders/test_shop.py"
            self.assertIn(
                "from ingot_shop.project import ShopProject", test.read_text()
            )
            self.assertIn("class ShopTestCase(ProjectTestCase)", test.read_text())

    def test_without_a_parent_the_test_is_at_the_root_of_the_tests(self) -> None:
        params = {"name": "shop", "project": self.PROJECT}
        with built("ingots/test_case", params) as out:
            self.assertTrue((out / "tests/test_shop.py").is_file())

    def test_a_parent_of_one_part_is_the_root_of_the_tests(self) -> None:
        params = {"name": "shop", "parent": "x", "project": self.PROJECT}
        with built("ingots/test_case", params) as out:
            self.assertTrue((out / "tests/test_shop.py").is_file())

    def test_the_generated_files_are_valid_and_formatted(self) -> None:
        cases = tuple({**case, "project": self.PROJECT} for case in NAMES[:2])
        assert_generated_files_are_formatted(self, "ingots/test_case", cases)

    def test_a_project_that_is_a_module_is_refused(self) -> None:
        for project in ("ingot_shop.project", "ShopProject"):
            with self.subTest(project=project):
                with self.assertRaises(BootstrapError):
                    with built(
                        "ingots/test_case", {"name": "shop", "project": project}
                    ):
                        pass
