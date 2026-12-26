"""
A shop paying and refunding, with its stock, each a unit binding its
permissions, their domains ``shop`` and ``shop.stock``; the groups of its
operations, and their callers.
"""

import asyncio
import typing as t
from dataclasses import dataclass

from ingots.defaults import Project
from ingots.defaults.operations import (
    BaseOperation,
    Caller,
    OperationMetadata,
    OperationsOwner,
    PermissionFlags,
    Permissions,
    PermissionsSlot,
)
from ingots.defaults.operations.runner import CALLER_UID, RUN_UID
from ingots.puer import Factories, Factory, Slot, Unit


@dataclass(frozen=True)
class PayParameters:
    amount: int


@dataclass(frozen=True)
class Receipt:
    amount: int
    logged_as: tuple[str, str]


class InsufficientFunds(Exception):
    pass


class LimitExceeded(Exception):
    pass


class PayOperation(BaseOperation[PayParameters, Receipt]):
    parent: "ShopUnit"

    @t.override
    def _get_permissions(self) -> Permissions:
        permissions = self.parent.permissions
        return permissions(permissions.flags.PAY)

    @t.override
    async def _run(
        self, parameters: PayParameters, metadata: OperationMetadata
    ) -> Receipt:
        if parameters.amount > 100:
            raise InsufficientFunds("insufficient funds", parameters.amount)
        return Receipt(parameters.amount, (RUN_UID.get(), CALLER_UID.get()))


class LimitOperation(BaseOperation[PayParameters, int]):
    """The limit left after a payment, told by the stock."""

    parent: "ShopUnit"

    @t.override
    def _get_permissions(self) -> Permissions:
        permissions = self.parent.stock.permissions
        return permissions(permissions.flags.READ)

    @t.override
    async def _run(self, parameters: PayParameters, metadata: OperationMetadata) -> int:
        if parameters.amount > 50:
            raise LimitExceeded("over the limit", parameters.amount)
        return 50 - parameters.amount


class RefundOperation(BaseOperation[int, int]):
    """Requires the reading of the stock too while the refunds are restricted."""

    parent: "ShopUnit"

    @t.override
    def _get_permissions(self) -> Permissions:
        permissions = self.parent.permissions
        required = permissions(permissions.flags.REFUND)
        return required | READ if self.parent.is_restricted else required

    @t.override
    async def _run(self, parameters: int, metadata: OperationMetadata) -> int:
        return -parameters


class OpenOperation[ParametersType, ResultType](
    BaseOperation[ParametersType, ResultType]
):
    """An operation anyone may run."""

    @t.override
    def _get_permissions(self) -> Permissions:
        return Permissions()


class CheckoutOperation(OpenOperation[tuple[PayParameters, ...], list[Receipt]]):
    project: "ShopProject"

    @t.override
    async def _run(
        self, parameters: tuple[PayParameters, ...], metadata: OperationMetadata
    ) -> list[Receipt]:
        operations = self.project.operations
        return [
            await operations.run(self.project.shop.pay, payment, metadata)
            for payment in parameters
        ]


class PingOperation(OpenOperation[None, str]):
    @t.override
    async def _run(self, parameters: None, metadata: OperationMetadata) -> str:
        return "pong"


class CountOperation(OpenOperation[None, tuple[int, str]]):
    """How many times this instance ran, and the run it is logged as."""

    runs = 0

    @t.override
    async def _run(
        self, parameters: None, metadata: OperationMetadata
    ) -> tuple[int, str]:
        self.runs += 1
        await asyncio.sleep(0)
        return self.runs, RUN_UID.get()


class SleepOperation(OpenOperation[None, None]):
    @t.override
    async def _run(self, parameters: None, metadata: OperationMetadata) -> None:
        await asyncio.sleep(10)


class WaitOperation(OpenOperation[asyncio.Event, str]):
    @t.override
    async def _run(self, parameters: asyncio.Event, metadata: OperationMetadata) -> str:
        await parameters.wait()
        return "waited"


class SignalOperation(OpenOperation[asyncio.Event, str]):
    """Signals after a while: whatever fails at once has failed by then."""

    @t.override
    async def _run(self, parameters: asyncio.Event, metadata: OperationMetadata) -> str:
        await asyncio.sleep(0.01)
        parameters.set()
        return "signalled"


class BrokenOperation(OpenOperation[asyncio.Event, None]):
    @t.override
    async def _run(
        self, parameters: asyncio.Event, metadata: OperationMetadata
    ) -> None:
        raise ConnectionError("no stock")


class CancelledOperation(OpenOperation[asyncio.Event, None]):
    @t.override
    async def _run(
        self, parameters: asyncio.Event, metadata: OperationMetadata
    ) -> None:
        raise asyncio.CancelledError()


class StockUnit(OperationsOwner, Unit):
    class Flags(PermissionFlags):
        READ = 1 << 0

    permissions = PermissionsSlot(Flags)


class ShopUnit(OperationsOwner, Unit):
    class Flags(PermissionFlags):
        PAY = 1 << 0
        REFUND = 1 << 1

    permissions = PermissionsSlot(Flags)

    stock = Slot(StockUnit)

    pay = Factory(PayOperation)
    refund = Factory(RefundOperation)
    checkout = Factory(CheckoutOperation)
    ping = Factory(PingOperation)
    count = Factory(CountOperation)
    sleep = Factory(SleepOperation)

    checks = Factories[BaseOperation[PayParameters, t.Any]](
        PayOperation, LimitOperation
    )
    # the first waits for the second: one after the other, it never ends
    handshake = Factories[BaseOperation[asyncio.Event, t.Any]](
        WaitOperation, SignalOperation
    )
    broken = Factories[BaseOperation[asyncio.Event, t.Any]](
        BrokenOperation, SignalOperation
    )
    cancelled = Factories[BaseOperation[asyncio.Event, t.Any]](
        CancelledOperation, SignalOperation
    )
    sleeps = Factories[BaseOperation[None, t.Any]](PingOperation, SleepOperation)
    empty = Factories[BaseOperation[None, t.Any]]()

    is_restricted = False


class ShopProject(Project):
    shop = Slot(ShopUnit)


# the masks of the callers, by the domains of the units of the project
PAY: t.Final = Permissions({"shop": ShopUnit.Flags.PAY})
REFUND: t.Final = Permissions({"shop": ShopUnit.Flags.REFUND})
READ: t.Final = Permissions({"shop.stock": StockUnit.Flags.READ})

ROOT: t.Final = Caller(uid="root", is_root=True)
PAYER: t.Final = Caller(uid="payer", permissions=PAY)
REFUNDER: t.Final = Caller(uid="refunder", permissions=REFUND)
CASHIER: t.Final = Caller(uid="cashier", permissions=PAY | READ)
READER: t.Final = Caller(uid="reader", permissions=READ)
