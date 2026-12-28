"""Annex 1 / 1A: product details, model BOM on the vehicle, Aadhaar last 4 digits (pure)."""

import unittest

from sas_forcex_fleeto.forcex_fleeto.services import vehicle_catalog as vc
from sas_forcex_fleeto.forcex_fleeto.services.constants import ComponentType as C


class TestParseProduct(unittest.TestCase):
    """Konnect product names carry the details Annex 1 wants as dropdowns."""

    def test_full_product_name(self):
        p = vc.parse_product("Magnum LED 60V-32AH-1210-MBK")
        self.assertEqual((p.volt, p.ah, p.chemistry, p.colour), (60, 32, "Lead Acid", "MBK"))

    def test_short_lithium_name(self):
        p = vc.parse_product("Aayan LI 60V")
        self.assertEqual((p.volt, p.ah, p.chemistry, p.colour), (60, None, "Lithium Ferro Phosphate", None))

    def test_case_and_spacing_do_not_matter(self):
        p = vc.parse_product("  wolf warrior led 72v-46ah-1010-mcr ")
        self.assertEqual((p.volt, p.ah, p.colour), (72, 46, "MCR"))

    def test_unknown_text_gives_nothing(self):
        p = vc.parse_product("Spare kit")
        self.assertEqual((p.volt, p.ah, p.chemistry, p.colour), (None, None, None, None))


def row(ctype, desc="", serial="", **kw):
    return {"component_type": ctype, "description": desc, "serial_no": serial, **kw}


BOM = (row(C.CHASSIS, "Chassis", warranty_months=36, qty=1), row(C.LEAD_ACID_BATTERY, "Battery1"),
       row(C.LEAD_ACID_BATTERY, "Battery2"), row(C.OTHER, "Front Visor", make="ABC"))


