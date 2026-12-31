"""Client ask, 31-Dec-2026: the Job Expense form shows one linked Job Card No and one linked
Service Engineer Name, and its Job Card picker says what each card is about."""

import json
import os
import shutil
import subprocess
import unittest

import frappe
from frappe.tests import IntegrationTestCase

IGNORE_TEST_RECORD_DEPENDENCIES = []

_JS = os.path.join(os.path.dirname(os.path.dirname(__file__)), "doctype", "fx_job_expense", "fx_job_expense.js")


class TestJobExpenseFields(IntegrationTestCase):
    def field(self, name):
        return frappe.get_meta("FX Job Expense", cached=False).get_field(name)

    def test_only_the_service_engineers_name_is_on_the_form(self):
        self.assertEqual((self.field("technician").hidden, self.field("technician").in_standard_filter), (1, 0))

    def test_there_is_one_job_card_no(self):
        link = self.field("job_card")
        self.assertEqual((link.label, link.in_list_view, link.in_standard_filter), ("Job Card No", 0, 0))
        # the plain copy stays for the list view and its filter
        self.assertEqual(self.field("job_card_no").in_list_view, 1)


class TestOneBookingAndTicket(IntegrationTestCase):
    def test_the_ticket_title_comes_read_only_from_the_booking(self):
        field = frappe.get_meta("FX Job Expense", cached=False).get_field("ticket_subject")
        self.assertEqual((field.label, field.fieldtype, field.read_only, field.fetch_from),
                         ("Ticket Title", "Small Text", 1, "booking.ticket_subject"))

    def test_a_card_without_a_copied_ticket_number_still_gives_one(self):
        frappe.get_doc({"doctype": "HD Ticket", "name": 990012, "subject": "Old card"}).db_insert()
        frappe.get_doc({"doctype": "FX Job Card", "name": "JEX-NO-TNO", "docstatus": 1,
                        "ticket": "990012"}).db_insert()
        expense = frappe.get_doc({"doctype": "FX Job Expense", "job_card": "JEX-NO-TNO"})
        expense.insert(ignore_permissions=True, ignore_mandatory=True)
        self.assertEqual(expense.ticket_no, "990012")


