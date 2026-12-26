"""The operations run together: as a whole, and each on its own."""

import asyncio
import logging
import typing as t
import unittest

from ingots.defaults.operations import (
    BaseOperation,
    OperationMetadata,
    OperationPermissionsError,
    OperationsResults,
    OperationsUnit,
    Permissions,
    PermissionsChecker,
)
from ingots.puer import Slot

from .operations_fixtures import (
    CASHIER,
    PAYER,
    READ,
    READER,
    InsufficientFunds,
    LimitExceeded,
    LimitOperation,
    PayOperation,
    PayParameters,
    PingOperation,
    Receipt,
    ShopProject,
    SignalOperation,
    SleepOperation,
    WaitOperation,
)
from tests import TestCase

LOGGER = "ingots.defaults.operations"


class RunAllInGroupTestCase(TestCase, unittest.IsolatedAsyncioTestCase):
    @t.override
    def setUp(self) -> None:
        self.project = ShopProject()
        self.shop, self.operations = self.project.shop, self.project.operations

    async def test_a_group_gives_the_result_of_each_by_its_class(self) -> None:
        metadata = self.operations.create_metadata(caller=CASHIER, run_uid="request-1")
        results = await self.operations.run_all_in_group(
            self.shop.checks, PayParameters(5), metadata
        )
        t.assert_type(results, OperationsResults)
        receipt = results.get(PayOperation)
        t.assert_type(receipt, Receipt)
        self.assertEqual(receipt, Receipt(5, ("request-1", "cashier")))
        self.assertEqual(results.get(LimitOperation), 45)
        self.assertEqual(
            repr(results), "OperationsResults(PayOperation, LimitOperation)"
        )
        with self.assertRaises(KeyError):
            results.get(PingOperation)

    def test_none_is_a_result_as_any_other(self) -> None:
        self.assertIsNone(OperationsResults({SleepOperation: None}).get(SleepOperation))

    async def test_a_group_without_operations_gives_no_results(self) -> None:
        results = await self.operations.run_all_in_group(
            self.shop.empty, None, self.operations.create_metadata()
        )
        self.assertEqual(repr(results), "OperationsResults()")

    async def test_the_operations_run_concurrently(self) -> None:
        async with asyncio.timeout(1):
            results = await self.operations.run_all_in_group(
                self.shop.handshake, asyncio.Event(), self.operations.create_metadata()
            )
        self.assertEqual(results.get(WaitOperation), "waited")
        self.assertEqual(results.get(SignalOperation), "signalled")

    async def test_every_operation_runs_to_its_end_though_one_fails(self) -> None:
        signalled = asyncio.Event()
        with self.assertRaises(ExceptionGroup) as raised:
            await self.operations.run_all_in_group(
                self.shop.broken, signalled, self.operations.create_metadata()
            )
        self.assertTrue(signalled.is_set())
        self.assertEqual(raised.exception.message, "1 of 2 operations failed")
        [error] = raised.exception.exceptions
        self.assertIsInstance(error, ConnectionError)

    async def test_the_failures_are_grouped_in_the_order_of_their_classes(self) -> None:
        with self.assertRaises(ExceptionGroup) as raised:
            await self.operations.run_all_in_group(
                self.shop.checks,
                PayParameters(500),
                self.operations.create_metadata(caller=CASHIER),
            )
        self.assertEqual(
            [type(error) for error in raised.exception.exceptions],
            [InsufficientFunds, LimitExceeded],
        )

    async def test_a_caller_refused_one_operation_runs_none(self) -> None:
        with self.assertLogs(LOGGER, "DEBUG") as logs:
            with self.assertRaises(OperationPermissionsError) as raised:
                await self.operations.run_all_in_group(
                    self.shop.checks,
                    PayParameters(5),
                    self.operations.create_metadata(caller=PAYER),
                )
        self.assertEqual(raised.exception.required, READ)
        self.assertFalse(any("started" in line for line in logs.output))

    async def test_a_cancellation_of_an_operation_goes_through(self) -> None:
        with self.assertRaises(asyncio.CancelledError):
            await self.operations.run_all_in_group(
                self.shop.cancelled, asyncio.Event(), self.operations.create_metadata()
            )

    async def test_a_group_is_cancelled_with_its_operations(self) -> None:
        group = asyncio.create_task(
            self.operations.run_all_in_group(
                self.shop.sleeps, None, self.operations.create_metadata()
            )
        )
        await asyncio.sleep(0.01)
        group.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await group
        self.assertEqual(asyncio.all_tasks(), {asyncio.current_task()})