class TestResolveBomChemistry(unittest.TestCase):
    """The model's BOM is authored with lithium battery/charger lines (Annex 3 sheet is
    chemistry-neutral); resolve_bom_chemistry retypes them to match one vehicle's actual
    chemistry before merge_bom checks fit, so a lead-acid vehicle of a lithium-authored
    model is not refused for carrying a lead-acid battery and a lead charger."""

    LITHIUM_BOM = (row(C.CHASSIS, "Chassis"), row(C.LITHIUM_BATTERY, "Battery1"),
                   row(C.LITHIUM_BATTERY, "Battery2"), row(C.LITHIUM_CHARGER, "Charger"),
                   row(C.OTHER, "Front Visor"))

    def test_lead_acid_vehicle_gets_lead_types(self):
        out = vc.resolve_bom_chemistry(self.LITHIUM_BOM, "Lead Acid")
        types = [r["component_type"] for r in out]
        self.assertEqual(types, [C.CHASSIS, C.LEAD_ACID_BATTERY, C.LEAD_ACID_BATTERY, C.LEAD_CHARGER, C.OTHER])

    def test_lithium_ferro_phosphate_vehicle_is_unchanged(self):
        out = vc.resolve_bom_chemistry(self.LITHIUM_BOM, "Lithium Ferro Phosphate")
        self.assertEqual([r["component_type"] for r in out], [r["component_type"] for r in self.LITHIUM_BOM])

    def test_nickel_manganese_cobalt_vehicle_stays_lithium_typed(self):
        # NMC is a lithium-ion chemistry too, and there is no separate ComponentType for it.
        out = vc.resolve_bom_chemistry(self.LITHIUM_BOM, "Nickel Manganese Cobalt")
        self.assertEqual([r["component_type"] for r in out], [r["component_type"] for r in self.LITHIUM_BOM])

    def test_wtbt_vehicle_is_left_unresolved(self):
        out = vc.resolve_bom_chemistry(self.LITHIUM_BOM, "WTBT")
        self.assertEqual([r["component_type"] for r in out], [r["component_type"] for r in self.LITHIUM_BOM])

    def test_blank_chemistry_is_left_unresolved(self):
        out = vc.resolve_bom_chemistry(self.LITHIUM_BOM, None)
        self.assertEqual([r["component_type"] for r in out], [r["component_type"] for r in self.LITHIUM_BOM])

    def test_non_battery_lines_unaffected_by_resolution(self):
        out = vc.resolve_bom_chemistry(self.LITHIUM_BOM, "Lead Acid")
        self.assertEqual(out[0]["component_type"], C.CHASSIS)
        self.assertEqual(out[4]["component_type"], C.OTHER)

    def test_resolved_bom_then_merged_accepts_lead_acid_vehicle(self):
        bom = vc.resolve_bom_chemistry(self.LITHIUM_BOM, "Lead Acid")
        have = [row(C.LEAD_ACID_BATTERY, serial="DEMO-BAT-0101"), row(C.LEAD_ACID_BATTERY, serial="DEMO-BAT-0102"),
                row(C.LEAD_CHARGER, serial="DEMO-CHG-01")]
        merged = vc.merge_bom(have, bom)  # must not raise
        self.assertEqual({r["component_type"] for r in merged},
                          {C.CHASSIS, C.LEAD_ACID_BATTERY, C.LEAD_CHARGER, C.OTHER})

    def test_resolved_bom_still_refuses_mismatched_chemistry_serial(self):
        bom = vc.resolve_bom_chemistry(self.LITHIUM_BOM, "Lead Acid")
        have = [row(C.LITHIUM_BATTERY, serial="DEMO-BAT-0101")]  # lithium battery on a lead-acid vehicle
        with self.assertRaises(ValueError):
            vc.merge_bom(have, bom)

    def test_konnect_import_chemistry_wording_is_also_resolved(self):
        # konnect._upsert() writes battery_chemistry as the parser's ComponentType string
        # ("Lead-Acid Battery"), not FX Vehicle Product's wording ("Lead Acid") - both must work.
        out = vc.resolve_bom_chemistry(self.LITHIUM_BOM, C.LEAD_ACID_BATTERY)
        types = [r["component_type"] for r in out]
        self.assertEqual(types, [C.CHASSIS, C.LEAD_ACID_BATTERY, C.LEAD_ACID_BATTERY, C.LEAD_CHARGER, C.OTHER])

    def test_konnect_import_lithium_wording_is_unchanged(self):
        out = vc.resolve_bom_chemistry(self.LITHIUM_BOM, C.LITHIUM_BATTERY)
        self.assertEqual([r["component_type"] for r in out], [r["component_type"] for r in self.LITHIUM_BOM])

    GENERIC_BOM = (row(C.CHASSIS, "Chassis"), row(C.BATTERY_1, "Battery1"),
                  row(C.BATTERY_2, "Battery2"), row(C.CHARGER, "Charger"),
                  row(C.OTHER, "Front Visor"))

    def test_generic_bom_sheet_battery_names_are_also_retyped_for_lead_acid(self):
        # FX Model BOM Item's component_type Select offers "Battery 1".."Battery 6" and
        # "Charger" alongside the lithium-coded values - a model's BOM may be authored
        # with either vocabulary, so both must resolve the same way.
        out = vc.resolve_bom_chemistry(self.GENERIC_BOM, "Lead Acid")
        types = [r["component_type"] for r in out]
        self.assertEqual(types, [C.CHASSIS, C.LEAD_ACID_BATTERY, C.LEAD_ACID_BATTERY, C.LEAD_CHARGER, C.OTHER])

    def test_generic_bom_sheet_battery_names_resolve_to_lithium_types_too(self):
        out = vc.resolve_bom_chemistry(self.GENERIC_BOM, "Lithium Ferro Phosphate")
        types = [r["component_type"] for r in out]
        self.assertEqual(types, [C.CHASSIS, C.LITHIUM_BATTERY, C.LITHIUM_BATTERY, C.LITHIUM_CHARGER, C.OTHER])

    def test_lead_acid_cell_under_a_generic_bom_name_cannot_be_replaced(self):
        # End-to-end: once retyped, the MD "never replace lead-acid" directive actually
        # applies - this would previously pass silently because "Battery 1" routes through
        # the Factory lane, which allows Replace Unit.
        from sas_forcex_fleeto.forcex_fleeto.services import warranty_rules as wr
        out = vc.resolve_bom_chemistry(self.GENERIC_BOM, "Lead Acid")
        retyped = next(r for r in out if r["description"] == "Battery1")
        with self.assertRaises(wr.PolicyViolation):
            wr.validate_settlement(retyped["component_type"], "Irreparable", "Replace Unit")


