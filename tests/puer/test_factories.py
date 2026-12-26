import typing as t
import unittest
import weakref

from ingots.puer import (
    BoundFactories,
    BoundFactory,
    Component,
    Entity,
    Factories,
    Factory,
    Project,
    Slot,
    Unit,
)


class Run(Entity):
    pass


class LoggedRun(Run):
    pass


class TimedRun(Run):
    pass


class Audit(Entity):
    pass


class Server(Component):
    pass


class RunsUnit(Unit):
    run = Factory(Run)
    group = Factories[Entity](Run, Audit, Run)
    audit = Slot(Audit)


class RunsProject(Project):
    runs = Slot(RunsUnit)
    run = Factory(Run)


class FactoryTestCase(unittest.TestCase):
    def test_on_the_class_it_is_the_factory_telling_its_class(self) -> None:
        factory = RunsUnit.run
        t.assert_type(factory, Factory[Run])
        self.assertIs(factory.cls, Run)
        self.assertEqual(repr(factory), "Factory(Run)")

    def test_every_call_creates_an_entity_the_caller_owns(self) -> None:
        p = RunsProject()
        create = p.runs.run
        t.assert_type(create, BoundFactory[Run])
        self.assertIs(create.cls, Run)
        self.assertEqual(repr(create), "BoundFactory(Run)")
        first, second = create(), p.runs.run()
        self.assertIsInstance(first, Run)
        self.assertIsNot(first, second)
        self.assertIs(first.project, p)
        ref = weakref.ref(first)
        del first
        self.assertIsNone(ref(), "the owner keeps it")

    def test_a_factory_is_walked_but_holds_no_entity_to_find(self) -> None:
        self.assertEqual(
            [path for path, _ in RunsProject.slots_walk(Run)], ["runs.run", "run"]
        )
        p = RunsProject()
        with self.assertRaisesRegex(LookupError, "no slot of Run at 'runs.run'"):
            p.slots_find_entity("runs.run", Run)
        with self.assertRaises(LookupError):
            p.slots_find_path(p.runs.run())

    def test_its_full_name_is_that_of_its_entities(self) -> None:
        p = RunsProject()
        for create, full_name in ((p.runs.run, "runs.run"), (p.run, "run")):
            with self.subTest(full_name):
                self.assertEqual(create.full_name, full_name)
                self.assertEqual(create().full_name, full_name)

    def test_a_subclass_declares_it_again_with_its_class(self) -> None:
        class AppProject(RunsProject):
            run = Factory(LoggedRun)

        t.assert_type(AppProject().run(), LoggedRun)
        self.assertIsInstance(AppProject().run(), LoggedRun)

    def test_a_factory_and_a_slot_do_not_replace_each_other(self) -> None:
        with self.assertRaisesRegex(TypeError, r"ToSlot\.run = Slot\(Run\)"):

            class ToSlot(RunsUnit):
                run = Slot(Run)  # type: ignore[assignment]

        with self.assertRaisesRegex(TypeError, r"ToFactory\.audit = Factory\(Audit\)"):

            class ToFactory(RunsUnit):
                audit = Factory(Audit)  # type: ignore[assignment]

    def test_bases_creating_unrelated_classes_need_a_join(self) -> None:
        class Base(Unit):
            run: Factory[Run] = Factory(Run)

        class Logged(Base):
            run: Factory[Run] = Factory(LoggedRun)

        class Timed(Base):
            run: Factory[Run] = Factory(TimedRun)

        with self.assertRaisesRegex(TypeError, r"Both\.run = Factory\(LoggedRun\)"):

            class Both(Logged, Timed):
                pass

        class Joined(Logged, Timed):
            run = Factory(LoggedRun)  # the choice told

        self.assertIs(Joined.run.cls, LoggedRun)

    def test_a_component_or_a_unit_takes_a_slot(self) -> None:
        for cls in (Server, RunsUnit):
            with self.subTest(cls.__name__):
                told = rf"\({cls.__name__}\): a component or a unit has a Slot"
                with self.assertRaisesRegex(TypeError, f"^Factory{told}"):
                    Factory(cls)
                with self.assertRaisesRegex(TypeError, f"^Factories{told}"):
                    Factories[Entity](Run, cls)


class BoundRun[RunType: Run](BoundFactory[RunType]):
    """A bound class of its own: what it tells before creating an entity."""

    def describe(self) -> str:
        return f"{self.cls.__qualname__} at {self.full_name}"


class LoggedBoundRun[RunType: Run](BoundRun[RunType]):
    pass


class BoundRunsProject(Project):
    run = Factory(Run, BoundRun)


