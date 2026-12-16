"""api.intake.lookup_vehicle: the Chassis No lookup also needs to return Colour, so the
Helpdesk ticket sidebar can auto-fill Model and Colour once a chassis resolves to a vehicle
(client-requested, 16-Dec-2026 - FRD's auto-populated Model/Color on the Warranty Ticket screen)."""

import frappe
from frappe.tests import IntegrationTestCase

from sas_forcex_fleeto.forcex_fleeto.api.intake import lookup_vehicle


MODEL = "FX Intake Test Model"


def ensure_model(name):
    if not frappe.db.exists("FX Vehicle Model", name):
        frappe.get_doc({"doctype": "FX Vehicle Model", "model_name": name}).insert(ignore_permissions=True)
    return name


class TestLookupVehicleColour(IntegrationTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        ensure_model(MODEL)

    def test_chassis_lookup_returns_colour(self):
        v = frappe.get_doc({"doctype": "FX Vehicle Registry", "chassis_no": "INTAKETEST0001",
                            "model": MODEL, "colour": "Metallic Sea Green", "customer_name": "Intake Test Customer"})
        v.insert(ignore_permissions=True)
        self.addCleanup(lambda: frappe.delete_doc("FX Vehicle Registry", v.name, force=True, ignore_permissions=True))

        hits = lookup_vehicle("Chassis No", "INTAKETEST0001")

        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]["model"], MODEL)
        self.assertEqual(hits[0]["colour"], "Metallic Sea Green")
