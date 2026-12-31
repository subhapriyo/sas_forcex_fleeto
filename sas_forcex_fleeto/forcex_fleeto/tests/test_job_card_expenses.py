"""Client ask, 31-Dec-2026: the Job Card carries the travel expense grid of the paper Service
Job Card, under Parts."""

import frappe
from frappe.tests import IntegrationTestCase

IGNORE_TEST_RECORD_DEPENDENCIES = []


class TestJobCardExpenses(IntegrationTestCase):
    def test_the_expense_grid_sits_under_parts(self):
        meta = frappe.get_meta("FX Job Card", cached=False)
        names = [f.fieldname for f in meta.fields]
        at = names.index("parts")
        self.assertEqual(names[at + 1:at + 4], ["sec_expenses", "expenses", "sec_signatures"])
        field = meta.get_field("expenses")
        self.assertEqual((field.fieldtype, field.options), ("Table", "FX Expense Row"))
        # a card is often saved on arrival, before there is anything to claim
        self.assertEqual(field.reqd, 0)

    def test_a_card_keeps_the_rows_typed_on_it(self):
        card = frappe.get_doc({"doctype": "FX Job Card", "expenses": [
            {"from_place": "Garia", "to_place": "Sonarpur", "mode": "Bike", "km": 12, "travel_exp": 60}]})
        card.insert(ignore_permissions=True, ignore_mandatory=True, ignore_links=True)
        card.reload()
        self.assertEqual([(r.from_place, r.to_place, r.km) for r in card.expenses], [("Garia", "Sonarpur", 12)])