class TestMergeBom(unittest.TestCase):
    """The model's BOM fills the vehicle's component list without duplicating what Konnect sent."""

    def test_empty_vehicle_gets_every_bom_line(self):
        out = vc.merge_bom([], list(BOM))
        self.assertEqual([r["description"] for r in out], ["Chassis", "Battery1", "Battery2", "Front Visor"])
        self.assertTrue(all(r["serial_no"] == "" for r in out))

    def test_konnect_rows_are_filled_in_not_duplicated(self):
        have = [row(C.CHASSIS, serial="MD9X1"), row(C.LEAD_ACID_BATTERY, serial="B-1")]
        out = vc.merge_bom(have, list(BOM))
        self.assertEqual(len(out), 4)
        chassis = next(r for r in out if r["component_type"] == C.CHASSIS)
        self.assertEqual((chassis["serial_no"], chassis["description"], chassis["warranty_months"]),
                         ("MD9X1", "Chassis", 36))
        self.assertEqual([r["serial_no"] for r in out if r["component_type"] == C.LEAD_ACID_BATTERY], ["B-1", ""])

    def test_running_twice_changes_nothing(self):
        once = vc.merge_bom([], list(BOM))
        self.assertEqual(vc.merge_bom(once, list(BOM)), once)

    def test_values_typed_on_the_vehicle_win(self):
        have = [row(C.OTHER, "Front Visor", make="XYZ")]
        out = vc.merge_bom(have, list(BOM))
        self.assertEqual(next(r for r in out if r["description"] == "Front Visor")["make"], "XYZ")

    def test_model_without_bom_keeps_fitted_parts(self):
        have = [row(C.LITHIUM_BATTERY, serial="12345678")]
        self.assertEqual(vc.merge_bom(have, []), have)

    # ---- F1 (audit, 15-Dec-2026): a model change must not leave the old model's parts behind. ----

    LITHIUM_BOM = (row(C.CHASSIS, "Chassis", warranty_months=36), row(C.LITHIUM_BATTERY, "Pack"),
                  row(C.LITHIUM_CHARGER, "Charger"))  # no lead-acid line at all: a different chemistry's model

    def test_model_change_drops_an_unserialised_part_the_new_bom_no_longer_has(self):
        """Demo vehicle 8 switched lead-acid -> lithium kept the old battery unserialised; it
        should quietly drop out now, since nobody can lose a part that was never on the vehicle."""
        have = [row(C.LEAD_ACID_BATTERY, "Old pack"), row(C.LEAD_CHARGER, "Old charger")]  # no serial_no
        out = vc.merge_bom(have, list(self.LITHIUM_BOM))
        self.assertEqual({r["component_type"] for r in out}, {C.CHASSIS, C.LITHIUM_BATTERY, C.LITHIUM_CHARGER})

    def test_model_change_refuses_to_silently_drop_a_fitted_part(self):
        """A serialised row is a part Konnect actually fitted; dropping it silently could lose
        warranty history, so the save is refused and a person has to decide instead."""
        have = [row(C.LEAD_ACID_BATTERY, "Old pack", serial="BATT-0042")]
        with self.assertRaises(ValueError):
            vc.merge_bom(have, list(self.LITHIUM_BOM))

    def test_a_part_type_still_in_the_bom_is_left_alone_even_if_unmatched(self):
        """Only a type that has left the BOM entirely is stale; an extra row of a type the BOM
        still lists (e.g. a second battery) is a vehicle-specific detail, not a leftover."""
        have = [row(C.LEAD_ACID_BATTERY, "Battery1"), row(C.LEAD_ACID_BATTERY, "Battery2"),
                row(C.LEAD_ACID_BATTERY, "Spare pack")]  # BOM only lists Battery1 and Battery2
        out = vc.merge_bom(have, list(BOM))
        self.assertIn("Spare pack", [r["description"] for r in out])


class TestAadhaar(unittest.TestCase):
    """Only the last 4 digits are kept (decided 9-Dec-2026)."""

    def test_full_number_keeps_last_four(self):
        self.assertEqual(vc.aadhaar_last4("1234 5678 9012"), "9012")

    def test_masked_input_and_four_digits(self):
        self.assertEqual(vc.aadhaar_last4("XXXX-XXXX-4321"), "4321")
        self.assertEqual(vc.aadhaar_last4("4321"), "4321")

    def test_blank_stays_blank(self):
        self.assertEqual(vc.aadhaar_last4(""), "")
        self.assertEqual(vc.aadhaar_last4(None), "")

    def test_too_few_digits_is_refused(self):
        with self.assertRaises(ValueError):
            vc.aadhaar_last4("12a")
