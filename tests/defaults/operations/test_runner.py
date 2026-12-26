"""One operation run: its result, its log, its failure."""

import asyncio
import logging
import typing as t
import unittest

from ingots.defaults.operations import (
    ANONYMOUS,
    OperationPermissionsError,
    OperationsUnit,
)
from ingots.defaults.operations.runner import CALLER_UID, RUN_UID
from ingots.puer import Slot

from .operations_fixtures import (
    PAYER,
    REFUNDER,
    InsufficientFunds,
    PayParameters,
    Receipt,
    ShopProject,
)
from tests import TestCase

LOGGER = "ingots.defaults.operations"


class RunTestCase(TestCase, unittest.IsolatedAsyncioTestCase):
    @t.override
    def setUp(self) -> None:
        self.project = ShopProject()
        self.shop, self.operations = self.project.shop, self.project.operations

    async def test_a_run_is_in_the_log_context_while_it_lasts(self) -> None:
        metadata = self.operations.create_metadata(caller=PAYER, run_uid="request-1")
        receipt = await self.operations.run(self.shop.pay, PayParameters(5), metadata)
        t.assert_type(receipt, Receipt)
        self.assertEqual(receipt, Receipt(5, ("request-1", "payer")))
        self.assertEqual((RUN_UID.get(None), CALLER_UID.get(None)), (None, None))

    async def test_a_chain_of_operations_is_one_run(self) -> None:
        receipts = await self.operations.run(
            self.shop.checkout,
            (PayParameters(1), PayParameters(2)),
            self.operations.create_metadata(caller=PAYER, run_uid="request-1"),
        )
        self.assertEqual(
            receipts,
            [Receipt(1, ("request-1", "payer")), Receipt(2, ("request-1", "payer"))],
        )

    async def test_the_caller_is_checked_for_each_operation_of_a_chain(self) -> None:
        with self.assertLogs(LOGGER, "DEBUG") as logs:
            with self.assertRaises(OperationPermissionsError):
                await self.operations.run(
                    self.shop.checkout,
                    (PayParameters(1),),
                    self.operations.create_metadata(caller=REFUNDER),
                )
        self.assertIn("<CheckoutOperation>: started", logs.output[0])
        self.assertFalse(any("<PayOperation>: started" in line for line in logs.output))

    async def test_concurrent_runs_have_instances_and_logs_of_their_own(self) -> None:
        counts = await asyncio.gather(
            *(
                self.operations.run(
                    self.shop.count,
                    None,
                    self.operations.create_metadata(run_uid=run_uid),
                )
                for run_uid in ("request-1", "request-2")
            )
        )
        self.assertEqual(counts, [(1, "request-1"), (1, "request-2")])

    async def test_a_run_that_succeeds_is_logged_at_debug_alone(self) -> None:
        with self.assertLogs(LOGGER, "DEBUG") as logs:
            await self.operations.run(
                self.shop.ping, None, self.operations.create_metadata()
            )
        self.assertEqual(
            logs.output,
            [
                "DEBUG:ingots.defaults.operations.runner:<PingOperation>: started",
                "DEBUG:ingots.defaults.operations.runner:"
                "<PingOperation>: done: None -> 'pong'",
            ],
        )

    async def test_a_failure_is_raised_as_it_is_and_logged_without_traceback(
        self,
    ) -> None:
        with self.assertLogs(LOGGER, "INFO") as logs:
            with self.assertRaises(InsufficientFunds):
                await self.operations.run(
                    self.shop.pay,
                    PayParameters(500),
                    self.operations.create_metadata(caller=PAYER),
                )
        [failed] = logs.records
        self.assertEqual(failed.levelno, logging.INFO)
        self.assertEqual(
            failed.getMessage(),
            "<PayOperation>: failed: InsufficientFunds('insufficient funds', 500)",
        )
        self.assertIsNone(failed.exc_info)


class RunSafeTestCase(TestCase, unittest.IsolatedAsyncioTestCase):
    @t.override
    def setUp(self) -> None:
        self.project = ShopProject()
        self.shop, self.operations = self.project.shop, self.project.operations

    async def test_a_safe_run_gives_the_result(self) -> None:
        metadata = self.operations.create_metadata(caller=PAYER, run_uid="request-1")
        receipt = await self.operations.run_safe(
            self.shop.pay, PayParameters(5), metadata
        )
        t.assert_type(receipt, Receipt | None)
        self.assertEqual(receipt, Receipt(5, ("request-1", "payer")))

    async def test_a_safe_run_gives_none_for_a_failure_and_logs_its_traceback(
        self,
    ) -> None:
        for caller, amount, error in [
            (PAYER, 500, "InsufficientFunds('insufficient funds', 500)"),
            (REFUNDER, 5, "OperationPermissionsError("),
        ]:
            with self.subTest(error), self.assertLogs(LOGGER, "WARNING") as logs:
                self.assertIsNone(
                    await self.operations.run_safe(
                        self.shop.pay,
                        PayParameters(amount),
                        self.operations.create_metadata(caller=caller),
                    )
                )
                [ignored] = logs.records
                self.assertIn(
                    f"<PayOperation>: failure ignored: {error}", ignored.getMessage()
                )
                self.assertIsNotNone(ignored.exc_info)

    async def test_a_safe_run_is_still_cancelled(self) -> None:
        task = asyncio.create_task(
            self.operations.run_safe(
                self.shop.sleep, None, self.operations.create_metadata()
            )
        )
        await asyncio.sleep(0)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task


class MetadataTestCase(TestCase):
    def test_a_run_without_a_uid_takes_a_random_one(self) -> None:
        operations = ShopProject().operations
        first, second = operations.create_metadata(), operations.create_metadata()
        self.assertRegex(first.run_uid, r"^[0-9a-f]{32}$")
        self.assertNotEqual(first.run_uid, second.run_uid)

    def test_a_subclass_of_the_unit_creates_the_uids_of_the_runs(self) -> None:
        class AppOperationsUnit(OperationsUnit):
            @t.override
            def create_run_uid(self) -> str:
                return "run-1"

        class AppProject(ShopProject):
            operations = Slot(AppOperationsUnit)

        project = AppProject()
        self.assertEqual(project.operations.create_metadata().run_uid, "run-1")

    def test_a_caller_forgotten_is_the_anonymous_one(self) -> None:
        project = ShopProject()
        self.assertIs(project.operations.create_metadata().caller, ANONYMOUS)
        self.assertFalse(ANONYMOUS.permissions or ANONYMOUS.is_root)
