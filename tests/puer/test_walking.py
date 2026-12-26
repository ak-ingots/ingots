import typing as t
import unittest
from collections.abc import Iterator

from ingots.puer import Entity, Unit, create_entity
from ingots.puer.slots import BaseClassSlot

from .fixtures import AppCommon, AppEntity, AppProject, AppUnit, Pkg1Entity, Pkg2Unit


class WalkSlotsTestCase(unittest.TestCase):
    def test_the_slots_are_iterated_as_declared_all_or_of_a_kind(self) -> None:
        self.assertEqual(
            [(name, slot.cls) for name, slot in AppProject.slots_iter()],
            [("common", AppCommon), ("pkg2_unit", Pkg2Unit), ("pkg1_unit", AppUnit)],
        )
        units = AppProject.slots_iter(Unit)
        t.assert_type(units, Iterator[tuple[str, BaseClassSlot[Unit]]])
        self.assertEqual([name for name, _ in units], ["pkg2_unit", "pkg1_unit"])
        self.assertEqual(list(AppProject.slots_iter(AppEntity)), [])

    def test_the_slots_are_walked_with_their_paths(self) -> None:
        self.assertEqual(
            [path for path, _ in AppProject.slots_walk()],
            [
                "common",
                "pkg2_unit",
                "pkg1_unit",
                "pkg1_unit.sub_unit",
                "pkg1_unit.sub_unit.entity",
            ],
        )
        self.assertEqual(
            [(path, slot.cls) for path, slot in AppProject.slots_walk(Pkg1Entity)],
            [("pkg1_unit.sub_unit.entity", AppEntity)],
        )


class WalkEntitiesTestCase(unittest.TestCase):
    def test_an_entity_is_found_by_its_path(self) -> None:
        p = AppProject()
        entity = p.slots_find_entity("pkg1_unit.sub_unit.entity", Pkg1Entity)
        t.assert_type(entity, Pkg1Entity)
        self.assertIs(entity, p.pkg1_unit.sub_unit.entity)
        self.assertIs(p.slots_find_entity("common"), p.common)

    def test_the_path_of_an_entity_is_found(self) -> None:
        p = AppProject()
        p.pkg2_unit  # another unit created, looked into first
        entity = p.pkg1_unit.sub_unit.entity
        self.assertEqual(p.slots_find_path(entity), "pkg1_unit.sub_unit.entity")
        self.assertEqual(p.slots_find_path(p.pkg1_unit), "pkg1_unit")
        with self.assertRaisesRegex(LookupError, "^no slot of .* holds "):
            p.slots_find_path(create_entity(AppEntity, p))

    def test_a_wrong_path_creates_nothing(self) -> None:
        p = AppProject()
        for path, kind in [
            ("pkg1_unit.missing", Entity),
            ("pkg1_unit.sub_unit", Pkg1Entity),
            ("", Entity),
        ]:
            with (
                self.subTest(path),
                self.assertRaisesRegex(
                    LookupError, f"^no slot of {kind.__qualname__} at {path!r}$"
                ),
            ):
                p.slots_find_entity(path, kind)
        self.assertEqual(list(p.slots_walk_entities()), [])

    def test_the_created_entities_are_walked(self) -> None:
        p = AppProject()
        self.assertEqual(list(p.slots_walk_entities()), [])
        entity = p.pkg1_unit.sub_unit.entity
        self.assertEqual(
            list(p.slots_walk_entities()),
            [p.pkg1_unit, p.pkg1_unit.sub_unit, entity],
        )
        self.assertEqual(
            list(p.slots_walk_entities(Unit)), [p.pkg1_unit, p.pkg1_unit.sub_unit]
        )
