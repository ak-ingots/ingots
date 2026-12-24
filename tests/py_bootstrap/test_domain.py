import unittest

from py_bootstrap.testing import BootstrapContractMixin, built


class DomainTestCase(BootstrapContractMixin, unittest.TestCase):
    DOMAIN = "ingots"
    PARAMS = {"ingots/unit": {"name": "demo-shop"}}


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
