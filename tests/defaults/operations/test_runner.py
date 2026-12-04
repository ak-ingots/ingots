import asyncio
import logging
import re
import typing as t

from ingots.defaults.operations import (
    BaseOperation,
    ANONYMOUS,
    Caller,
    OperationMetadata,
    OperationPermissionsError,
    OperationsResults,
    OperationsUnit,
    Permissions,
    PermissionsChecker,
)
from ingots.defaults.operations.runner import RUN_UID
from ingots.puer import Factories, Factory, Slot

from tests import TestCase

from .operations_fixtures import (
    CancelledOperation,
    InsufficientFunds,
    LimitExceeded,
    LimitOperation,
    PayOperation,
    PayParameters,
    PingOperation,
    PAY,
    READ,
    REFUND,
    Receipt,
    ShopProject,
    ShopUnit,
    SignalOperation,
    SleepOperation,
    WaitOperation,
)

LOGGER = "ingots.defaults.operations"
ROOT: t.Final = Caller(uid="root", is_root=True)
PAYER: t.Final = Caller(uid="payer", permissions=PAY)
REFUNDER: t.Final = Caller(uid="refunder", permissions=REFUND)
CHECKER: t.Final = Caller(uid="checker", permissions=PAY | READ)


def get_steps(records: list[logging.LogRecord]) -> list[str]:
    """The messages of the runs logged, a ``done`` told without its values."""
    return [
        re.sub(r": done: .*", ": done", record.getMessage(), flags=re.DOTALL)
        for record in records
    ]


def create_recording_project(created: list[PayOperation]) -> ShopProject:
    """A project whose shop records every payment it creates in ``created``."""

    class RecordedPay(PayOperation):
        def __init__(self) -> None:
            super().__init__()
            created.append(self)

    class RecordingShop(ShopUnit):
        pay = Factory(RecordedPay)

    class RecordingProject(ShopProject):
        shop = Slot(RecordingShop)

    return RecordingProject()


class OperationsTestCase(TestCase):
    @t.override
    def setUp(self) -> None:
        self.project = ShopProject()
        self.runner = self.project.operations.runner
        self.create_metadata = self.project.operations.create_metadata


