"""Integration: calendar conflict prevention on a real database."""

import unittest

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, nowdate

# Frappe auto-builds _Test records for every DocType this one links to and COMMITS
# them before the tests start (frappe/tests/classes/integration_test_case.py). On a
# dev site that clashes with real masters (e.g. Fiscal Year), so we opt out and
# create only the few records each test needs.
IGNORE_TEST_RECORD_DEPENDENCIES = ["Employee", "HD Ticket"]

def day() -> str:
    """Tomorrow: bookings can no longer start in the past, and these tests are about overlaps, not dates."""
    return add_days(nowdate(), 1)


def site_company() -> str | None:
    """Employees need a Company. A fresh site may not have one yet."""
    return frappe.db.get_single_value("Global Defaults", "default_company") or next(
        iter(frappe.get_all("Company", pluck="name", limit=1)), None)


def technician(name="FX Test Tech"):
    emp = frappe.db.get_value("Employee", {"employee_name": name})
    if emp:
        return emp
    company = site_company()
    return frappe.get_doc({"doctype": "Employee", "first_name": name, "gender": "Male", "date_of_birth": "1990-01-01",
                           "date_of_joining": "2020-01-01", "company": company, "status": "Active"}).insert().name


def book(tech, start, end, status="Assigned"):
    return frappe.get_doc({"doctype": "FX Technician Booking", "technician": tech, "booking_date": day(),
                           "from_time": start, "to_time": end, "status": status, "notify": 0})


class TestBooking(IntegrationTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Site set-up gap, not a code bug: say so clearly instead of crashing.
        if not site_company():
            raise unittest.SkipTest("No Company on this site; create one (setup wizard) to run booking tests")

    # Frappe rolls back per test CLASS, not per test -> start each test clean.
    def setUp(self):
        frappe.db.delete("FX Technician Booking", {"technician": technician(), "booking_date": day()})

    def test_double_booking_rejected(self):
        tech = technician()
        book(tech, "09:00:00", "11:00:00").insert()
        with self.assertRaises(frappe.ValidationError):
            book(tech, "10:00:00", "12:00:00").insert()

    def test_adjacent_slot_allowed(self):
        tech = technician()
        book(tech, "09:00:00", "11:00:00").insert()
        book(tech, "11:00:00", "13:00:00").insert()

    def test_cancelled_booking_frees_slot(self):
        tech = technician()
        b = book(tech, "14:30:00", "16:30:00").insert()
        b.status = "Cancelled"
        b.save()
        book(tech, "14:30:00", "16:30:00").insert()

    def test_serial_no_is_padded_and_counts_up(self):
        tech = technician()
        first = book(tech, "09:00:00", "10:00:00").insert()
        second = book(tech, "10:00:00", "11:00:00").insert()
        self.assertRegex(first.serial_no, r"^\d{4,}$")
        self.assertEqual(int(second.serial_no), int(first.serial_no) + 1)

    def test_serial_no_is_the_list_title(self):
        self.assertEqual(frappe.get_meta("FX Technician Booking").title_field, "serial_no")

    def test_ticket_no_follows_the_ticket(self):
        ticket = frappe.db.get_value("HD Ticket", {}, "name")
        if not ticket:
            self.skipTest("No HD Ticket on this site")
        b = book(technician(), "12:00:00", "13:00:00", status="Blocked")
        b.ticket = ticket
        b.insert()
        self.assertEqual(b.ticket_no, ticket)


class TestTechnicianBoard(IntegrationTestCase):
    """api/technician_board: the board reads bookings; book_slot keeps the conflict guard."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if not site_company():
            raise unittest.SkipTest("No Company on this site; create one (setup wizard) to run booking tests")

    def setUp(self):
        from sas_forcex_fleeto.forcex_fleeto.api import technician_board as tb
        self.tb = tb
        # The test technician has no Designation, so list every active Employee.
        frappe.db.set_single_value("FX Service Settings", "technician_designations", "")
        frappe.clear_document_cache("FX Service Settings", "FX Service Settings")
        self.tech = technician()
        frappe.db.delete("FX Technician Booking", {"technician": self.tech, "booking_date": day()})

    def row(self, board):
        return next(r for r in board["rows"] if r["technician"] == self.tech)

    def test_board_marks_blocked_slot_busy_and_others_free(self):
        self.tb.book_slot(self.tech, day(), "09:00:00", "11:00:00", status="Blocked")
        cells = self.row(self.tb.get_board(day()))["cells"]
        self.assertFalse(cells[0]["free"])
        self.assertEqual(cells[0]["bookings"][0]["status"], "Blocked")
        self.assertTrue(all(c["free"] for c in cells[1:]))

    def test_book_slot_still_refuses_double_booking(self):
        self.tb.book_slot(self.tech, day(), "09:00:00", "11:00:00", status="Blocked")
        with self.assertRaises(frappe.ValidationError):
            self.tb.book_slot(self.tech, day(), "10:00:00", "12:00:00", status="Blocked")

    def test_job_booking_needs_a_ticket(self):
        with self.assertRaises(frappe.ValidationError):
            self.tb.book_slot(self.tech, day(), "14:30:00", "16:30:00", status="Assigned")
