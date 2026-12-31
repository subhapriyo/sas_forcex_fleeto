"""Annex 1 / 1A on the Vehicle Registry: model BOM, Aadhaar, invoice chain, masters (DB test)."""

import frappe
from frappe.tests import IntegrationTestCase

from sas_forcex_fleeto.forcex_fleeto import vehicle_masters
from sas_forcex_fleeto.forcex_fleeto.services.constants import ComponentType as C

MODEL = "FX Test Model"
PRODUCT = "FX Test Model LED 60V-32AH-1210-MBK"


def customer(name, group, **kw):
    existing = frappe.db.get_value("Customer", {"customer_name": name})
    if existing:
        return existing
    territory = frappe.get_all("Territory", filters={"is_group": 0}, pluck="name", limit=1)[0]
    return frappe.get_doc({"doctype": "Customer", "customer_name": name, "customer_group": group,
                           "territory": territory, **kw}).insert().name


class TestVehicleRegistryAnnex1(IntegrationTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if not frappe.db.exists("Customer Group", "Distributor"):
            raise cls.skipTest(cls, "Party customer groups not set up (run migrate)")
        if not frappe.db.exists("FX Vehicle Model", MODEL):
            frappe.get_doc({"doctype": "FX Vehicle Model", "model_name": MODEL, "bom": [
                {"component_type": C.CHASSIS, "description": "Chassis", "qty": 1, "warranty_months": 36},
                {"component_type": C.LEAD_ACID_BATTERY, "description": "Battery1", "qty": 1, "warranty_months": 12},
                {"component_type": C.OTHER, "description": "Front Visor", "qty": 1},
            ]}).insert()
        # FX Vehicle Product is keyed by Product Code now (Annex 3 SKU import, 25-Dec-2026), not by
        # this description, so ensure_product's return value (the actual code) is what the Link
        # field needs - PRODUCT itself is never a valid FX Vehicle Product name any more.
        cls.product_code = vehicle_masters.ensure_product(PRODUCT, MODEL)

    def vehicle(self, chassis, **kw):
        frappe.db.delete("FX Vehicle Registry", {"chassis_no": chassis})
        return frappe.get_doc({"doctype": "FX Vehicle Registry", "chassis_no": chassis, "model": MODEL,
                               "product_name": self.product_code, "customer_name": "Test Rider",
                               "invoice_date": "2026-11-01", **kw}).insert()

    def test_model_bom_fills_the_components(self):
        v = self.vehicle("FXTESTBOM0001", components=[{"component_type": C.CHASSIS, "serial_no": "FXTESTBOM0001"}])
        rows = {(r.component_type, r.description): r for r in v.components}
        self.assertEqual(len(v.components), 3)
        chassis = rows[(C.CHASSIS, "Chassis")]
        self.assertEqual(chassis.serial_no, "FXTESTBOM0001")          # Konnect's row was filled in, not doubled
        self.assertEqual(str(chassis.warranty_end), "2029-10-31")      # 36 months from the invoice date
        self.assertFalse(rows[(C.OTHER, "Front Visor")].serial_no)    # serial to be filled in later

    def test_product_fills_volt_ah_and_colour(self):
        v = self.vehicle("FXTESTBOM0002")
        # "Lead Acid" is the Annex 3 SKU chemistry value Konnect's LED code now maps to - distinct
        # from ComponentType.LEAD_ACID_BATTERY ("Lead-Acid Battery"), which classifies parts/claims.
        self.assertEqual((v.volt, v.ah, v.colour, v.battery_chemistry), (60, 32, "MBK", "Lead Acid"))

    def test_only_the_last_four_aadhaar_digits_are_kept(self):
        v = self.vehicle("FXTESTBOM0003", aadhaar_last4="1234 5678 9012")
        self.assertEqual(v.aadhaar_last4, "9012")

    def test_beneficiary_distributor_comes_from_the_bill_to_party(self):
        dist = customer("FX Test Distributor", "Distributor", fx_konnect_party_code="FXT-DST-1")
        btp = customer("FX Test BTP", "Dealer", fx_konnect_party_code="FXT-BTP-1", fx_distributor=dist)
        v = self.vehicle("FXTESTBOM0004", btp=btp)
        self.assertEqual((v.btp_code, v.bd, v.bd_code), ("FXT-BTP-1", dist, "FXT-DST-1"))

    def test_unknown_product_creates_its_master(self):
        name = vehicle_masters.ensure_product("FX Test Model LI 72V-46AH-1010-MCR", MODEL)
        p = frappe.get_doc("FX Vehicle Product", name)
        self.assertEqual((p.model, p.volt, p.ah, p.colour, p.battery_chemistry),
                         (MODEL, 72, 46, "MCR", "Lithium Ferro Phosphate"))

    def test_ensure_product_matches_existing_by_description(self):
        # Same description as setUpClass's PRODUCT -> same code back, no second record created.
        before = frappe.db.count("FX Vehicle Product")
        again = vehicle_masters.ensure_product(PRODUCT, MODEL)
        self.assertEqual(again, self.product_code)
        self.assertEqual(frappe.db.count("FX Vehicle Product"), before)

    def test_konnect_reimport_fills_the_empty_bom_slot(self):
        # A BOM line waiting for its serial ("Battery1") takes the battery Konnect sends; no second row.
        from sas_forcex_fleeto.forcex_fleeto.api import konnect
        from sas_forcex_fleeto.forcex_fleeto.services.konnect_parser import Component, ParsedRow

        self.vehicle("FXTESTBOM0005")
        row = ParsedRow(row_no=1, chassis_no="FXTESTBOM0005", model=MODEL, product_name=PRODUCT,
                        customer_name="Test Rider",
                        components=[Component(C.LEAD_ACID_BATTERY, "BAT-0005-A", "Battery 1")])
        konnect._upsert(row)
        reg = frappe.get_doc("FX Vehicle Registry", "FXTESTBOM0005")
        self.assertEqual(reg.product_name, self.product_code)  # Link set to the code, not the description
        batteries = [c for c in reg.components if c.component_type == C.LEAD_ACID_BATTERY]
        self.assertEqual([(b.description, b.serial_no) for b in batteries], [("Battery1", "BAT-0005-A")])



class TestChassisNoOnComponents(IntegrationTestCase):
    """Client ask, 31-Dec-2026: the Chassis No is typed once; saving puts it in the Serial No of
    the vehicle's Chassis component."""

    def vehicle(self, chassis, **values):
        v = frappe.get_doc({"doctype": "FX Vehicle Registry", "chassis_no": chassis, **values})
        v.insert(ignore_permissions=True, ignore_mandatory=True)
        self.addCleanup(lambda: frappe.delete_doc("FX Vehicle Registry", v.name, force=True, ignore_permissions=True))
        return v

    def chassis_rows(self, v):
        return [(r.serial_no, r.status) for r in v.components if r.component_type == C.CHASSIS]

    def test_row_is_added_when_there_is_none(self):
        v = self.vehicle("CHTEST0001")
        self.assertEqual([s for s, _ in self.chassis_rows(v)], ["CHTEST0001"])

    def test_existing_row_is_filled_and_not_duplicated(self):
        v = self.vehicle("CHTEST0002", components=[{"component_type": C.CHASSIS}])
        v.save(ignore_permissions=True)
        self.assertEqual([s for s, _ in self.chassis_rows(v)], ["CHTEST0002"])

    def test_a_typo_in_the_row_is_corrected(self):
        v = self.vehicle("CHTEST0003")
        v.components[0].serial_no = "WRONG"
        v.save(ignore_permissions=True)
        self.assertEqual([s for s, _ in self.chassis_rows(v)], ["CHTEST0003"])

    def test_a_replaced_chassis_keeps_its_history(self):
        v = self.vehicle("CHTEST0004", components=[
            {"component_type": C.CHASSIS, "serial_no": "CHTEST0004", "status": "Replaced"},
            {"component_type": C.CHASSIS, "serial_no": "NEWFRAME", "status": "Active"}])
        v.save(ignore_permissions=True)
        self.assertEqual(self.chassis_rows(v), [("CHTEST0004", "Replaced"), ("NEWFRAME", "Active")])

    def test_the_automatic_row_does_not_block_a_model_change(self):
        from sas_forcex_fleeto.forcex_fleeto.doctype.fx_vehicle_registry.test_fx_vehicle_registry import (
            LEAD_MODEL, LITHIUM_MODEL, ensure_model)

        ensure_model(LEAD_MODEL, [(C.LEAD_ACID_BATTERY, "Lead pack"), (C.LEAD_CHARGER, "Lead charger")])
        ensure_model(LITHIUM_MODEL, [(C.LITHIUM_BATTERY, "Li pack"), (C.LITHIUM_CHARGER, "Li charger")])
        v = self.vehicle("CHTEST0005", model=LEAD_MODEL)
        v.model = LITHIUM_MODEL
        v.save(ignore_permissions=True)
        self.assertEqual([s for s, _ in self.chassis_rows(v)], ["CHTEST0005"])


class TestRenameChassisNo(IntegrationTestCase):
    """Client ask, 31-Dec-2026: a wrong Chassis No is corrected by renaming the vehicle, and
    everything that carries the number follows."""

    def vehicle(self, chassis, **values):
        v = frappe.get_doc({"doctype": "FX Vehicle Registry", "chassis_no": chassis, **values})
        v.insert(ignore_permissions=True, ignore_mandatory=True)
        return v

    def rename(self, old, new, **kw):
        return frappe.rename_doc("FX Vehicle Registry", old, new, rebuild_search=False, **kw)

    def test_the_new_number_reaches_the_vehicle_and_its_chassis_component(self):
        self.vehicle("RNOLD0001")
        self.rename("RNOLD0001", "RNNEW0001")
        v = frappe.get_doc("FX Vehicle Registry", "RNNEW0001")
        self.assertEqual(v.chassis_no, "RNNEW0001")
        self.assertEqual([r.serial_no for r in v.components if r.component_type == C.CHASSIS], ["RNNEW0001"])

    def test_tickets_and_their_claimed_chassis_follow(self):
        self.vehicle("RNOLD0002")
        linked = frappe.get_doc({"doctype": "HD Ticket", "name": 990001, "subject": "linked",
                                 "fx_vehicle": "RNOLD0002", "fx_chassis_no": "RNOLD0002"})
        linked.db_insert()
        typed = frappe.get_doc({"doctype": "HD Ticket", "name": 990002, "subject": "typed only",
                                "fx_chassis_no": "RNOLD0002"})
        typed.db_insert()
        part = frappe.get_doc({"doctype": "FX Claimed Part", "parent": linked.name, "parenttype": "HD Ticket",
                               "parentfield": "fx_claimed_parts", "component_type": C.CHASSIS,
                               "serial_no": "RNOLD0002"})
        part.db_insert()
        booking = frappe.get_doc({"doctype": "FX Technician Booking", "name": "RN-BOOKING-2",
                                  "serial_no": "RNOLD0002"})
        booking.db_insert()
        self.rename("RNOLD0002", "RNNEW0002")
        self.assertEqual(frappe.db.get_value("HD Ticket", linked.name, ["fx_vehicle", "fx_chassis_no"]),
                         ("RNNEW0002", "RNNEW0002"))
        self.assertEqual(frappe.db.get_value("HD Ticket", typed.name, "fx_chassis_no"), "RNNEW0002")
        self.assertEqual(frappe.db.get_value("FX Claimed Part", part.name, "serial_no"), "RNNEW0002")
        self.assertEqual(frappe.db.get_value("FX Technician Booking", booking.name, "serial_no"), "RNNEW0002")

    def test_a_number_another_vehicle_has_is_refused(self):
        self.vehicle("RNOLD0003")
        self.vehicle("RNTAKEN03")
        with self.assertRaises(frappe.ValidationError):
            self.rename("RNOLD0003", "rntaken 03")
        with self.assertRaises(frappe.ValidationError):
            self.rename("RNOLD0003", "RNTAKEN03", merge=True)
        self.assertTrue(frappe.db.exists("FX Vehicle Registry", "RNOLD0003"))

    def test_the_new_number_is_stored_the_way_tickets_look_it_up(self):
        self.vehicle("RNOLD0004")
        self.assertEqual(self.rename("RNOLD0004", " rn-new 0004 "), "RNNEW0004")

    def test_a_konnect_resync_of_the_old_row_does_not_bring_the_old_number_back(self):
        from sas_forcex_fleeto.forcex_fleeto.api import konnect
        from sas_forcex_fleeto.forcex_fleeto.services import konnect_parser

        def row():
            parsed = konnect_parser.ParsedRow(row_no=1, konnect_invoice_no="RN-INV-5", chassis_no="RNOLD0005",
                                              model="FX Rename Model", product_name="FX Rename LED 60V")
            parsed.components = [konnect_parser.Component(C.CHASSIS, "RNOLD0005", "Chassis")]
            return parsed

        konnect._upsert(row())
        self.rename("RNOLD0005", "RNNEW0005")
        self.assertFalse(konnect._upsert(row()))
        v = frappe.get_doc("FX Vehicle Registry", "RNNEW0005")
        self.assertEqual(v.chassis_no, "RNNEW0005")
        self.assertEqual([r.serial_no for r in v.components if r.component_type == C.CHASSIS], ["RNNEW0005"])
        self.assertFalse(frappe.db.exists("FX Vehicle Registry", "RNOLD0005"))