class BoundClassTestCase(unittest.TestCase):
    def test_the_instance_is_of_the_bound_class(self) -> None:
        p = BoundRunsProject()
        create = p.run
        t.assert_type(create, BoundRun[Run])
        self.assertEqual(create.describe(), "Run at run")
        self.assertIsInstance(create(), Run)
        self.assertEqual(repr(BoundRunsProject.run), "Factory(Run, BoundRun)")

    def test_a_subclass_keeps_the_bound_class_or_extends_it(self) -> None:
        class AppProject(BoundRunsProject):
            run = Factory(LoggedRun, LoggedBoundRun)

        p = AppProject()
        self.assertIsInstance(p.run, LoggedBoundRun)
        self.assertIsInstance(p.run(), LoggedRun)
        with self.assertRaisesRegex(TypeError, r"Plain\.run = Factory\(Run\) does"):

            class Plain(BoundRunsProject):
                run = Factory(Run)  # type: ignore[assignment]

    def test_a_bound_class_of_one_base_is_not_lost_to_another(self) -> None:
        class Base(Project):
            run: Factory[Run, BoundFactory[Run]] = Factory(Run)

        class Plain(Base):
            run: Factory[Run, BoundFactory[Run]] = Factory(Run)

        class Bound(Base):
            run: Factory[Run, BoundFactory[Run]] = Factory(Run, BoundRun)

        with self.assertRaisesRegex(
            TypeError, r"Lost\.run = Factory\(Run\) .* Factory\(Run, BoundRun\)"
        ):

            class Lost(Plain, Bound):
                pass

    def test_a_bound_class_extends_bound_factory(self) -> None:
        for bound in (lambda factory, owner: owner, Run):
            with (
                self.subTest(bound=bound),
                self.assertRaisesRegex(TypeError, "a bound class extends BoundFactory"),
            ):
                Factory(Run, t.cast(t.Any, bound))

    def test_a_bound_factory_is_one_of_a_base_of_its_class_for_mypy(self) -> None:
        create: BoundFactory[Entity] = RunsProject().run
        self.assertIs(create.cls, Run)


class FactoriesTestCase(unittest.TestCase):
    def test_on_the_class_it_is_the_factories_telling_a_class_once(self) -> None:
        factories = RunsUnit.group
        t.assert_type(factories, Factories[Entity])
        self.assertEqual(factories.classes, (Run, Audit))
        self.assertEqual(repr(factories), "Factories(Run, Audit)")

    def test_every_call_creates_an_entity_of_each_class_in_order(self) -> None:
        p = RunsProject()
        create = p.runs.group
        t.assert_type(create, BoundFactories[Entity])
        self.assertEqual(create.classes, (Run, Audit))
        self.assertEqual(repr(create), "BoundFactories(Run, Audit)")
        first, second = create(), p.runs.group()
        self.assertEqual([type(entity) for entity in first], [Run, Audit])
        self.assertEqual({entity.project for entity in first}, {p})
        self.assertEqual(len({*first, *second}), 4)

    def test_a_group_is_not_walked(self) -> None:
        p = RunsProject()
        p.runs.group()
        self.assertEqual(
            [path for path, _ in RunsProject.slots_walk()],
            ["runs", "runs.run", "runs.audit", "run"],
        )
        self.assertEqual(list(p.slots_walk_entities()), [p.runs])

    def test_a_subclass_declares_it_again_with_any_classes(self) -> None:
        class AppRuns(RunsUnit):
            group = Factories[Entity](
                *(cls for cls in RunsUnit.group.classes if cls is not Audit),
                LoggedRun,
            )

        class AppProject(RunsProject):
            runs = Slot(AppRuns)

        p = AppProject()
        self.assertEqual([type(entity) for entity in p.runs.group()], [Run, LoggedRun])

    def test_a_group_and_a_factory_do_not_replace_each_other(self) -> None:
        with self.assertRaisesRegex(TypeError, r"ToFactory\.group = Factory\(Run\)"):

            class ToFactory(RunsUnit):
                group = Factory(Run)  # type: ignore[assignment]

        with self.assertRaisesRegex(TypeError, r"ToGroup\.run = Factories\(Run\)"):

            class ToGroup(RunsUnit):
                run = Factories[Run](Run)  # type: ignore[assignment]

    def test_a_group_of_one_base_is_not_lost_to_another(self) -> None:
        class TimedRuns(RunsUnit):
            group = Factories[Entity](*RunsUnit.group.classes, TimedRun)

        class LoggedRuns(RunsUnit):
            group = Factories[Entity](*RunsUnit.group.classes, LoggedRun)

        with self.assertRaisesRegex(
            TypeError,
            r"Both\.group = Factories\(Run, Audit, TimedRun\) does not extend .*"
            r"LoggedRuns\.group = Factories\(Run, Audit, LoggedRun\): declare .*"
            r"Both\.group with a slot joining those of all bases$",
        ):

            class Both(TimedRuns, LoggedRuns):
                pass

        class Joined(TimedRuns, LoggedRuns):
            group = Factories[Entity](
                *TimedRuns.group.classes, *LoggedRuns.group.classes
            )

        self.assertEqual(Joined.group.classes, (Run, Audit, TimedRun, LoggedRun))

    def test_a_group_holding_those_of_the_other_bases_joins_them(self) -> None:
        class Plain(RunsUnit):
            pass

        class LoggedRuns(RunsUnit):  # a subclass stands for its base
            group = Factories[Entity](LoggedRun, Audit)

        class Kept(LoggedRuns, Plain):
            pass

        self.assertEqual(Kept.group.classes, (LoggedRun, Audit))

        class Dropping(RunsUnit):
            group = Factories[Entity](Run)

        with self.assertRaisesRegex(TypeError, r"Lost\.group = Factories\(Run\) does"):

            class Lost(Dropping, Plain):
                pass
