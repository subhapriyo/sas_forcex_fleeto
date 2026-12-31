"""Client ask, 31-Dec-2026: the Job Card prints like the paper Service Job Card, and its travel rows
carry into the Job Expense instead of being typed twice."""

import frappe
from frappe.tests import IntegrationTestCase

IGNORE_TEST_RECORD_DEPENDENCIES = []


def card_with_trip():
    card = frappe.get_doc({
        "doctype": "FX Job Card", "ticket_no": "990002", "arrival_address": "Garia Test Yard",
        "arrival_time": "2026-12-31 10:00:00", "work_done": "Replaced the charger", "note": "Check again in a week",
        "expenses": [{"from_place": "Garia", "to_place": "Sonarpur", "mode": "Bike", "km": 12,
                      "travel_exp": 60, "food_bev": 40}],
    })
    card.insert(ignore_permissions=True, ignore_mandatory=True, ignore_links=True)
    return card


class TestJobCardPrint(IntegrationTestCase):
    def test_the_card_has_what_the_paper_form_adds(self):
        meta = frappe.get_meta("FX Job Card", cached=False)
        self.assertEqual(meta.get_field("customer_voice").read_only, 1)
        self.assertEqual(meta.get_field("note").fieldtype, "Small Text")
        manager = meta.get_field("manager_signature")
        # the manager signs after the engineer has submitted
        self.assertEqual((manager.fieldtype, manager.allow_on_submit), ("Signature", 1))
        self.assertEqual(meta.default_print_format, "FX Service Job Card")

    def test_the_printout_follows_the_paper_form(self):
        card = card_with_trip()
        card.db_set({"customer_voice": "Range dropped", "chassis_no": "CH-PRINT-1", "model_name": "FX Cargo",
                     "operating_voltage": "48 V", "business_partner": "Test Dealer"})
        html = frappe.get_print("FX Job Card", card.name, "FX Service Job Card")
        for text in ("SERVICE JOB CARD", "Konnect Ticket Number", "990002", "Place of Service", "Garia Test Yard",
                     "Business Partner Name", "Test Dealer", "CH-PRINT-1", "FX Cargo", "48 V", "Range dropped",
                     "Replaced the charger", "Check again in a week", "Sonarpur", "Service Manager Signature"):
            self.assertIn(text, html)
