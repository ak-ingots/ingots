"""The steps of the runner overridden, as an addon measuring the operations does."""

import asyncio
import contextlib
import typing as t
import unittest
from collections.abc import Awaitable, Iterator

from ingots.defaults.operations import (
    BaseOperation,
    OperationMetadata,
    OperationPermissionsError,
    OperationsRunner,
    OperationsUnit,
    Permissions,
    PermissionsChecker,
)
from ingots.defaults.operations.runner import CALLER_UID, RUN_UID
from ingots.puer import Factories, Factory, Slot

from .operations_fixtures import (
    CASHIER,
    PAYER,
    READER,
    REFUNDER,
    BrokenOperation,
    CancelledOperation,
    CheckoutOperation,
    InsufficientFunds,
    LimitOperation,
    OpenOperation,
    PayOperation,
    PayParameters,
    ShopProject,
    ShopUnit,
    SignalOperation,
    SleepOperation,
)
from tests import TestCase

LOGGER = "ingots.defaults.operations"

Event = tuple[str, type[BaseOperation[t.Any, t.Any]], BaseException | None]


class ObservingRunner(OperationsRunner):
    """Tells each run, how it ended and the context it had, in ``events``."""

    events: list[Event] = []
    entered: list[tuple[BaseOperation[t.Any, t.Any], OperationMetadata]] = []
    contexts: list[tuple[str | None, str | None]] = []
    checked: list[tuple[BaseOperation[t.Any, t.Any], str | None, str | None]] = []
    tasks: list[asyncio.Task[t.Any] | None] = []

    @t.override
    async def _check(
        self, operation: BaseOperation[t.Any, t.Any], metadata: OperationMetadata
    ) -> None:
        self.checked.append((operation, RUN_UID.get(None), CALLER_UID.get(None)))
        try:
            await super()._check(operation, metadata)
        except BaseException:
            with self._observe(operation, metadata):
                raise

    @t.override
    async def _run_operation[ParametersType, ResultType](
        self,
        operation: BaseOperation[ParametersType, ResultType],
        parameters: ParametersType,
        metadata: OperationMetadata,
    ) -> ResultType:
        self.tasks.append(asyncio.current_task())
        with self._observe(operation, metadata):
            return await super()._run_operation(operation, parameters, metadata)

    @contextlib.contextmanager
    def _observe(
        self, operation: BaseOperation[t.Any, t.Any], metadata: OperationMetadata
    ) -> Iterator[None]:
        self.events.append(("enter", type(operation), None))
        self.entered.append((operation, metadata))
        self.contexts.append((RUN_UID.get(None), CALLER_UID.get(None)))
        try:
            yield
        except BaseException as error:
            self.events.append(("exit", type(operation), error))
            raise
        self.events.append(("exit", type(operation), None))


class ObservingOperationsUnit(OperationsUnit):
    runner = Slot(ObservingRunner)


class SelfOperation(OpenOperation[None, BaseOperation[None, t.Any]]):
    """Gives itself, the instance that ran."""

    @t.override
    async def _run(
        self, parameters: None, metadata: OperationMetadata
    ) -> BaseOperation[None, t.Any]:
        return self


class TaskOperation(OpenOperation[None, asyncio.Task[t.Any] | None]):
    """Gives the task it ran in."""

    @t.override
    async def _run(
        self, parameters: None, metadata: OperationMetadata
    ) -> asyncio.Task[t.Any] | None:
        return asyncio.current_task()


class NoPermissionsOperation(BaseOperation[None, None]):
    @t.override
    def _get_permissions(self) -> Permissions:
        raise LookupError("no unit of the permissions")

    @t.override
    async def _run(self, parameters: None, metadata: OperationMetadata) -> None:
        raise AssertionError("run with no permissions told")


class ObservingShopUnit(ShopUnit):
    itself = Factory(SelfOperation)
    task = Factory(TaskOperation)
    itself_in_group = Factories[BaseOperation[None, t.Any]](SelfOperation)
    no_permissions = Factory(NoPermissionsOperation)


class ObservingProject(ShopProject):
    operations = Slot(ObservingOperationsUnit)
    shop = Slot(ObservingShopUnit)


