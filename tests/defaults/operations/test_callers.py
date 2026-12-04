import asyncio

from ingots.defaults.operations import (
    ANONYMOUS,
    Caller,
    OperationPermissionsError,
)

from tests import TestCase

from .operations_fixtures import PayParameters, ShopProject


class CallersTestCase(TestCase):
    def test_the_anonymous_caller_may_nothing(self) -> None:
        self.assertEqual(ANONYMOUS, Caller(uid="anonymous"))
        self.assertFalse(ANONYMOUS.permissions or ANONYMOUS.is_root)

    def test_a_caller_forgotten_is_the_anonymous_one_refused(self) -> None:
        project = ShopProject()
        metadata = project.operations.create_metadata()
        self.assertIs(metadata.caller, ANONYMOUS)
        run = project.operations.run(project.shop.pay, PayParameters(5), metadata)
        with self.assertLogs("ingots.defaults.operations", "INFO"):
            with self.assertRaises(OperationPermissionsError):
                asyncio.run(run)
