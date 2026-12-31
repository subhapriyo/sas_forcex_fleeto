"""Client ask, 31-Dec-2026: travel is typed once, on the Job Card. Saving the card writes the Job
Expense, which is then only for looking at (and approving)."""

import frappe
from frappe.tests import IntegrationTestCase

from sas_forcex_fleeto.forcex_fleeto.services import expenses as ex

IGNORE_TEST_RECORD_DEPENDENCIES = []

TRIP = {"from_place": "Garia", "to_place": "Sonarpur", "mode": "Bike", "km": 12, "travel_exp": 60, "food_bev": 40}


def card_with(*trips):
    card = frappe.get_doc({"doctype": "FX Job Card", "arrival_address": "Garia Yard " * 30, "note": "Toll paid",
                           "expenses": [dict(t) for t in trips]})
    card.flags.ignore_mandatory = card.flags.ignore_links = True
    card.insert(ignore_permissions=True)
    return card


def resave(card):
    card.flags.ignore_mandatory = card.flags.ignore_links = True
    card.save(ignore_permissions=True)


def expense_of(card):
    name = frappe.db.get_value("FX Job Expense", {"job_card": card.name})
    return name and frappe.get_doc("FX Job Expense", name)


class TestExpenseFollowsTheCard(IntegrationTestCase):
    def test_saving_the_card_writes_the_expense(self):
        expense = expense_of(card_with(TRIP))
        self.assertEqual([(r.from_place, r.to_place, r.km) for r in expense.expenses], [("Garia", "Sonarpur", 12)])
        self.assertEqual((expense.grand_total, expense.note), (100, "Toll paid"))
        self.assertTrue(expense.place.startswith("Garia Yard"))

    def test_saving_again_updates_the_same_expense(self):
        card = card_with(TRIP)
        first = expense_of(card).name
        card.expenses[0].km = 20
        resave(card)
        self.assertEqual(frappe.db.count("FX Job Expense", {"job_card": card.name}), 1)
        self.assertEqual((expense_of(card).name, expense_of(card).total_km), (first, 20))

    def test_a_card_without_trips_writes_nothing(self):
        self.assertIsNone(expense_of(card_with()))

    def test_removing_every_trip_removes_the_unsent_expense(self):
        card = card_with(TRIP)
        card.set("expenses", [])
        resave(card)
        self.assertIsNone(expense_of(card))

    def test_trips_can_be_corrected_after_submit_until_sent_for_approval(self):
        card = card_with(TRIP)
        card.db_set("docstatus", 1)
        card.reload()
        card.expenses[0].km = 30
        card.append("expenses", dict(TRIP, km=5))
        resave(card)
        self.assertEqual(expense_of(card).total_km, 35)

        expense_of(card).db_set("workflow_state", ex.PENDING_SH)
        card.reload()
        card.expenses[0].km = 99
        with self.assertRaisesRegex(frappe.ValidationError, "sent for approval"):
            resave(card)

    def test_an_approved_expense_cannot_be_altered(self):
        card = card_with(TRIP)
        expense = expense_of(card)
        expense.db_set("docstatus", 1)
        expense.reload()
        expense.expenses[0].km = 500
        expense.flags.ignore_links = True
        with self.assertRaises(frappe.ValidationError):
            expense.save(ignore_permissions=True)

    def test_the_expense_screen_is_for_viewing(self):
        meta = frappe.get_meta("FX Job Expense", cached=False)
        for field in ("job_card", "expense_date", "place", "item_changed", "expenses", "note"):
            self.assertTrue(meta.get_field(field).read_only, field)
        creators = {p.role for p in meta.permissions if p.create}
        self.assertEqual(creators, {"System Manager"})
