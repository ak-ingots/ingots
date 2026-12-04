"""
The slots of factories: a new entity on every call, owned by the caller, of
one class or of each of several.
"""

__all__ = ("BoundFactories", "BoundFactory", "Factories", "Factory")

import typing as t

from ingots.puer.components import Component

from .base import BaseClassesSlot, BaseClassSlot
from .owner import SlotsOwner

if t.TYPE_CHECKING:
    from collections.abc import Callable

    from ingots.puer.entity import Entity

    from .base import BaseSlot


class BoundFactory[EntityType: Entity]:
    """
    A :class:`Factory` on its owner: calling it creates a new entity on the
    owner's project, and :attr:`cls` tells which before creating one, for
    the class attributes of an operation to check its caller first. A
    subclass of it is the bound class of a factory given one.
    """

    __slots__ = ("_cls", "_factory", "_owner")

    def __init__(self, factory: Factory[EntityType, t.Any], owner: SlotsOwner) -> None:
        self._cls = factory.cls
        # the factory creates, its type aside: a bound factory is covariant
        self._factory: Factory[t.Any, t.Any] = factory
        self._owner = owner

    @t.final
    @property
    def cls(self) -> type[EntityType]:
        """The class of the entities it creates."""
        return self._cls

    @t.final
    @property
    def full_name(self) -> str:
        """The full name of the entities it creates, the place of the factory."""
        prefix = self._owner._slots_get_full_name()
        name = self._factory._name
        return f"{prefix}.{name}" if prefix else name

    @t.final
    def __call__(self) -> EntityType:
        entity: EntityType = self._factory.create_entity(self._cls, self._owner)
        return entity

    @t.override
    def __repr__(self) -> str:
        return f"{type(self).__qualname__}({self._cls.__qualname__})"


class Factory[EntityType: Entity, BoundType = "BoundFactory[EntityType]"](
    BaseClassSlot[EntityType]
):
    """
    A new entity on every call, for one use at a time: an operation run
    concurrently, a handler of one request. On the instance the slot is its
    bound class, a :class:`BoundFactory` creating one on the owner's
    project, on the class the slot itself; a subclass customizes it as a
    :class:`Slot`: ``pay = Factory(LoggedPayOperation)`` where
    ``LoggedPayOperation`` extends ``PayOperation``. Usage::

        class ShopUnit(Unit):
            pay = Factory(PayOperation)
            order = Factory(Order, BoundForm)

        pay = project.shop.pay()  # a new PayOperation
        order = project.shop.order.take(request)  # of BoundForm

    A bound class of its own, extending :class:`BoundFactory`, does at the
    place of the factory what its entities need before one is created:
    checks what makes one, describes it. A subclass declares the factory
    again with that bound class or one extending it.

    The caller owns what it creates: the owner keeps nothing, so the
    project neither walks nor shuts it down. A component, which the
    project shuts down, or a unit, whose slots it walks, has a
    :class:`Slot` instead.

    :raises TypeError: the class is a component or a unit, or the bound
        class does not extend :class:`BoundFactory`.
    """

    @t.overload
    def __init__[KindType: Entity](
        self: "Factory[KindType, BoundFactory[KindType]]", cls: type[KindType]
    ) -> None: ...

    @t.overload
    def __init__(
        self,
        cls: type[EntityType],
        bound: "Callable[[Factory[EntityType, t.Any], SlotsOwner], BoundType]",
    ) -> None: ...

    def __init__(
        self, cls: type[t.Any], bound: "Callable[..., t.Any]" = BoundFactory
    ) -> None:
        _check_class(type(self), cls)
        if not (isinstance(bound, type) and issubclass(bound, BoundFactory)):
            raise TypeError(
                f"{type(self).__qualname__}({cls.__qualname__}, {bound!r}): "
                f"a bound class extends BoundFactory"
            )
        super().__init__(cls)
        self._bound: type[BoundFactory[t.Any]] = bound

    @t.overload
    def __get__(self, obj: None, owner: type) -> t.Self: ...

    @t.overload
    def __get__(self, obj: "SlotsOwner", owner: type) -> BoundType: ...

    @t.final
    def __get__(self, obj: "SlotsOwner | None", owner: type) -> "t.Self | BoundType":
        if obj is None:
            return self
        # of the bound class the overloads of __init__ typed
        return t.cast(BoundType, self._bound(self, obj))

    @t.override
    def __repr__(self) -> str:
        if self._bound is BoundFactory:
            return super().__repr__()
        names = f"{self.cls.__qualname__}, {self._bound.__qualname__}"
        return f"{type(self).__qualname__}({names})"

    @t.override
    def _extends(self, base: "BaseSlot[t.Any]") -> bool:
        """Of its kind, of the bound class of ``base`` or one extending it."""
        return super()._extends(base) and self._extends_bound(base)

    @t.override
    def _joins(self, base: "BaseSlot[t.Any]") -> bool:
        return super()._joins(base) and self._extends_bound(base)

    def _extends_bound(self, base: "BaseSlot[t.Any]") -> bool:
        return issubclass(self._bound, t.cast(Factory[t.Any, t.Any], base)._bound)


