"""The runner of the operations: one flow for every run."""

__all__ = ("CALLER_UID", "RUN_UID", "OperationsRunner")

import asyncio
import contextlib
import logging
import typing as t

from ingots.defaults.logging.context import LogContextVar
from ingots.puer import Entity

from .errors import OperationPermissionsError
from .results import OperationsResults

if t.TYPE_CHECKING:
    from collections.abc import Iterator

    from ingots.defaults.project import Project
    from ingots.puer import BoundFactories, BoundFactory

    from .operation import BaseOperation, OperationMetadata

logger = logging.getLogger(__name__)

RUN_UID: t.Final = LogContextVar[str]("operation_run_uid")
"""The uid of the run in the log records of an operation."""

CALLER_UID: t.Final = LogContextVar[str]("operation_caller_uid")
"""The uid of the caller in the log records of an operation."""


class OperationsRunner(Entity):
    """
    Runs an operation from its factory, a new instance each time, so that
    runs go on concurrently: the uid of the run and of the caller go into
    the log records, the factory creates the operation, the checker of the
    project lets the caller run it or refuses, by what the operation
    requires, its :meth:`~BaseOperation.get_permissions`, then the result
    comes back. A refused caller costs an instance, of nothing but a weak
    reference to the project. An operation runs another through
    the runner too, passing its metadata on: the chain logs one run uid,
    and the checker checks the caller for each operation. An exception of
    the operation is raised as it is, logged by its ``repr()``, its message
    and its context, without its traceback: its handler, a policy of a
    server for one, logs it as it decides.

    Operations taking the same parameters run together from the slot of
    their factories, by one of two strategies: :meth:`run_all_in_group`,
    the group as a whole, the policies of a change for one, and
    :meth:`run_each_in_group`, each on its own, the subscribers of an
    event.

    The four are final. A subclass in the slot ``runner`` surrounds the two
    steps every operation goes through, :meth:`_check` and
    :meth:`_run_operation`: to measure them, for one.
    """

    project: "Project"

    @t.final
    async def run[ParametersType, ResultType](
        self,
        factory: "BoundFactory[BaseOperation[ParametersType, ResultType]]",
        parameters: ParametersType,
        metadata: "OperationMetadata",
    ) -> ResultType:
        """
        Runs the operation ``factory`` creates, ``project.shop.pay``, with
        ``parameters`` for the caller of ``metadata``.

        :raises OperationPermissionsError: the caller may not run it.
        """
        with _bind_uids(metadata):
            operation = factory()
            await self._check(operation, metadata)
            return await self._run_operation(operation, parameters, metadata)

    @t.final
    async def run_safe[ParametersType, ResultType](
        self,
        factory: "BoundFactory[BaseOperation[ParametersType, ResultType]]",
        parameters: ParametersType,
        metadata: "OperationMetadata",
    ) -> ResultType | None:
        """
        Runs the operation as :meth:`run` does, giving ``None`` for its
        result when it fails: for one whose failure must not fail its
        caller, an entry of an activity log for one. Nothing handles the
        exception afterwards, so it is logged at ``WARNING`` with its
        traceback.
        """
        try:
            return await self.run(factory, parameters, metadata)
        except Exception as error:
            logger.warning(
                "<%s>: failure ignored: %r",
                factory.cls.__qualname__,
                error,
                exc_info=error,
            )
            return None

    @t.final
    async def run_all_in_group[ParametersType](
        self,
        factories: "BoundFactories[BaseOperation[ParametersType, t.Any]]",
        parameters: ParametersType,
        metadata: "OperationMetadata",
    ) -> OperationsResults:
        """
        Runs the operations ``factories`` creates, ``project.shop.checks``,
        as a whole: concurrently, each with ``parameters`` for the caller of
        ``metadata``, the caller checked for every one before any runs, and
        every one run to its end, whatever the others do. The context of the
        logs is bound once for them all. For operations deciding together,
        the policies of a change: one skipped would be a check bypassed.

        :raises OperationPermissionsError: the caller may not run one; none
            runs.
        :raises ExceptionGroup: some failed, their exceptions in the order
            of their classes.
        """
        with _bind_uids(metadata):
            operations = factories()
            for operation in operations:
                await self._check(operation, metadata)
            outcomes = await asyncio.gather(
                *(
                    self._run_operation(operation, parameters, metadata)
                    for operation in operations
                ),
                return_exceptions=True,
            )
        errors: list[Exception] = []
        for outcome in outcomes:
            if isinstance(outcome, Exception):
                errors.append(outcome)
            elif isinstance(outcome, BaseException):
                raise outcome  # a cancellation goes through, not a failure
        if errors:
            raise ExceptionGroup(
                f"{len(errors)} of {len(operations)} operations failed", errors
            )
        return OperationsResults(dict(zip(factories.classes, outcomes)))

    @t.final
    async def run_each_in_group[ParametersType](
        self,
        factories: "BoundFactories[BaseOperation[ParametersType, t.Any]]",
        parameters: ParametersType,
        metadata: "OperationMetadata",
    ) -> None:
        """
        Runs the operations ``factories`` creates, ``project.shop.checks``,
        each on its own: the caller checked for each, one it may not run,
        or whose check fails, skipped, the others run concurrently to their
        end, each with ``parameters``. A refusal and a failure are logged at
        ``WARNING``, none raised, as :meth:`run_safe` does. For operations
        independent of each other, the subscribers of an event: a reaction
        does not depend on the others.
        """
        with _bind_uids(metadata):
            permitted = []
            for operation in factories():
                try:
                    await self._check(operation, metadata)
                except OperationPermissionsError as error:
                    logger.warning(
                        "<%s>: skipped: %r", type(operation).__qualname__, error
                    )
                    continue
                except Exception as error:  # not known to be allowed: not run
                    logger.warning(
                        "<%s>: skipped, its check failed: %r",
                        type(operation).__qualname__,
                        error,
                        exc_info=error,
                    )
                    continue
                permitted.append(operation)
            outcomes = await asyncio.gather(
                *(
                    self._run_operation(operation, parameters, metadata)
                    for operation in permitted
                ),
                return_exceptions=True,
            )
        for operation, outcome in zip(permitted, outcomes):
            if isinstance(outcome, Exception):
                logger.warning(
                    "<%s>: failure ignored: %r",
                    type(operation).__qualname__,
                    outcome,
                    exc_info=outcome,
                )
            elif isinstance(outcome, BaseException):
                raise outcome  # a cancellation goes through, not a failure

    async def _check(
        self, operation: "BaseOperation[t.Any, t.Any]", metadata: "OperationMetadata"
    ) -> None:
        """
        Checks the caller of ``metadata`` for ``operation``, before it runs; in
        a group, for every one before any runs. An override calls this one and
        raises what it raised: returning, it lets the caller in.
        """
        await self.project.operations.checker.check(
            type(operation), operation.get_permissions(), metadata
        )

    async def _run_operation[ParametersType, ResultType](
        self,
        operation: "BaseOperation[ParametersType, ResultType]",
        parameters: ParametersType,
        metadata: "OperationMetadata",
    ) -> ResultType:
        """
        Runs ``operation``, its caller checked, the context of the logs bound:
        what every run shares, alone or in a group. An override calls this one,
        measuring it for one, and raises what it raised.
        """
        # a success is logged at DEBUG alone, its cost on every call of a server
        logger.debug("%r: started", operation)
        try:
            result = await operation._run(parameters, metadata)
        except Exception as error:
            logger.info("%r: failed: %r", operation, error)
            raise
        logger.debug("%r: done: %r -> %r", operation, parameters, result)
        return result


@contextlib.contextmanager
def _bind_uids(metadata: "OperationMetadata") -> "Iterator[None]":
    with RUN_UID.bind(metadata.run_uid), CALLER_UID.bind(metadata.caller.uid):
        yield
