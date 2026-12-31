"""Client ask, 31-Dec-2026: the Job Expense list reads like the Job Card list."""

import json

import frappe
from frappe.tests import IntegrationTestCase

from sas_forcex_fleeto.forcex_fleeto import install
from sas_forcex_fleeto.forcex_fleeto.patches import number_job_expenses

IGNORE_TEST_RECORD_DEPENDENCIES = []


def _card():
    card = frappe.get_doc({"doctype": "FX Job Card", "name": "JEX-TEST-CARD", "docstatus": 1,
                           "job_card_no": "9001", "ticket_no": "990010"})
    card.db_insert()
    return card


class TestJobExpenseNo(IntegrationTestCase):
    def test_new_expenses_are_numbered_one_after_another(self):
        card = _card().name
        numbers = []
        for _ in range(2):
            expense = frappe.get_doc({"doctype": "FX Job Expense", "job_card": card})
            expense.insert(ignore_permissions=True, ignore_mandatory=True)
            numbers.append(expense.job_expense_no)
        self.assertRegex(numbers[0], r"^\d{4}$")
        self.assertEqual(int(numbers[1]), int(numbers[0]) + 1)
        self.assertEqual(expense.ticket_no, "990010")

    def test_older_expenses_are_numbered_by_the_patch_in_the_order_made(self):
        card = _card().name
        for name, created in (("JEX-TEST-B", "2001-01-02"), ("JEX-TEST-A", "2001-01-01")):
            old = frappe.get_doc({"doctype": "FX Job Expense", "name": name, "job_card": card,
                                  "creation": created})
            old.db_insert()
        number_job_expenses.execute()
        first, ticket_no = frappe.db.get_value("FX Job Expense", "JEX-TEST-A", ["job_expense_no", "ticket_no"])
        second = frappe.db.get_value("FX Job Expense", "JEX-TEST-B", "job_expense_no")
        self.assertRegex(first, r"^\d{4}$")
        self.assertEqual(int(second), int(first) + 1)
        self.assertEqual(ticket_no, "990010")
        number_job_expenses.execute()  # running it again leaves the numbers alone
        self.assertEqual(frappe.db.get_value("FX Job Expense", "JEX-TEST-A", "job_expense_no"), first)

    def test_a_link_to_a_job_card_reads_as_its_number(self):
        self.assertEqual(frappe.get_meta("FX Job Card", cached=False).show_title_field_in_link, 1)

    def test_the_patch_fills_what_an_older_expense_takes_from_its_job_card(self):
        frappe.get_doc({"doctype": "FX Technician Booking", "name": "JEX-TEST-BKG", "serial_no": "9002",
                        "ticket_subject": "Old booking subject"}).db_insert()
        card = _card()
        card.db_set({"booking": "JEX-TEST-BKG", "ticket": "990010", "ticket_no": None})
        frappe.get_doc({"doctype": "FX Job Expense", "name": "JEX-TEST-OLD", "job_card": card.name,
                        "docstatus": 1}).db_insert()
        number_job_expenses.execute()
        self.assertEqual(
            frappe.db.get_value("FX Job Expense", "JEX-TEST-OLD",
                                ["job_card_no", "booking", "booking_no", "ticket_no"]),
            ("9001", "JEX-TEST-BKG", "9002", "990010"))
        self.assertEqual(frappe.db.get_value("FX Job Expense", "JEX-TEST-OLD", "ticket_subject"),
                         "Old booking subject")

    def test_list_columns_are_shipped_without_overwriting_a_users_choice(self):
        frappe.db.delete("List View Settings", {"name": "FX Job Expense"})
        install.ensure_list_views()
        settings = frappe.get_doc("List View Settings", "FX Job Expense")
        self.assertEqual([c["fieldname"] for c in json.loads(settings.fields)],
                         ["job_expense_no", "status_field", "job_card_no", "booking_no", "ticket_no",
                          "technician_name", "grand_total", "name"])
        settings.fields = "[]"
        settings.save(ignore_permissions=True)
        install.ensure_list_views()
        self.assertEqual(frappe.db.get_value("List View Settings", "FX Job Expense", "fields"), "[]")
