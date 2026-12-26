import typing as t
import unittest

from ingots.puer import Entity, Factory, Project, Slot

from .fixtures import (
    AppCommon,
    AppEntity,
    AppProject,
    AppSubUnit,
    AppUnit,
    Common,
    Pkg1Common,
    Pkg1Project,
    Pkg2Project,
)


class SlotTestCase(unittest.TestCase):
    def test_on_the_class_it_is_the_slot_telling_its_class(self) -> None:
        slot = AppProject.pkg1_unit
        t.assert_type(slot, Slot[AppUnit])
        self.assertIsInstance(slot, Slot)
        self.assertIs(slot.cls, AppUnit)
        with self.assertRaises(AttributeError):
            slot.cls = AppUnit  # type: ignore[misc]

    def test_an_entity_is_created_on_first_access_and_kept(self) -> None:
        p = AppProject()
        self.assertEqual(list(p.slots_walk_entities()), [])
        unit = p.pkg1_unit
        self.assertEqual(list(p.slots_walk_entities()), [unit])
        self.assertIs(p.pkg1_unit, unit)
        self.assertIs(unit.sub_unit.entity, p.pkg1_unit.sub_unit.entity)

    def test_projects_do_not_share_entities(self) -> None:
        a, b = AppProject(), AppProject()
        self.assertIsNot(a.pkg1_unit.sub_unit.entity, b.pkg1_unit.sub_unit.entity)
        self.assertIs(a.pkg1_unit.sub_unit.entity.project, a)
        self.assertIs(b.pkg1_unit.sub_unit.entity.project, b)

    def test_a_slot_cannot_be_assigned(self) -> None:
        p = AppProject()
        with self.assertRaisesRegex(AttributeError, "^pkg1_unit is a slot"):
            p.pkg1_unit = p.pkg1_unit  # type: ignore[assignment]

    def test_only_projects_and_units_own_slots(self) -> None:
        with self.assertRaisesRegex(
            TypeError, r"Plain\.child: slots belong to projects and units"
        ):

            class Plain(Entity):
                child = Slot(Common)


class CustomizationTestCase(unittest.TestCase):
    def test_the_customized_classes_are_used_at_depth(self) -> None:
        p = AppProject()
        t.assert_type(p.pkg1_unit, AppUnit)
        t.assert_type(p.pkg1_unit.sub_unit, AppSubUnit)
        t.assert_type(p.pkg1_unit.sub_unit.entity, AppEntity)
        t.assert_type(p.pkg1_unit.sub_unit.entity.project, AppProject)
        t.assert_type(p.common, AppCommon)
        self.assertIsInstance(p.pkg1_unit.sub_unit.entity, AppEntity)
        self.assertIsInstance(p.common, AppCommon)

    def test_a_customized_entity_extends_the_addon_and_sees_neighbours(self) -> None:
        p = AppProject()
        self.assertEqual(
            p.pkg1_unit.sub_unit.entity.method(), "pkg1(pkg1) + pkg2(pkg2)"
        )

    def test_an_addon_alone_uses_its_own_classes(self) -> None:
        p = Pkg1Project()
        self.assertIs(type(p.common), Pkg1Common)
        self.assertEqual(p.pkg1_unit.sub_unit.entity.method(), "pkg1(pkg1)")


class Notifier(Entity):
    """A kind, its classes siblings, held by a slot with a wider annotation."""


class MailNotifier(Notifier):
    pass


class QuietMailNotifier(MailNotifier):
    pass


class NoNotifier(Notifier):
    pass


class SmsNotifier(Notifier):
    pass


class SlotsCheckTestCase(unittest.TestCase):
    def test_bases_holding_unrelated_classes_need_a_join(self) -> None:
        with self.assertRaisesRegex(
            TypeError, r"Unjoined\.common = Slot\(Pkg1Common\)"
        ):

            class Unjoined(Pkg1Project, Pkg2Project):  # type: ignore[misc]
                pass

    def test_a_slot_declared_again_is_of_its_kind_its_class_for_mypy(self) -> None:
        class Other(Entity):
            pass

        class Unrelated(Pkg1Project):
            common = Slot(Other)  # type: ignore[assignment]

        self.assertIs(type(Unrelated().common), Other)

    def test_an_annotation_declares_a_wider_contract(self) -> None:
        class Base(Project):
            notifier: Slot[Notifier] = Slot(MailNotifier)

        class Silent(Base):
            notifier = Slot(NoNotifier)  # a sibling of the default

        self.assertIs(type(Base().notifier), MailNotifier)
        self.assertIs(type(Silent().notifier), NoNotifier)

    def test_siblings_of_a_contract_in_two_bases_need_a_join(self) -> None:
        class Base(Project):
            notifier: Slot[Notifier] = Slot(MailNotifier)

        # each keeps the contract: mypy takes both as Slot[Notifier], and the
        # order of the bases would pick one silently
        class Silent(Base):
            notifier: Slot[Notifier] = Slot(NoNotifier)

        class Texting(Base):
            notifier: Slot[Notifier] = Slot(SmsNotifier)

        with self.assertRaisesRegex(TypeError, r"Both\.notifier = Slot\(NoNotifier\)"):

            class Both(Silent, Texting):
                pass

        class Joined(Silent, Texting):
            notifier = Slot(NoNotifier)  # the choice told

        class Narrowed(Base):
            notifier = Slot(QuietMailNotifier)

        class Kept(Narrowed, Base):  # a narrowing first joins its base
            pass

        self.assertIs(type(Joined().notifier), NoNotifier)
        self.assertIs(type(Kept().notifier), QuietMailNotifier)

    def test_a_slot_cannot_be_replaced_by_a_slot_of_another_kind(self) -> None:
        with self.assertRaisesRegex(
            TypeError, r"Refactored\.common = Factory\(Pkg1Common\) does not extend"
        ):

            class Refactored(Pkg1Project):
                common = Factory(Pkg1Common)  # type: ignore[assignment]

    def test_a_slot_can_be_replaced_by_a_kind_extending_its_own(self) -> None:
        class Tagged[EntityType: Entity](Slot[EntityType]):
            pass

        class App(Pkg1Project):
            common = Tagged(Pkg1Common)

        self.assertIsInstance(App().common, Pkg1Common)

        with self.assertRaisesRegex(TypeError, r"Back\.common = Slot\(Pkg1Common\)"):

            class Back(App):
                common = Slot(Pkg1Common)

    def test_a_slot_cannot_be_replaced_by_something_else(self) -> None:
        with self.assertRaisesRegex(TypeError, r"Replaced\.common = None"):

            class Replaced(Pkg1Project):
                common = None  # type: ignore[assignment]

    def test_a_forgotten_super_still_checks_and_indexes(self) -> None:
        class Careless(Project):
            common = Slot(Pkg1Common)

            @t.override
            @classmethod
            def __init_subclass__(cls, **kwargs: t.Any) -> None:
                pass  # no super(): SlotsOwner does not see the subclasses

        class Child(Careless):
            pkg1_unit = Slot(AppUnit)

        self.assertEqual(
            [name for name, _ in Child.slots_iter()], ["common", "pkg1_unit"]
        )

        class Wrong(Careless):
            common = Factory(Pkg1Common)  # type: ignore[assignment]

        with self.assertRaisesRegex(TypeError, "Wrong.common = .* does not extend"):
            list(Wrong.slots_iter())
