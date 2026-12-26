import enum
import typing as t

from ingots.defaults.operations import (
    PERMISSION_BITS,
    BoundPermissions,
    PermissionFlags,
    Permissions,
)
from ingots.puer import Slot

from .operations_fixtures import PAY, READ, REFUND, ShopProject, ShopUnit, StockUnit
from tests import TestCase


class PermissionFlagsTestCase(TestCase):
    def test_a_flag_is_given_its_bit(self) -> None:
        with self.assertRaisesRegex(TypeError, "ADD = auto"):

            class Auto(PermissionFlags):
                ADD = enum.auto()

    def test_a_flag_is_one_bit_of_the_domain(self) -> None:
        for mask in (0, 3, 1 << PERMISSION_BITS):
            with (
                self.subTest(mask),
                self.assertRaisesRegex(
                    ValueError, rf"Wrong\.FLAG: {mask:#x} is not one of 31 bits"
                ),
            ):

                class Wrong(PermissionFlags):
                    FLAG = mask

    def test_two_flags_of_one_bit_are_refused(self) -> None:
        with self.assertRaisesRegex(ValueError, r"Same\.REFUND: 0x1 is the bit of PAY"):

            class Same(PermissionFlags):
                PAY = 1 << 0
                REFUND = 1 << 0

    def test_a_bit_unknown_to_the_flags_is_kept(self) -> None:
        self.assertEqual(ShopUnit.Flags(1 << 5 | 1), 33)


class PermissionsSlotTestCase(TestCase):
    def test_the_slot_binds_the_flags_of_its_unit(self) -> None:
        self.assertIs(ShopUnit.permissions.flags, ShopUnit.Flags)
        project = ShopProject()
        permissions = project.shop.permissions
        t.assert_type(permissions, BoundPermissions[ShopUnit.Flags])
        self.assertIs(permissions.flags, ShopUnit.Flags)
        self.assertEqual(permissions.domain, "shop")
        self.assertIs(project.shop.permissions, permissions)  # once a unit
        self.assertEqual(repr(permissions), "BoundPermissions(ShopUnit.Flags, 'shop')")

    def test_the_domain_is_the_full_name_of_the_unit(self) -> None:
        class OutletProject(ShopProject):
            outlet = Slot(StockUnit)  # the stock placed twice

        project = OutletProject()
        flags = StockUnit.Flags
        self.assertEqual(
            project.shop.stock.permissions(flags.READ), Permissions({"shop.stock": 1})
        )
        self.assertEqual(
            project.outlet.permissions(flags.READ), Permissions({"outlet": 1})
        )

    def test_the_unit_builds_the_mask_of_several_flags(self) -> None:
        project = ShopProject()
        flags = ShopUnit.Flags
        self.assertEqual(
            project.shop.permissions(flags.PAY, flags.REFUND), Permissions({"shop": 3})
        )
        self.assertEqual(project.shop.permissions(), Permissions())


class PermissionsTestCase(TestCase):
    def test_they_merge_masks_by_domain(self) -> None:
        permissions = Permissions(PAY, {"shop.stock": 1, "empty": 0}, REFUND)
        self.assertEqual(dict(permissions), {"shop": 3, "shop.stock": 1})
        self.assertEqual(PAY | REFUND | {"shop.stock": 1}, permissions)
        self.assertEqual(repr(permissions), "Permissions({'shop': 3, 'shop.stock': 1})")

    def test_a_mask_fits_the_bits(self) -> None:
        for mask in (-1, 1 << PERMISSION_BITS):
            with self.subTest(mask), self.assertRaisesRegex(ValueError, "shop: "):
                Permissions({"shop": mask})

    def test_taking_out_gives_no_flag(self) -> None:
        both = PAY | REFUND | READ
        self.assertEqual(both - REFUND, PAY | READ)
        self.assertEqual(both - both, Permissions())
        self.assertEqual(PAY - REFUND, PAY)
        self.assertEqual(PAY - READ, PAY)

    def test_they_cover_others_by_every_flag_of_every_domain(self) -> None:
        both = PAY | REFUND
        self.assertTrue(both.has(PAY))
        self.assertTrue(both.has(Permissions()))
        self.assertFalse(PAY.has(both))
        self.assertFalse(both.has(READ))
        self.assertFalse(both.has(PAY | READ))

    def test_equal_permissions_hash_alike(self) -> None:
        self.assertEqual(
            hash(Permissions({"shop": 3, "shop.stock": 1})),
            hash(Permissions({"shop.stock": 1, "shop": 3})),
        )
