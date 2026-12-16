"""helpdesk.invoice_hierarchy(): the Konnect -> Primary invoice chain for the "View Invoice
Hierarchy" button on the Helpdesk sidebar (client ask, 16-Dec-2026 - FRD's Warranty Ticket
screen). Needs a real site (FX Vehicle Registry lookup), so IntegrationTestCase like
test_vehicle_summary.py - not a pure FORM_SCRIPT string check like test_helpdesk_screens.py.

    bench --site <site> run-tests --module sas_forcex_fleeto.forcex_fleeto.tests.test_invoice_hierarchy
"""

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import formatdate

from sas_forcex_fleeto.forcex_fleeto.integrations import helpdesk

MODEL = "FX Invoice Hierarchy Test Model"


def ensure_model(name):
    if not frappe.db.exists("FX Vehicle Model", name):
        frappe.get_doc({"doctype": "FX Vehicle Model", "model_name": name}).insert(ignore_permissions=True)
    return name


class TestInvoiceHierarchy(IntegrationTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        ensure_model(MODEL)

    def test_known_chassis_returns_ordered_chain_skipping_blank_levels(self):
        # Showroom (Customer Invoice) and C&F deliberately left blank - the client asked for
        # blank levels to be skipped, not shown as empty rows.
        v = frappe.get_doc({
            "doctype": "FX Vehicle Registry",
            "chassis_no": "INVHIERTEST0001",
            "model": MODEL,
            "customer_name": "Invoice Hierarchy Test Customer",
            "konnect_invoice_no": "KON-001",
            "konnect_invoice_date": "2026-01-10",
            "dist_invoice_no": "DIST-001",
            "dist_invoice_date": "2026-01-12",
            "primary_invoice_no": "PRIM-001",
            "primary_invoice_date": "2026-01-05",
        })
        v.insert(ignore_permissions=True)
        self.addCleanup(lambda: frappe.delete_doc("FX Vehicle Registry", v.name, force=True, ignore_permissions=True))

        chain = helpdesk.invoice_hierarchy("invhiertest 0001")  # loosely typed, like a person would type it

        self.assertEqual(
            [row["label"] for row in chain],
            ["Konnect Invoice", "Distributor Invoice", "Primary Invoice"],
        )
        konnect = chain[0]
        self.assertEqual(konnect["invoice_no"], "KON-001")
        self.assertEqual(konnect["invoice_date"], formatdate("2026-01-10"))

    def test_unknown_chassis_returns_empty_list(self):
        self.assertEqual(helpdesk.invoice_hierarchy("NOSUCHCHASSIS99"), [])

    def test_blank_chassis_returns_empty_list(self):
        self.assertEqual(helpdesk.invoice_hierarchy(""), [])