class TestJobCardPicker(IntegrationTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        frappe.get_doc({"doctype": "HD Ticket", "name": 990011,
                        "subject": "Picker test: battery drains"}).db_insert()
        frappe.get_doc({"doctype": "FX Job Card", "name": "JEX-PICK-CARD", "job_card_no": "9911",
                        "ticket": "990011", "ticket_no": "990011", "booking_no": "9912",
                        "technician_name": "Picker Engineer"}).db_insert()

    def search(self, txt):
        from sas_forcex_fleeto.forcex_fleeto.doctype.fx_job_expense.fx_job_expense import job_card_query

        return [tuple(r) for r in job_card_query("FX Job Card", txt, "name", 0, 20)]

    def test_a_row_reads_as_number_subject_then_ticket_booking_and_engineer(self):
        self.assertEqual(self.search("9911"), [(
            "JEX-PICK-CARD", "9911",
            "Picker test: battery drains\nTicket 990011, Booking 9912, Picker Engineer")])

    def test_cards_can_be_found_by_the_ticket_subject(self):
        self.assertIn("JEX-PICK-CARD", [r[0] for r in self.search("battery drains")])

    def test_an_older_card_without_the_copied_numbers_still_shows_them(self):
        # cards saved before Booking No and Ticket No were kept on the card hold only the links
        frappe.get_doc({"doctype": "FX Technician Booking", "name": "JEX-PICK-BKG", "serial_no": "9913"}).db_insert()
        frappe.get_doc({"doctype": "FX Job Card", "name": "JEX-PICK-OLD", "job_card_no": "9914",
                        "ticket": "990011", "booking": "JEX-PICK-BKG"}).db_insert()
        self.assertEqual(self.search("9914")[0][2],
                         "Picker test: battery drains\nTicket 990011, Booking 9913")

    def test_the_bookings_subject_is_used_when_the_ticket_is_gone(self):
        frappe.get_doc({"doctype": "FX Technician Booking", "name": "JEX-PICK-BKG2", "serial_no": "9915",
                        "ticket_subject": "Kept on the booking"}).db_insert()
        frappe.get_doc({"doctype": "FX Job Card", "name": "JEX-PICK-GONE", "job_card_no": "9916",
                        "ticket": "990099", "booking": "JEX-PICK-BKG2"}).db_insert()
        self.assertEqual(self.search("9916")[0][2], "Kept on the booking\nTicket 990099, Booking 9915")

    def test_a_picked_card_passes_frappes_link_check_and_brings_its_fields(self):
        # Frappe checks a picked value by running this same query, so it has to find the card by ID
        from frappe.client import validate_link_and_fetch

        got = validate_link_and_fetch(
            "FX Job Card", "JEX-PICK-CARD", ["job_card_no", "technician_name"],
            query="sas_forcex_fleeto.forcex_fleeto.doctype.fx_job_expense.fx_job_expense.job_card_query")
        self.assertEqual((got.get("name"), got.get("job_card_no"), got.get("technician_name")),
                         ("JEX-PICK-CARD", "9911", "Picker Engineer"))


_HARNESS = r"""
const fs = require("fs"), vm = require("vm");
let handlers, query; const toggled = {}, dfs = {};
const frappe = {
	ui: { form: { on: (dt, h) => { handlers = h; } } },
	meta: { get_docfield: (dt, f) => (dfs[f] = dfs[f] || {}) },
	utils: { escape_html: (s) => String(s), get_form_link: (dt, n) => `/desk/employee/${n}` },
};
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), vm.createContext({ frappe, __: (s) => s }));
const control = { merge_duplicates: (r) => r };
const frm = {
	doc: { ticket: "0005" }, set_value: (f, v) => (frm.doc[f] = v),
	doctype: "FX Job Expense", toggle_display: (f, show) => (toggled[f] = show), refresh_field: () => {},
	get_field: () => control, set_query: (f, q) => (query = [f, q().query.split(".").pop()]),
};
handlers.refresh(frm);
handlers.ticket_no(frm);
const rows = control.merge_duplicates([
	{ value: "abc123", label: "0004", description: "abc123, No charge\nTicket 15, Booking 7" },
	{ value: "create_new__link_option", label: "Create a new FX Job Card" },
]);
console.log(JSON.stringify({
	toggled, query, rows,
	engineer: dfs.technician_name.formatter("Asha", {}, {}, { technician: "HR-1" }),
	blank: dfs.technician_name.formatter("", {}, {}, {}),
	booking: dfs.booking_no.formatter("0008", {}, {}, { booking: "bkg1" }),
	ticket: dfs.ticket_no.formatter("0005", {}, {}, { ticket: "0005" }),
	filled: frm.doc.ticket_no,
}));
"""


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class TestJobExpenseFormScript(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        run = subprocess.run(["node", "-e", _HARNESS, _JS], capture_output=True, text=True, timeout=30)
        assert run.returncode == 0, run.stderr
        cls.out = json.loads(run.stdout)

    def test_only_one_box_each_for_job_card_booking_and_ticket(self):
        self.assertEqual(self.out["toggled"], {"job_card_no": False, "booking": False, "ticket": False})

    def test_booking_no_and_ticket_no_are_links(self):
        self.assertIn('href="/desk/employee/bkg1">0008</a>', self.out["booking"])  # stubbed link builder
        self.assertIn('href="/helpdesk/tickets/0005"', self.out["ticket"])
        self.assertEqual(self.out["filled"], "0005")

    def test_the_engineers_name_links_to_the_employee(self):
        self.assertIn('href="/desk/employee/HR-1"', self.out["engineer"])
        self.assertIn(">Asha</a>", self.out["engineer"])
        self.assertEqual(self.out["blank"], "")

    def test_the_picker_rows_leave_out_the_internal_id(self):
        self.assertEqual(self.out["query"], ["job_card", "job_card_query"])
        card, create = self.out["rows"]
        self.assertEqual(card["html"],
                         '<strong>0004, No charge</strong><br><span class="small">Ticket 15, Booking 7</span>')
        self.assertEqual((card["value"], card["description"]), ("abc123", ""))
        self.assertNotIn("html", create)