class WaitingChecker(PermissionsChecker):
    @t.override
    async def _is_allowed(
        self,
        operation_cls: type[BaseOperation[t.Any, t.Any]],
        required: Permissions,
        metadata: OperationMetadata,
    ) -> bool:
        await asyncio.sleep(10)
        return True


class WaitingOperationsUnit(ObservingOperationsUnit):
    checker = Slot(WaitingChecker)


class WaitingProject(ObservingProject):
    operations = Slot(WaitingOperationsUnit)


class RunnerStepsTestCase(TestCase, unittest.IsolatedAsyncioTestCase):
    @t.override
    def setUp(self) -> None:
        ObservingRunner.events = []
        ObservingRunner.entered = []
        ObservingRunner.contexts = []
        ObservingRunner.checked = []
        ObservingRunner.tasks = []
        self.events = ObservingRunner.events
        self.project = ObservingProject()
        self.shop, self.operations = self.project.shop, self.project.operations

    def exits(
        self, cls: type[BaseOperation[t.Any, t.Any]]
    ) -> list[BaseException | None]:
        return [
            error
            for kind, event_cls, error in self.events
            if kind == "exit" and event_cls is cls
        ]

    def exit_of(self, cls: type[BaseOperation[t.Any, t.Any]]) -> BaseException | None:
        exits = self.exits(cls)
        self.assertEqual(len(exits), 1, f"{cls.__name__} exits")
        return exits[0]

    def entries(self, cls: type[BaseOperation[t.Any, t.Any]]) -> int:
        return sum(
            1
            for kind, event_cls, _ in self.events
            if kind == "enter" and event_cls is cls
        )

    async def test_a_run_is_observed_once_with_its_operation_and_metadata(self) -> None:
        metadata = self.operations.create_metadata(caller=PAYER, run_uid="request-1")
        for name, run in [
            ("run", self.operations.run),
            ("run_safe", self.operations.run_safe),
        ]:
            with self.subTest(name):
                self.events.clear()
                ObservingRunner.entered.clear()
                await run(self.shop.pay, PayParameters(5), metadata)
                self.assertEqual(
                    self.events,
                    [("enter", PayOperation, None), ("exit", PayOperation, None)],
                )
                [(operation, observed)] = ObservingRunner.entered
                self.assertIsInstance(operation, PayOperation)
                self.assertIs(observed, metadata)

    async def test_each_operation_of_a_group_is_observed_once(self) -> None:
        metadata = self.operations.create_metadata(caller=CASHIER, run_uid="request-1")
        for name, run in [
            ("run_all_in_group", self.operations.run_all_in_group),
            ("run_each_in_group", self.operations.run_each_in_group),
        ]:
            with self.subTest(name):
                self.events.clear()
                ObservingRunner.entered.clear()
                await run(self.shop.checks, PayParameters(5), metadata)
                for cls in (PayOperation, LimitOperation):
                    self.assertEqual(self.entries(cls), 1)
                    self.assertEqual(self.exits(cls), [None])
                self.assertEqual(len(self.events), 4)
                self.assertEqual(
                    {type(operation) for operation, _ in ObservingRunner.entered},
                    {PayOperation, LimitOperation},
                )
                for _, observed in ObservingRunner.entered:
                    self.assertIs(observed, metadata)

    async def test_the_steps_are_given_the_instance_that_runs(self) -> None:
        metadata = self.operations.create_metadata()
        ran = await self.operations.run(self.shop.itself, None, metadata)
        results = await self.operations.run_all_in_group(
            self.shop.itself_in_group, None, metadata
        )
        [(alone, _), (in_group, _)] = ObservingRunner.entered
        self.assertIs(alone, ran)
        self.assertIs(in_group, results.get(SelfOperation))

    async def test_the_instance_checked_once_is_the_one_that_runs(self) -> None:
        metadata = self.operations.create_metadata(caller=CASHIER, run_uid="request-1")
        parameters = PayParameters(5)
        cases: list[
            tuple[str, Awaitable[t.Any], set[type[BaseOperation[t.Any, t.Any]]]]
        ] = [
            (
                "run",
                self.operations.run(self.shop.pay, parameters, metadata),
                {PayOperation},
            ),
            (
                "run_all_in_group",
                self.operations.run_all_in_group(
                    self.shop.checks, parameters, metadata
                ),
                {PayOperation, LimitOperation},
            ),
            (
                "run_each_in_group",
                self.operations.run_each_in_group(
                    self.shop.checks, parameters, metadata
                ),
                {PayOperation, LimitOperation},
            ),
        ]
        for name, run, classes in cases:
            with self.subTest(name):
                ObservingRunner.checked.clear()
                ObservingRunner.entered.clear()
                await run
                checked = ObservingRunner.checked
                self.assertEqual(len(checked), len(classes))
                self.assertEqual({type(each) for each, _, _ in checked}, classes)
                self.assertEqual(
                    [id(each) for each, _, _ in checked],
                    [id(each) for each, _ in ObservingRunner.entered],
                )
                for _, run_uid, caller_uid in checked:
                    self.assertEqual((run_uid, caller_uid), ("request-1", "cashier"))

    async def test_the_step_runs_in_the_task_of_its_operation(self) -> None:
        task = await self.operations.run(
            self.shop.task, None, self.operations.create_metadata()
        )
        self.assertEqual(ObservingRunner.tasks, [task])

    async def test_an_operation_run_by_another_is_observed_inside_it(self) -> None:
        await self.operations.run(
            self.shop.checkout,
            (PayParameters(1),),
            self.operations.create_metadata(caller=PAYER),
        )
        self.assertEqual(
            self.events,
            [
                ("enter", CheckoutOperation, None),
                ("enter", PayOperation, None),
                ("exit", PayOperation, None),
                ("exit", CheckoutOperation, None),
            ],
        )

    async def test_the_error_of_the_operation_leaves_as_it_is(self) -> None:
        with self.assertRaises(InsufficientFunds) as raised:
            await self.operations.run(
                self.shop.pay,
                PayParameters(500),
                self.operations.create_metadata(caller=PAYER),
            )
        self.assertEqual(self.exits(PayOperation), [raised.exception])

    async def test_a_cancellation_leaves_as_it_is(self) -> None:
        run = asyncio.create_task(
            self.operations.run(
                self.shop.sleep, None, self.operations.create_metadata()
            )
        )
        await asyncio.sleep(0.01)
        run.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await run
        error = self.exit_of(SleepOperation)
        self.assertIsInstance(error, asyncio.CancelledError)

    async def test_a_caller_refused_is_observed_once_and_the_operation_not_run(
        self,
    ) -> None:
        with self.assertLogs(LOGGER, "DEBUG") as logs:
            with self.assertRaises(OperationPermissionsError) as raised:
                await self.operations.run(
                    self.shop.pay,
                    PayParameters(5),
                    self.operations.create_metadata(caller=REFUNDER),
                )
        self.assertFalse(any("started" in line for line in logs.output))
        self.assertEqual(self.entries(PayOperation), 1)
        self.assertEqual(self.exits(PayOperation), [raised.exception])

    async def test_a_group_refused_one_operation_observes_that_one_alone(self) -> None:
        metadata = self.operations.create_metadata(caller=PAYER)
        with self.assertLogs(LOGGER, "DEBUG") as logs:
            with self.assertRaises(OperationPermissionsError) as raised:
                await self.operations.run_all_in_group(
                    self.shop.checks, PayParameters(5), metadata
                )
        [(_, observed)] = ObservingRunner.entered
        self.assertIs(observed, metadata)
        self.assertFalse(any("started" in line for line in logs.output))
        self.assertEqual(
            self.events,
            [
                ("enter", LimitOperation, None),
                ("exit", LimitOperation, raised.exception),
            ],
        )

    async def test_a_cancellation_of_a_check_is_observed(self) -> None:
        project = WaitingProject()
        operations, metadata = project.operations, project.operations.create_metadata()
        parameters = PayParameters(5)
        for name, run in [
            ("run", operations.run(project.shop.pay, parameters, metadata)),
            (
                "run_all_in_group",
                operations.run_all_in_group(project.shop.checks, parameters, metadata),
            ),
            (
                "run_each_in_group",
                operations.run_each_in_group(project.shop.checks, parameters, metadata),
            ),
        ]:
            with self.subTest(name):
                self.events.clear()
                task = asyncio.ensure_future(run)
                await asyncio.sleep(0.01)
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task
                self.assertIsInstance(
                    self.exit_of(PayOperation), asyncio.CancelledError
                )
                self.assertEqual(len(self.events), 2)

    async def test_permissions_an_operation_fails_to_tell_are_observed(self) -> None:
        with self.assertRaises(LookupError) as raised:
            await self.operations.run(
                self.shop.no_permissions, None, self.operations.create_metadata()
            )
        self.assertEqual(self.exits(NoPermissionsOperation), [raised.exception])

    async def test_each_skips_a_refused_operation_observing_its_refusal(self) -> None:
        with self.assertLogs(LOGGER, "DEBUG"):
            await self.operations.run_each_in_group(
                self.shop.checks,
                PayParameters(5),
                self.operations.create_metadata(caller=PAYER),
            )
        self.assertEqual(self.entries(PayOperation), 1)
        self.assertEqual(self.exits(PayOperation), [None])
        self.assertEqual(self.entries(LimitOperation), 1)
        refusal = self.exit_of(LimitOperation)
        self.assertIsInstance(refusal, OperationPermissionsError)

    async def test_each_skips_an_operation_whose_check_fails_observing_it(self) -> None:
        class RemoteChecker(PermissionsChecker):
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

        class RemoteOperationsUnit(ObservingOperationsUnit):
            checker = Slot(RemoteChecker)

        class RemoteProject(ObservingProject):
            operations = Slot(RemoteOperationsUnit)

        project = RemoteProject()
        with self.assertLogs(LOGGER, "DEBUG"):
            await project.operations.run_each_in_group(
                project.shop.checks,
                PayParameters(5),
                project.operations.create_metadata(caller=READER),
            )
        self.assertEqual(self.entries(PayOperation), 1)
        failure = self.exit_of(PayOperation)
        self.assertIsInstance(failure, ConnectionError)
        self.assertEqual(self.entries(LimitOperation), 1)
        self.assertEqual(self.exits(LimitOperation), [None])

    async def test_the_failure_of_one_operation_of_a_group_is_its_own(self) -> None:
        metadata = self.operations.create_metadata()
        with self.subTest("run_all_in_group"):
            with self.assertRaises(ExceptionGroup) as raised:
                await self.operations.run_all_in_group(
                    self.shop.broken, asyncio.Event(), metadata
                )
            self.assertIs(self.exit_of(BrokenOperation), raised.exception.exceptions[0])
            self.assertEqual(self.exits(SignalOperation), [None])
        with self.subTest("run_each_in_group"):
            self.events.clear()
            with self.assertLogs(LOGGER, "WARNING"):
                await self.operations.run_each_in_group(
                    self.shop.broken, asyncio.Event(), metadata
                )
            self.assertIsInstance(self.exit_of(BrokenOperation), ConnectionError)
            self.assertEqual(self.exits(SignalOperation), [None])

    async def test_a_cancellation_of_a_group_operation_is_its_own(self) -> None:
        with self.assertRaises(asyncio.CancelledError):
            await self.operations.run_all_in_group(
                self.shop.cancelled, asyncio.Event(), self.operations.create_metadata()
            )
        error = self.exit_of(CancelledOperation)
        self.assertIsInstance(error, asyncio.CancelledError)
        self.assertEqual(self.exits(SignalOperation), [None])

    async def test_the_steps_run_with_the_uids_of_the_run_bound(self) -> None:
        metadata = self.operations.create_metadata(caller=CASHIER, run_uid="request-1")
        for name, run in [
            ("run_all_in_group", self.operations.run_all_in_group),
            ("run_each_in_group", self.operations.run_each_in_group),
        ]:
            with self.subTest(name):
                ObservingRunner.contexts.clear()
                await run(self.shop.checks, PayParameters(5), metadata)
                self.assertEqual(
                    ObservingRunner.contexts, [("request-1", "cashier")] * 2
                )
        ObservingRunner.contexts.clear()
        await self.operations.run(self.shop.pay, PayParameters(5), metadata)
        self.assertEqual(ObservingRunner.contexts, [("request-1", "cashier")])