class RunTestCase(OperationsTestCase):
    def test_an_operation_gives_its_result(self) -> None:
        run = self.runner.run(
            self.project.shop.pay, PayParameters(5), self.create_metadata(caller=PAYER)
        )
        with self.assertLogs(LOGGER, "DEBUG") as logs:
            receipt = asyncio.run(run)
        t.assert_type(receipt, Receipt)
        self.assertEqual((receipt.amount, receipt.caller_uid), (5, "payer"))
        self.assertRegex(receipt.run_uid, r"^[0-9a-f]{32}$")
        self.assertEqual(
            get_steps(logs.records),
            ["<PayOperation>: started", "<PayOperation>: done"],
        )

    def test_the_run_takes_the_uid_of_its_caller(self) -> None:
        metadata = self.create_metadata(caller=PAYER, run_uid="request-1")
        with self.assertLogs(LOGGER, "DEBUG"):
            receipt = asyncio.run(
                self.runner.run(self.project.shop.pay, PayParameters(5), metadata)
            )
        self.assertEqual(receipt.logged_as, ("request-1", "payer"))

    def test_a_chain_of_operations_is_one_run(self) -> None:
        metadata = self.create_metadata(caller=PAYER)
        payments = (PayParameters(1), PayParameters(2))
        with self.assertLogs(LOGGER, "DEBUG") as logs:
            receipts = asyncio.run(
                self.runner.run(self.project.shop.checkout, payments, metadata)
            )
        self.assertEqual([receipt.amount for receipt in receipts], [1, 2])
        self.assertEqual(
            {receipt.logged_as for receipt in receipts}, {(metadata.run_uid, "payer")}
        )
        self.assertEqual(
            get_steps(logs.records),
            [
                "<CheckoutOperation>: started",
                *("<PayOperation>: started", "<PayOperation>: done") * 2,
                "<CheckoutOperation>: done",
            ],
        )

    def test_the_caller_is_checked_for_each_operation_of_a_chain(self) -> None:
        run = self.runner.run(
            self.project.shop.checkout,
            (PayParameters(1),),
            self.create_metadata(caller=REFUNDER),
        )
        with self.assertLogs(LOGGER, "DEBUG") as logs:
            with self.assertRaises(OperationPermissionsError):
                asyncio.run(run)
        self.assertTrue(
            logs.records[-1]
            .getMessage()
            .startswith(
                "<CheckoutOperation>: failed: OperationPermissionsError("
                "'refunder lacks the permissions of the operation', "
                "Caller(uid='refunder'"
            )
        )

    def test_the_run_is_in_the_log_context_for_the_run_only(self) -> None:
        with self.assertLogs(LOGGER, "DEBUG"):
            receipt = asyncio.run(
                self.runner.run(
                    self.project.shop.pay,
                    PayParameters(5),
                    self.create_metadata(caller=PAYER),
                )
            )
        self.assertEqual(receipt.logged_as, (receipt.run_uid, "payer"))
        self.assertIsNone(RUN_UID.get(None))

    def test_concurrent_runs_have_instances_and_uids_of_their_own(self) -> None:
        created: list[PayOperation] = []
        project = create_recording_project(created)

        async def run_both() -> list[Receipt]:
            return await asyncio.gather(
                *(
                    project.operations.runner.run(
                        project.shop.pay,
                        PayParameters(n),
                        self.create_metadata(caller=PAYER),
                    )
                    for n in (1, 2)
                )
            )

        with self.assertLogs(LOGGER, "DEBUG"):
            first, second = asyncio.run(run_both())
        self.assertIsNot(*created)
        self.assertEqual((first.amount, second.amount), (1, 2))
        self.assertNotEqual(first.run_uid, second.run_uid)
        self.assertEqual(first.logged_as[0], first.run_uid)

    def test_a_safe_run_gives_the_result(self) -> None:
        with self.assertLogs(LOGGER, "DEBUG"):
            receipt = asyncio.run(
                self.runner.run_safe(
                    self.project.shop.pay,
                    PayParameters(5),
                    self.create_metadata(caller=PAYER),
                )
            )
        t.assert_type(receipt, Receipt | None)
        self.assertEqual(receipt and receipt.amount, 5)

    def test_a_safe_run_gives_none_for_a_failure_and_logs_it(self) -> None:
        for caller, amount, error in [
            (PAYER, 500, "InsufficientFunds('insufficient funds', 500)"),
            (REFUNDER, 5, "OperationPermissionsError("),
        ]:
            with self.subTest(error), self.assertLogs(LOGGER, "WARNING") as logs:
                result = asyncio.run(
                    self.runner.run_safe(
                        self.project.shop.pay,
                        PayParameters(amount),
                        self.create_metadata(caller=caller),
                    )
                )
                self.assertIsNone(result)
                [ignored] = logs.records
                self.assertTrue(
                    ignored.getMessage().startswith(
                        f"<PayOperation>: failure ignored: {error}"
                    )
                )
                self.assertIsNotNone(ignored.exc_info)

    def test_a_safe_run_is_still_cancelled(self) -> None:
        async def run_cancelled() -> None:
            task = asyncio.create_task(
                self.runner.run_safe(
                    self.project.shop.sleep, None, self.create_metadata(caller=PAYER)
                )
            )
            await asyncio.sleep(0)
            task.cancel()
            await task

        with self.assertLogs(LOGGER, "DEBUG"):
            with self.assertRaises(asyncio.CancelledError):
                asyncio.run(run_cancelled())

    def test_the_parameters_and_the_result_are_logged_at_debug(self) -> None:
        with self.assertLogs(LOGGER, "DEBUG") as logs:
            asyncio.run(
                self.runner.run(
                    self.project.shop.ping,
                    None,
                    self.create_metadata(caller=ANONYMOUS),
                )
            )
        self.assertEqual(
            logs.output[-1],
            "DEBUG:ingots.defaults.operations.runner:"
            "<PingOperation>: done: None -> 'pong'",
        )

    def test_an_exception_is_raised_as_it_is_and_logged_without_traceback(
        self,
    ) -> None:
        run = self.runner.run(
            self.project.shop.pay,
            PayParameters(500),
            self.create_metadata(caller=PAYER),
        )
        with self.assertLogs(LOGGER, "DEBUG") as logs:
            with self.assertRaises(InsufficientFunds):
                asyncio.run(run)
        [_, failed] = logs.records
        self.assertEqual(failed.levelno, logging.INFO)
        self.assertEqual(
            failed.getMessage(),
            "<PayOperation>: failed: InsufficientFunds('insufficient funds', 500)",
        )
        self.assertIsNone(failed.exc_info)