class RunEachInGroupTestCase(TestCase, unittest.IsolatedAsyncioTestCase):
    @t.override
    def setUp(self) -> None:
        self.project = ShopProject()
        self.shop, self.operations = self.project.shop, self.project.operations

    async def test_a_failure_is_logged_with_its_traceback_the_others_run(self) -> None:
        signalled = asyncio.Event()
        with self.assertLogs(LOGGER, "WARNING") as logs:
            await self.operations.run_each_in_group(
                self.shop.broken, signalled, self.operations.create_metadata()
            )
        self.assertTrue(signalled.is_set())
        [ignored] = logs.records
        self.assertEqual(
            ignored.getMessage(),
            "<BrokenOperation>: failure ignored: ConnectionError('no stock')",
        )
        self.assertIsNotNone(ignored.exc_info)

    async def test_an_operation_the_caller_may_not_run_is_skipped(self) -> None:
        for caller, run, skipped in [
            (PAYER, "PayOperation", "LimitOperation"),
            (READER, "LimitOperation", "PayOperation"),
        ]:
            with self.subTest(caller.uid), self.assertLogs(LOGGER, "DEBUG") as logs:
                await self.operations.run_each_in_group(
                    self.shop.checks,
                    PayParameters(5),
                    self.operations.create_metadata(caller=caller),
                )
                steps = [record.getMessage() for record in logs.records]
                self.assertTrue(any(f"<{run}>: done" in step for step in steps))
                self.assertNotIn(f"<{skipped}>: started", steps)
                [warning] = [
                    record.getMessage()
                    for record in logs.records
                    if record.levelno == logging.WARNING
                ]
                self.assertIn(f"<{skipped}>: skipped: OperationPermissions", warning)

    async def test_an_operation_whose_check_fails_does_not_run_alone(self) -> None:
        class RemoteChecker(PermissionsChecker):
            """Asks a service, gone by the check of the first operation."""

            @t.override
            async def _is_allowed(
                self,
                operation_cls: type[BaseOperation[t.Any, t.Any]],
                required: Permissions,
                metadata: OperationMetadata,
            ) -> bool:
                if operation_cls is PayOperation:
                    raise ConnectionError("no permissions service")
                return True

        class RemoteOperationsUnit(OperationsUnit):
            checker = Slot(RemoteChecker)

        class RemoteProject(ShopProject):
            operations = Slot(RemoteOperationsUnit)

        project = RemoteProject()
        with self.assertLogs(LOGGER, "DEBUG") as logs:
            await project.operations.run_each_in_group(
                project.shop.checks,
                PayParameters(5),
                project.operations.create_metadata(caller=READER),
            )
        steps = [record.getMessage() for record in logs.records]
        self.assertTrue(any("<LimitOperation>: done" in step for step in steps), steps)
        self.assertFalse(any("PayOperation>: started" in step for step in steps))
        [warning] = [item for item in logs.records if item.levelno == logging.WARNING]
        self.assertEqual(
            warning.getMessage(),
            "<PayOperation>: skipped, its check failed: "
            "ConnectionError('no permissions service')",
        )
        self.assertIsNotNone(warning.exc_info)

    async def test_the_operations_run_concurrently(self) -> None:
        signalled = asyncio.Event()
        async with asyncio.timeout(1):
            await self.operations.run_each_in_group(
                self.shop.handshake, signalled, self.operations.create_metadata()
            )
        self.assertTrue(signalled.is_set())

    async def test_a_cancellation_of_an_operation_goes_through(self) -> None:
        with self.assertRaises(asyncio.CancelledError):
            await self.operations.run_each_in_group(
                self.shop.cancelled, asyncio.Event(), self.operations.create_metadata()
            )
