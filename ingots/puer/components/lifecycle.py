"""The life of the components: configured on first use, shut down by order."""

__all__ = ("ComponentsLifecycle", "ComponentsOwner", "is_configured")

import asyncio
import contextvars
import itertools
import logging
import typing as t

from ingots.puer.constants import ProjectState

from .component import Component

logger = logging.getLogger(__name__)


class _Configuration:
    """A component being configured, and those it waits for meanwhile."""

    __slots__ = ("component", "task", "waits_for")

    task: asyncio.Task[None]

    def __init__(self, component: Component) -> None:
        self.component = component
        self.waits_for: list[_Configuration] = []

    def find_path(self, target: "_Configuration") -> "list[_Configuration] | None":
        """The configurations from this one to ``target``, each waiting for the next."""
        if self is target:
            return [self]
        if self.task.done():  # a task it left behind may wait still, it does not
            return None
        for item in self.waits_for:
            path = item.find_path(target)
            if path is not None:
                return [self, *path]
        return None


# the configuration this code runs in, inherited by the tasks it starts; a
# context variable lives at module level, its component is of any project
_current: contextvars.ContextVar[_Configuration | None] = contextvars.ContextVar(
    "ingots_current_configuration", default=None
)


class ComponentsOwner:
    """
    The owner of the components' life: the project. Every ``await`` of a
    component goes through its :class:`ComponentsLifecycle`.
    """

    @t.final
    def _components_get_lifecycle(self) -> "ComponentsLifecycle":
        """The lifecycle of the owner's components."""
        # created on first use, not in __init__: a subclass whose __init__
        # forgets super() still gets it
        lifecycle: ComponentsLifecycle | None = vars(self).get("_components_lifecycle")
        if lifecycle is None:
            lifecycle = self._components_lifecycle = ComponentsLifecycle()
        return lifecycle


class ComponentsLifecycle:
    """
    The components of one project through their life: configures each once,
    keeps the configured ones and shuts them down by order.
    """

    def __init__(self) -> None:
        # by id(): an entity may compare equal to another, or not hash
        self._configured: dict[int, Component] = {}
        self._configuring: dict[int, _Configuration] = {}

    def is_configured(self, component: Component) -> bool:
        """Whether the component is configured and not shut down yet."""
        return id(component) in self._configured

    async def configure[ComponentType: Component](
        self, component: ComponentType
    ) -> ComponentType:
        """
        Configures the component once and gives it back; concurrent callers
        wait for the same configuration, which a cancelled caller does not
        cancel. After a failed configuration, the next call tries again.

        :raises RuntimeError: the project is shutting down, or the component
            waits for itself through the components it configures with. A task
            a component starts while it configures waits on its behalf until
            it is configured: whether the component awaits it is not known.
        """
        if self.is_configured(component):
            return component
        configuration = self._configuring.get(id(component))
        if configuration is None:
            configuration = self._start(component)
        waiter = _current.get()
        if waiter is None or waiter.task.done():
            await asyncio.shield(configuration.task)
            return component

        path = configuration.find_path(waiter)
        if path is not None:
            names = " → ".join(
                _describe(item.component) for item in (*path, configuration)
            )
            raise RuntimeError(f"the components wait for each other: {names}")
        waiter.waits_for.append(configuration)
        try:
            await asyncio.shield(configuration.task)
        finally:
            waiter.waits_for.remove(configuration)
        return component

    async def shut_down(self) -> None:
        """
        Shuts down the configured components, order by order, 1 first; those
        of one order together. A component that fails to shut down is
        logged. A configuration still running is waited for first.
        """
        await asyncio.gather(
            *(item.task for item in self._configuring.values()), return_exceptions=True
        )
        components = list(self._configured.values())
        self._configured.clear()

        def order(component: Component) -> int:
            return component.SHUTDOWN_ORDER

        for number, group in itertools.groupby(sorted(components, key=order), order):
            batch = list(group)
            logger.debug("shutting down the components of order %s: %s", number, batch)
            results = await asyncio.gather(
                *(item._shut_down() for item in batch), return_exceptions=True
            )
            for component, result in zip(batch, results):
                if isinstance(result, BaseException):
                    logger.error(
                        "%s failed to shut down: %r",
                        _describe(component),
                        result,
                        exc_info=result,
                    )

    def _start(self, component: Component) -> _Configuration:
        state = component.project.state
        if state is not ProjectState.ACTIVE:
            raise RuntimeError(
                f"{_describe(component)}: the project is {state.value}, "
                f"no component is configured"
            )
        configuration = self._configuring[id(component)] = _Configuration(component)
        # not eager: it reads its own task
        configuration.task = asyncio.create_task(
            self._configure(configuration), eager_start=False
        )
        return configuration

    async def _configure(self, configuration: _Configuration) -> None:
        component = configuration.component
        _current.set(configuration)
        try:
            await component._configure()
            self._configured[id(component)] = component
        finally:
            del self._configuring[id(component)]


def is_configured(component: Component) -> bool:
    """Whether the component is configured: awaited, not shut down yet."""
    return component.project._components_get_lifecycle().is_configured(component)


def _describe(component: Component) -> str:
    # the path of the component in its project, its class out of the slots
    return component.full_name