class UnitRunTestCase(OperationsTestCase):
    def test_the_unit_runs_an_operation_with_its_runner(self) -> None:
        operations = self.project.operations
        run = operations.run(
            self.project.shop.pay, PayParameters(5), self.create_metadata(caller=PAYER)
        )
        with self.assertLogs(LOGGER, "DEBUG") as logs:
            receipt = asyncio.run(run)
        t.assert_type(receipt, Receipt)
        self.assertEqual(receipt.amount, 5)
        self.assertEqual(logs.records[0].getMessage(), "<PayOperation>: started")

    def test_the_unit_runs_an_operation_safely(self) -> None:
        operations = self.project.operations
        run = operations.run_safe(
            self.project.shop.pay,
            PayParameters(500),
            self.create_metadata(caller=PAYER),
        )
        with self.assertLogs(LOGGER, "WARNING"):
            result = asyncio.run(run)
        t.assert_type(result, Receipt | None)
        self.assertIsNone(result)


class RunGroupTestCase(OperationsTestCase):
    def test_a_group_gives_the_result_of_each_by_its_class(self) -> None:
        metadata = self.create_metadata(caller=CHECKER, run_uid="request-1")
        run = self.project.operations.run_all_in_group(
            self.project.shop.checks, PayParameters(5), metadata
        )
        with self.assertLogs(LOGGER, "DEBUG") as logs:
            results = asyncio.run(run)
        t.assert_type(results, OperationsResults)
        receipt = results.get(PayOperation)
        t.assert_type(receipt, Receipt)
        self.assertEqual(receipt.logged_as, ("request-1", "checker"))
        limit = results.get(LimitOperation)
        t.assert_type(limit, int)
        self.assertEqual((receipt.amount, limit), (5, 45))
        self.assertEqual(
            repr(results), "OperationsResults(PayOperation, LimitOperation)"
        )
        self.assertCountEqual(
            get_steps(logs.records),
            [
                "<PayOperation>: started",
                "<PayOperation>: done",
                "<LimitOperation>: started",
                "<LimitOperation>: done",
            ],
        )

    def test_the_operations_of_a_group_run_concurrently(self) -> None:
        # the first waits for the second: one after the other, it never ends
        async def run_handshake() -> OperationsResults:
            return await asyncio.wait_for(
                self.runner.run_all_in_group(
                    self.project.shop.handshake,
                    asyncio.Event(),
                    self.create_metadata(caller=ANONYMOUS),
                ),
                1,
            )

        with self.assertLogs(LOGGER, "DEBUG"):
            results = asyncio.run(run_handshake())
        self.assertEqual(
            (results.get(WaitOperation), results.get(SignalOperation)),
            ("waited", "signalled"),
        )

    def test_every_operation_runs_to_its_end_whatever_the_others_do(self) -> None:
        run = self.runner.run_all_in_group(
            self.project.shop.checks,
            PayParameters(70),
            self.create_metadata(caller=CHECKER),
        )
        with self.assertLogs(LOGGER, "DEBUG") as logs:
            with self.assertRaises(ExceptionGroup) as raised:
                asyncio.run(run)
        self.assertEqual(raised.exception.message, "1 of 2 operations failed")
        [error] = raised.exception.exceptions
        self.assertIsInstance(error, LimitExceeded)
        self.assertIn("<PayOperation>: done", get_steps(logs.records))

    def test_the_failures_are_grouped_in_the_order_of_their_classes(self) -> None:
        run = self.runner.run_all_in_group(
            self.project.shop.checks,
            PayParameters(500),
            self.create_metadata(caller=CHECKER),
        )
        with self.assertLogs(LOGGER, "DEBUG"):
            with self.assertRaises(ExceptionGroup) as raised:
                asyncio.run(run)
        self.assertEqual(raised.exception.message, "2 of 2 operations failed")
        self.assertEqual(
            [type(error) for error in raised.exception.exceptions],
            [InsufficientFunds, LimitExceeded],
        )

    def test_a_caller_refused_one_operation_runs_none(self) -> None:
        run = self.runner.run_all_in_group(
            self.project.shop.checks,
            PayParameters(5),
            self.create_metadata(caller=PAYER),
        )
        with self.assertLogs(LOGGER, "DEBUG") as logs:
            with self.assertRaises(OperationPermissionsError) as raised:
                asyncio.run(run)
        self.assertEqual(raised.exception.required, READ)
        self.assertFalse(any("started" in line for line in logs.output))

    def test_a_cancelled_operation_cancels_the_group(self) -> None:
        class CancellingShop(ShopUnit):
            handshake = Factories[BaseOperation[asyncio.Event, t.Any]](
                SignalOperation, CancelledOperation
            )

        class CancellingProject(ShopProject):
            shop = Slot(CancellingShop)

        project = CancellingProject()
        run = project.operations.runner.run_all_in_group(
            project.shop.handshake,
            asyncio.Event(),
            project.operations.create_metadata(caller=ANONYMOUS),
        )
        with self.assertLogs(LOGGER, "DEBUG"):
            with self.assertRaises(asyncio.CancelledError):
                asyncio.run(run)

    def test_a_group_is_cancelled_with_its_operations(self) -> None:
        class SleepingShop(ShopUnit):
            sleeps = Factories[BaseOperation[None, t.Any]](
                PingOperation, SleepOperation
            )

        class SleepingProject(ShopProject):
            shop = Slot(SleepingShop)

        project = SleepingProject()

        async def run_cancelled() -> None:
            task = asyncio.create_task(
                project.operations.runner.run_all_in_group(
                    project.shop.sleeps,
                    None,
                    project.operations.create_metadata(caller=ANONYMOUS),
                )
            )
            await asyncio.sleep(0.01)
            task.cancel()
            await task

        with self.assertLogs(LOGGER, "DEBUG"):
            with self.assertRaises(asyncio.CancelledError):
                asyncio.run(run_cancelled())

    def test_a_group_without_operations_gives_no_results(self) -> None:
        class EmptyShop(ShopUnit):
            checks = Factories[BaseOperation[PayParameters, t.Any]]()

        class EmptyProject(ShopProject):
            shop = Slot(EmptyShop)

        project = EmptyProject()
        run = project.operations.runner.run_all_in_group(
            project.shop.checks,
            PayParameters(5),
            project.operations.create_metadata(caller=ANONYMOUS),
        )
        with self.assertNoLogs(LOGGER, "INFO"):
            results = asyncio.run(run)
        self.assertEqual(repr(results), "OperationsResults()")
        with self.assertRaises(KeyError):
            results.get(PayOperation)