class Factories[EntityType: Entity](BaseClassesSlot[EntityType]):
    """
    A new entity of each of its classes on every call, in their order: the
    operations a runner runs together, ``run_all_in_group()`` of the operations of
    the defaults. On the instance the slot is a :class:`BoundFactories`,
    on the class the slot itself; a subclass declares it again, from the
    classes of its base. Usage::

        class ShopUnit(Unit):
            checks = Factories[BaseOperation[Order, t.Any]](
                StockOperation, LimitOperation
            )

        class AppShopUnit(ShopUnit):
            checks = Factories[BaseOperation[Order, t.Any]](
                *ShopUnit.checks.classes, FraudOperation
            )

        checks = project.shop.checks()  # a new entity of each class

    The caller owns what it creates, as of a :class:`Factory`.

    :raises TypeError: a class is a component or a unit.
    """

    def __init__(self, *classes: type[EntityType]) -> None:
        for cls in classes:
            _check_class(type(self), cls)
        super().__init__(*classes)

    @t.overload
    def __get__(self, obj: None, owner: type) -> t.Self: ...

    @t.overload
    def __get__(
        self, obj: "SlotsOwner", owner: type
    ) -> "BoundFactories[EntityType]": ...

    @t.final
    def __get__(
        self, obj: "SlotsOwner | None", owner: type
    ) -> "t.Self | BoundFactories[EntityType]":
        if obj is None:
            return self
        return BoundFactories(self, obj)


@t.final
class BoundFactories[EntityType: Entity]:
    """
    A :class:`Factories` on its owner: calling it creates a new entity of
    each class on the owner's project, and :attr:`classes` tells which
    before creating any.
    """

    __slots__ = ("_classes", "_factories", "_owner")

    def __init__(self, factories: Factories[EntityType], owner: SlotsOwner) -> None:
        self._classes = factories.classes
        # the factories create, their type aside: bound ones are covariant
        self._factories: Factories[t.Any] = factories
        self._owner = owner

    @property
    def classes(self) -> tuple[type[EntityType], ...]:
        """The classes of the entities it creates, in their order."""
        return self._classes

    def __call__(self) -> tuple[EntityType, ...]:
        factories, owner = self._factories, self._owner
        entities: tuple[EntityType, ...] = tuple(
            factories.create_entity(cls, owner) for cls in self._classes
        )
        return entities

    @t.override
    def __repr__(self) -> str:
        names = ", ".join(cls.__qualname__ for cls in self._classes)
        return f"{type(self).__qualname__}({names})"


def _check_class(slot: type, cls: type) -> None:
    # a component is shut down by its project, a unit walked: both are owned
    if issubclass(cls, (Component, SlotsOwner)):
        raise TypeError(
            f"{slot.__qualname__}({cls.__qualname__}): a component or a unit "
            f"has a Slot"
        )
