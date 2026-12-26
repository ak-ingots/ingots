"""Who may run an operation."""

import dataclasses
import pickle
import typing as t
import unittest

from ingots.defaults.operations import (
    ANONYMOUS,
    BaseOperation,
    Caller,
    OperationMetadata,
    OperationPermissionsError,
    OperationsUnit,
    Permissions,
    PermissionsChecker,
)
from ingots.puer import Factory, Slot

from .operations_fixtures import (
    PAY,
    PAYER,
    READ,
    REFUND,
    REFUNDER,
    ROOT,
    PayOperation,
    PayParameters,
    ShopProject,
    ShopUnit,
)
from tests import TestCase

LOGGER = "ingots.defaults.operations"


class CheckerTestCase(TestCase, unittest.IsolatedAsyncioTestCase):
    @t.override
    def setUp(self) -> None:
        self.project = ShopProject()
        self.shop, self.operations = self.project.shop, self.project.operations

    async def test_a_caller_without_the_permissions_is_refused_and_runs_nothing(
        self,
    ) -> None:
        metadata = self.operations.create_metadata(caller=REFUNDER, run_uid="request-1")
        with self.assertLogs(LOGGER, "DEBUG") as logs:
            with self.assertRaises(OperationPermissionsError) as raised:
                await self.operations.run(self.shop.pay, PayParameters(5), metadata)
        self.assertEqual(raised.exception.caller, REFUNDER)
        self.assertEqual(raised.exception.run_uid, "request-1")
        self.assertEqual(raised.exception.required, PAY)
        self.assertEqual(
            logs.output,
            [
                "INFO:ingots.defaults.operations.checker:"
                "<PayOperation>: refunder lacks Permissions({'shop': 1})"
            ],
        )

    async def test_the_anonymous_caller_runs_what_requires_nothing_only(self) -> None:
        metadata = self.operations.create_metadata(caller=ANONYMOUS)
        self.assertEqual(
            await self.operations.run(self.shop.ping, None, metadata), "pong"
        )
        with self.assertRaises(OperationPermissionsError):
            await self.operations.run(self.shop.pay, PayParameters(5), metadata)

    async def test_the_root_runs_any_operation(self) -> None:
        metadata = self.operations.create_metadata(caller=ROOT)
        receipt = await self.operations.run(self.shop.pay, PayParameters(5), metadata)
        self.assertEqual(receipt.amount, 5)

    async def test_an_operation_tells_what_it_requires_on_every_run(self) -> None:
        metadata = self.operations.create_metadata(caller=REFUNDER)
        self.assertEqual(await self.operations.run(self.shop.refund, 5, metadata), -5)
        self.shop.is_restricted = True
        with self.assertRaises(OperationPermissionsError) as raised:
            await self.operations.run(self.shop.refund, 5, metadata)
        self.assertEqual(raised.exception.required, REFUND | READ)

    async def test_an_operation_telling_nothing_runs_for_none(self) -> None:
        # abstract: mypy refuses it to a factory; run anyway, it is refused
        # to all, the root too
        class UndeclaredOperation(BaseOperation[None, None]):
            @t.override
            async def _run(self, parameters: None, metadata: OperationMetadata) -> None:
                raise AssertionError("it ran")

        class UndeclaredUnit(ShopUnit):
            undeclared = Factory(UndeclaredOperation)  # type: ignore[type-abstract]

        class UndeclaredProject(ShopProject):
            shop = Slot(UndeclaredUnit)

        project = UndeclaredProject()
        metadata = project.operations.create_metadata(caller=ROOT)
        with self.assertRaisesRegex(
            NotImplementedError, "UndeclaredOperation._get_permissions"
        ):
            await project.operations.run(project.shop.undeclared, None, metadata)

    async def test_a_checker_in_the_slot_decides_otherwise(self) -> None:
        asked: list[object] = []

        class AllowingChecker(PermissionsChecker):
            @t.override
            async def _is_allowed(
                self,
                operation_cls: type[BaseOperation[t.Any, t.Any]],
                required: Permissions,
                metadata: OperationMetadata,
            ) -> bool:
                asked.append((operation_cls, required, metadata.caller))
                return True

        class AppOperationsUnit(OperationsUnit):
            checker = Slot(AllowingChecker)

        class AppProject(ShopProject):
            operations = Slot(AppOperationsUnit)

        project = AppProject()
        receipt = await project.operations.run(
            project.shop.pay, PayParameters(5), project.operations.create_metadata()
        )
        self.assertEqual(receipt.amount, 5)
        self.assertEqual(asked, [(PayOperation, PAY, ANONYMOUS)])


class CallerTestCase(TestCase):
    def test_a_caller_is_immutable(self) -> None:
        with self.assertRaises(dataclasses.FrozenInstanceError):
            PAYER.is_root = True  # type: ignore[misc]


class OperationPermissionsErrorTestCase(TestCase):
    def test_the_error_survives_pickling(self) -> None:
        error = OperationPermissionsError.for_caller(Caller(uid="u1"), "r1", PAY)
        copy = pickle.loads(pickle.dumps(error))
        self.assertEqual(str(copy), "u1 lacks the permissions of the operation")
        self.assertEqual(
            (copy.caller, copy.run_uid, copy.required), (Caller(uid="u1"), "r1", PAY)
        )