class RunEachInGroupTestCase(OperationsTestCase):
    def test_each_operation_runs_to_its_end(self) -> None:
        run = self.project.operations.run_each_in_group(
            self.project.shop.checks,
            PayParameters(5),
            self.create_metadata(caller=CHECKER),
        )
        with self.assertLogs(LOGGER, "DEBUG") as logs:
            asyncio.run(run)
        self.assertCountEqual(
            get_steps(logs.records),
            [
                "<PayOperation>: started",
                "<PayOperation>: done",
                "<LimitOperation>: started",
                "<LimitOperation>: done",
            ],
        )

    def test_a_failure_is_logged_the_others_run(self) -> None:
        run = self.runner.run_each_in_group(
            self.project.shop.checks,
            PayParameters(70),
            self.create_metadata(caller=CHECKER),
        )
        with self.assertLogs(LOGGER, "DEBUG") as logs:
            asyncio.run(run)
        steps = get_steps(logs.records)
        self.assertIn("<PayOperation>: done", steps)
        [ignored] = [line for line in logs.output if "failure ignored" in line]
        self.assertTrue(ignored.startswith("WARNING:"))
        self.assertIn("<LimitOperation>: failure ignored: LimitExceeded", ignored)

    def test_an_operation_the_caller_may_not_run_is_skipped(self) -> None:
        run = self.runner.run_each_in_group(
            self.project.shop.checks,
            PayParameters(5),
            self.create_metadata(caller=PAYER),
        )
        with self.assertLogs(LOGGER, "DEBUG") as logs:
            asyncio.run(run)
        steps = get_steps(logs.records)
        self.assertIn("<PayOperation>: done", steps)
        self.assertNotIn("<LimitOperation>: started", steps)
        [skipped] = [line for line in logs.output if "skipped" in line]
        self.assertTrue(skipped.startswith("WARNING:"))
        self.assertIn("<LimitOperation>: skipped: OperationPermissionsError", skipped)

    def test_the_operations_run_concurrently(self) -> None:
        async def run_handshake() -> None:
            await asyncio.wait_for(
                self.runner.run_each_in_group(
                    self.project.shop.handshake,
                    asyncio.Event(),
                    self.create_metadata(caller=ANONYMOUS),
                ),
                1,
            )

        with self.assertLogs(LOGGER, "DEBUG") as logs:
            asyncio.run(run_handshake())
        steps = get_steps(logs.records)
        self.assertIn("<WaitOperation>: done", steps)
        self.assertIn("<SignalOperation>: done", steps)

    def test_a_cancellation_goes_through(self) -> None:
        class CancellingShop(ShopUnit):
            handshake = Factories[BaseOperation[asyncio.Event, t.Any]](
                SignalOperation, CancelledOperation
            )

        class CancellingProject(ShopProject):
            shop = Slot(CancellingShop)

        project = CancellingProject()
        run = project.operations.runner.run_each_in_group(
            project.shop.handshake,
            asyncio.Event(),
            project.operations.create_metadata(caller=ANONYMOUS),
        )
        with self.assertLogs(LOGGER, "DEBUG"):
            with self.assertRaises(asyncio.CancelledError):
                asyncio.run(run)


