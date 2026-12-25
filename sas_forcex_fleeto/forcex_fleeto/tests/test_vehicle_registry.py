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

