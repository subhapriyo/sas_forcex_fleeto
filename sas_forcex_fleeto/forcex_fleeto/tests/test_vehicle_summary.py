"""helpdesk.vehicle_summary(): Model and Colour for the Helpdesk sidebar's Chassis No field
(client ask, 16-Dec-2026 - FRD's auto-populated Model/Color on the Warranty Ticket screen).
Needs a real site (FX Vehicle Registry lookup), so this is an IntegrationTestCase - unlike
test_helpdesk_screens.py's pure-function FORM_SCRIPT checks.

    bench --site <site> run-tests --module sas_forcex_fleeto.forcex_fleeto.tests.test_vehicle_summary
"""

import frappe
from frappe.tests import IntegrationTestCase

from sas_forcex_fleeto.forcex_fleeto.integrations import helpdesk

MODEL = "FX Vehicle Summary Test Model"


def ensure_model(name):
    if not frappe.db.exists("FX Vehicle Model", name):
        frappe.get_doc({"doctype": "FX Vehicle Model", "model_name": name}).insert(ignore_permissions=True)
    return name


class TestVehicleSummary(IntegrationTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        ensure_model(MODEL)

    def test_known_chassis_returns_model_and_colour(self):
        v = frappe.get_doc({"doctype": "FX Vehicle Registry", "chassis_no": "VSUMTEST0001",
                            "model": MODEL, "colour": "Candy Red", "customer_name": "Summary Test Customer"})
        v.insert(ignore_permissions=True)
        self.addCleanup(lambda: frappe.delete_doc("FX Vehicle Registry", v.name, force=True, ignore_permissions=True))

        out = helpdesk.vehicle_summary("vsum test 0001")  # loosely typed, like a person would type it

        self.assertEqual(out["model"], MODEL)
        self.assertEqual(out["colour"], "Candy Red")

    def test_unknown_chassis_returns_empty(self):
        self.assertEqual(helpdesk.vehicle_summary("NOSUCHCHASSIS99"), {})

    def test_blank_chassis_returns_empty(self):
        self.assertEqual(helpdesk.vehicle_summary(""), {})