class PermissionsCheckTestCase(OperationsTestCase):
    def test_a_caller_without_the_permissions_is_refused(self) -> None:
        run = self.runner.run(
            self.project.shop.pay,
            PayParameters(5),
            self.create_metadata(caller=REFUNDER),
        )
        with self.assertLogs(LOGGER, "DEBUG") as logs:
            with self.assertRaises(OperationPermissionsError) as raised:
                asyncio.run(run)
        self.assertEqual(raised.exception.caller, REFUNDER)
        self.assertEqual(raised.exception.required, PAY)
        self.assertRegex(raised.exception.run_uid, r"^[0-9a-f]{32}$")
        [refused] = logs.output
        self.assertIn(
            "<PayOperation>: refunder lacks Permissions({'shop': 1})", refused
        )

    def test_a_refused_caller_runs_no_operation(self) -> None:
        # the operation is created to ask its permissions, then not run
        created: list[PayOperation] = []
        project = create_recording_project(created)
        run = project.operations.runner.run(
            project.shop.pay, PayParameters(5), self.create_metadata(caller=REFUNDER)
        )
        with self.assertLogs(LOGGER, "DEBUG") as logs:
            with self.assertRaises(OperationPermissionsError):
                asyncio.run(run)
        self.assertEqual(len(created), 1)
        self.assertFalse(any("started" in line for line in logs.output))

    def test_the_root_runs_any_operation(self) -> None:
        with self.assertLogs(LOGGER, "DEBUG"):
            receipt = asyncio.run(
                self.runner.run(
                    self.project.shop.pay,
                    PayParameters(5),
                    self.create_metadata(caller=ROOT),
                )
            )
        self.assertEqual(receipt.caller_uid, "root")

    def test_an_operation_requiring_none_runs_for_anyone(self) -> None:
        with self.assertLogs(LOGGER, "DEBUG"):
            pong = asyncio.run(
                self.runner.run(
                    self.project.shop.ping,
                    None,
                    self.create_metadata(caller=ANONYMOUS),
                )
            )
        self.assertEqual(pong, "pong")

    def test_the_permissions_are_built_by_the_unit(self) -> None:
        self.assertEqual(self.project.shop.pay().get_permissions(), PAY)
        self.assertEqual(self.project.shop.checks()[1].get_permissions(), READ)

    def test_the_permissions_come_by_the_hook_of_the_operation(self) -> None:
        class RefundOperation(BaseOperation[int, int]):
            project: "RefundProject"
            parent: "RefundUnit"

            @t.override
            def _get_permissions(self) -> Permissions:
                permissions = self.parent.permissions
                return permissions(permissions.flags.REFUND) | self.project.EXTRA

            @t.override
            async def _run(self, parameters: int, metadata: OperationMetadata) -> int:
                return -parameters

        class RefundUnit(ShopUnit):
            refund = Factory(RefundOperation)

        class RefundProject(ShopProject):
            EXTRA: t.ClassVar[Permissions] = Permissions()
            shop = Slot(RefundUnit)

        project = RefundProject()
        runner = project.operations.runner
        metadata = project.operations.create_metadata
        with self.assertLogs(LOGGER, "DEBUG"):
            refunded = asyncio.run(
                runner.run(project.shop.refund, 5, metadata(caller=REFUNDER))
            )
        self.assertEqual(refunded, -5)
        RefundProject.EXTRA = PAY
        with (
            self.assertLogs(LOGGER, "DEBUG"),
            self.assertRaises(OperationPermissionsError) as raised,
        ):
            asyncio.run(runner.run(project.shop.refund, 5, metadata(caller=REFUNDER)))
        self.assertEqual(dict(raised.exception.required), {"shop": 3})


