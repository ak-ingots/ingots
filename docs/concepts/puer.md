# PUER: projects, units, entities

Ingots is built around PUER, *Project-Unit-Entity-Runner*: an application is a
tree whose root is a **project**, whose branches are **units** and whose
leaves are **entities**; a **runner** drives the project. The tree is declared
on classes and composed by inheritance
([ADR 0004](https://github.com/ak-ingots/ingots-libs/blob/main/docs/adr/0004-static-composition-with-typed-slots.md)),
so mypy and the IDE see it as precisely as the code that runs.

## The roles

Project
: The root of the tree. In an application, the project *is* the application:
  everything it consists of hangs off it. In an addon, the project is the set
  of units the addon brings; an application combines addons by inheriting
  from their projects. Every unit and entity belongs to exactly one project,
  and several projects live in one process side by side without sharing
  anything.

Unit
: A namespace for the nested units and entities of one domain area: what an
  addon calls `auth`, `inventory` or `storage`. A unit groups, it does not do
  the work itself; it may nest other units to any depth.

Entity
: The workhorse: the object that does the work of the system - talks to a
  database, handles a request, computes a result. An entity reaches the rest
  of the system through its project and its parents.

Runner
: Drives a project: creates it, configures it, runs a workflow (a command,
  a server, ...), and shuts it down. It is the only long-lived holder of the project and drops it when
  done.

## Slots

A project or a unit declares its children as slots:
{py:class}`~ingots.puer.slots.Slot` descriptors on the class.

```python
from ingots.puer import Entity, Project, Slot, Unit


class Repository(Entity):
    def load(self) -> str: ...


class Storage(Unit):
    repository = Slot(Repository)


class StorageProject(Project):
    storage = Slot(Storage)
```

- **On the instance**, a slot is the child: `project.storage.repository` is a
  `Repository`, created on first access and kept by its owner. Nothing is
  created before it is used.
- **On the class**, a slot is the declaration: `StorageProject.storage` is the
  slot itself, and `StorageProject.storage.cls` the class it creates. The
  framework walks these declarations (to build a CLI, for example) without
  creating anything.
- A slot is never assigned: `project.storage = ...` raises `AttributeError`,
  and mypy rejects it.

An entity for one use at a time, an operation run concurrently, has a
{py:class}`~ingots.puer.slots.Factory` instead: on the instance it is a
{py:class}`~ingots.puer.slots.BoundFactory` creating a new entity on every
call, `project.shop.pay()`, typed by the class it creates, which its `cls`
gives before creating any. The caller owns what it creates, so the project
neither walks nor shuts it down; a component or a unit has a slot. A
subclass customizes a factory as it does a slot.

A factory may be given a bound class of its own, extending `BoundFactory`:
`Factory(Order, BoundForm)` is a `BoundForm[Order]` on the instance, doing
at the place of the factory, its `full_name`, what the entities need
before one is created, as checking what makes one. A subclass declares
the factory again with that bound class or one extending it.

Several classes have a {py:class}`~ingots.puer.slots.Factories`, one
entity of each on every call, in their order: the operations run together
by the defaults. Its type is given, `Factories[BaseOperation[Order, t.Any]]`,
and a subclass declares it again with any classes, those of its base from
`classes` among them. A slot of one class extends
{py:class}`~ingots.puer.slots.BaseClassSlot`, one of several
{py:class}`~ingots.puer.slots.BaseClassesSlot`.

A project or a unit is a {py:class}`~ingots.puer.slots.owner.SlotsOwner`: its
`slots_` methods walk its slots of one class, all of them or those holding
one kind of entity, typed by that kind, and create nothing on the way.

- `StorageProject.slots_iter(Unit)` gives the names and the slots of the
  class itself; `StorageProject.slots_walk(Repository)` goes down through the
  units too, with dotted paths: `storage.repository`.
- `project.slots_find_entity("storage.repository", Repository)` gives the
  entity at a path, created with the units on the way; a path without a
  slot of that kind raises `LookupError` and creates nothing.
- `project.slots_walk_entities()` gives the entities created so far.
- `project.slots_find_path(entity)` gives the path of an entity created
  under it.

## The place of an entity

An entity is created by its owner, the slot or the factory of its
attribute, by {py:meth}`~ingots.puer.slots.BaseSlot.create_entity`: its place
first, then its `__init__`, which takes nothing and has the place already.
The place is the parents, from the project to the owner of the slot, and the
name of the slot:

- `entity.parents`, `(project, project.storage)`; `entity.project`, the
  first, `entity.parent`, the last;
- `entity.name`, `"repository"`, and `entity.full_name`, the dotted path from
  the project, `"storage.repository"`, built once; a unit in two slots has two
  full names, an entity of a factory the full name of the factory;
- `entity.find_parent(Storage)`, the nearest of the parents of a kind,
  typed by it, `LookupError` if none is.

```python
class Repository(Entity):
    parent: "Storage"  # narrowed, as the project is

    def __init__(self) -> None:
        super().__init__()
        self.table = self.full_name.replace(".", "_")  # the place is known
```

A kind of slot gives its entities more before their `__init__` by the hook
{py:meth}`~ingots.puer.slots.BaseSlot._prepare_entity`, their place set. An
entity out of the slots, a component made once, an entity of a test, is
created by {py:func}`~ingots.puer.create_entity` under a parent, at the name
of its class by default: `create_entity(Repository, project.storage)`.

## Customization

A subclass customizes a child by declaring its slot again with a subclass of
the original class. A customization deep in the tree takes one short class
per level:

```python
class CachedRepository(Repository):
    def load(self) -> str:
        return f"cached {super().load()}"


class AppStorage(Storage):
    repository = Slot(CachedRepository)


class AppProject(StorageProject):
    storage = Slot(AppStorage)
```

`AppProject().storage.repository` is a `CachedRepository`, and mypy knows it.

The type of a slot is its class, unless an annotation declares a wider one:
a default of a kind, which a subclass replaces by any class of the kind, a
sibling of the default too:

```python
class Storage(Unit):
    cache: Slot[BaseCache] = Slot(MemoryCache)  # any BaseCache will do


class AppStorage(Storage):
    cache = Slot(RedisCache)  # not a MemoryCache: a BaseCache
```

A slot declared again is checked for its kind when the class is created, a
`Slot` replaced by a `Slot`, a `Factory` by a `Factory`; the class it holds
is for mypy to check, against the type of the slot of the base.
An entity that needs more than its own addon's project narrows the type of its
back-reference with an annotation, and of its parent so:

```python
class CachedRepository(Repository):
    project: "AppProject"  # the application's neighbours are visible and typed
    parent: "AppStorage"
```

## Combining addons

An application combines addons by inheriting from their projects:
`class AppProject(AuthProject, InventoryProject)`. Slots that only one addon
declares are inherited as they are. Where two addons extend the same default
(settings, typically) and so hold unrelated classes in one slot, the
application declares that slot with a class joining them:

```python
class AppSettingsUnit(AuthSettingsUnit, InventorySettingsUnit): ...


class AppProject(AuthProject, InventoryProject):
    settings = Slot(AppSettingsUnit)
```

The rule behind it is checked when a class is created: a slot the class
inherits, declaring none, from one of bases holding different slots, must
hold a subclass of what each of them holds. Without the join, `AppProject`
fails at import time with a `TypeError` naming the slot and the bases, not
in production: the order of the bases picks no slot silently. mypy refuses
it too, unless the bases keep a wider annotation alike, siblings of one
contract, where the check is the only one to tell.

A slot of several classes, `Factories`, is held to the rule too: for each class
of the other bases it holds that class or a subclass. Two addons adding to one
group are joined by the classes of both, a class once:

```python
class AppShopUnit(AuthShopUnit, StockShopUnit):
    checks = Factories[BaseOperation[Order, t.Any]](
        *AuthShopUnit.checks.classes, *StockShopUnit.checks.classes
    )
```

## Lifetime

Entities hold their parents, the project first, through weak references:
the tree has no reference cycles, and a project dies as soon as its holder
drops it.

- Someone must hold the project. `AppProject().storage.repository` fails with
  `ReferenceError`: the temporary project is gone before the second dot, and
  no entity is created for a project gone.
- An entity that outlives its project keeps its own state, but reaching for
  the project or a parent raises `ReferenceError`.
- `entity.project` and `entity.parent` are for immediate use. Kept in an
  attribute or a callback (`self.project.method` binds the project), they
  keep the project alive.

## The runner

{py:class}`~ingots.puer.runner.BaseRunner` runs a project in three stages:

1. creates the project and configures it: awaits its `_configure()` hook;
2. runs the workflow, `_run_workflow()`, until it finishes or is stopped;
3. shuts the project down, whatever happened before, and drops the
   project.

It assumes nothing about where a run's input comes from: a subclass
implements the workflow, `_run_workflow()` and, to stop without being
cancelled, `_stop_workflow()`, and sets `_debug` and `_graceful_timeout` in
`_prepare_run()`. The {doc}`command runner <../defaults/cli>` of the
defaults is one such runner.

## What to call, what to override

The framework keeps the flow of a project in its own hands and leaves the
details to its subclasses:

- **Final methods are called, not overridden**: `runner.run()`,
  `await component`, the `slots_` methods. mypy rejects an override
  (`@typing.final`), so a forgotten `super()` cannot break them. The
  shutdown of a project is final too, and only the runner runs it.
- **Hooks are overridden, not called**: their names start with an
  underscore, and the framework calls them at their moment.
  `Project._configure()`, `Project._shut_down()`,
  `BaseRunner._run_workflow()`, `BaseCommand._run()`,
  `Component._configure()` do the work of their class. They are empty
  or abstract in the framework: an override calls `super()` only to keep
  what its own bases do, an addon's project for example.
- An override says so with `@typing.override`. With mypy's
  `explicit-override` error code on, as in Ingots itself, a method that
  overrides a hook by chance, or a hook misspelt, is an error.
- Everything else with an underscore belongs to `ingots.puer` itself.

SIGINT and SIGTERM stop the run, from the configuring to the end of the
shutdown, and each further one insists more:

- the first calls `_stop_workflow()`, and cancels the workflow if it is still
  running after the graceful timeout (5 seconds by default); while
  configuring or shutting down, which cannot be asked to stop, it cancels
  them;
- the second cancels the current stage at once;
- the third kills the process with the signal, as if there were no runner,
  for a stage that does not even give in to cancelling.

A project whose configuring fails or is cancelled may be half set up, so it
is shut down all the same, without running the workflow. Shutting down that
is cancelled may leave resources behind, and the cancelling is logged.

The exit code is the workflow's, 1 when a stage fails or is cancelled; a
killed process reports the signal.

A failed stage is logged with its traceback, a
{py:class}`~ingots.puer.UserError` by its message alone: a mistake of the
user of the application, a wrong config or a missing file, which the
traceback would not explain better.