class DeclarationTestCase(TestCase):
    def test_an_operation_without_its_permissions_runs_for_none(self) -> None:
        # abstract: mypy refuses it to a factory; run, it is refused to all,
        # the root too, asking its permissions before it runs
        class UndeclaredOperation(BaseOperation[None, None]):
            @t.override
            async def _run(self, parameters: None, metadata: OperationMetadata) -> None:
                pass

        class UndeclaredUnit(ShopUnit):
            undeclared = Factory(UndeclaredOperation)  # type: ignore[type-abstract]

        class UndeclaredProject(ShopProject):
            shop = Slot(UndeclaredUnit)

        project = UndeclaredProject()
        metadata = project.operations.create_metadata(caller=ROOT)
        run = project.operations.run(project.shop.undeclared, None, metadata)
        with self.assertNoLogs(LOGGER, "INFO"):
            with self.assertRaisesRegex(
                NotImplementedError, "UndeclaredOperation._get_permissions"
            ):
                asyncio.run(run)


class CustomizationTestCase(TestCase):
    def test_the_checker_is_replaced_in_its_slot(self) -> None:
        class AllowingChecker(PermissionsChecker):
            @t.override
            async def _is_allowed(
                self,
                operation_cls: type[BaseOperation[t.Any, t.Any]],
                required: Permissions,
                metadata: OperationMetadata,
            ) -> bool:
                return True

        class AppOperationsUnit(OperationsUnit):
            checker = Slot(AllowingChecker)

        class AppProject(ShopProject):
            operations = Slot(AppOperationsUnit)

        project = AppProject()
        run = project.operations.runner.run(
            project.shop.pay,
            PayParameters(5),
            project.operations.create_metadata(caller=ANONYMOUS),
        )
        with self.assertLogs(LOGGER, "DEBUG"):
            receipt = asyncio.run(run)
        self.assertEqual(receipt.caller_uid, "anonymous")

    def test_the_uid_of_a_run_is_created_by_the_unit(self) -> None:
        class AppOperationsUnit(OperationsUnit):
            @t.override
            def create_run_uid(self) -> str:
                return "run-1"

        class AppProject(ShopProject):
            operations = Slot(AppOperationsUnit)

        metadata = AppProject().operations.create_metadata(caller=ANONYMOUS)
        self.assertEqual(metadata, OperationMetadata(caller=ANONYMOUS, run_uid="run-1"))
