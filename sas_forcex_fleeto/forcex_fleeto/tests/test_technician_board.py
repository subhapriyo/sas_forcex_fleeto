"""Technician Board calendar: Week / Month data and the engineer filter (DB test)."""

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, getdate, nowdate

from sas_forcex_fleeto.forcex_fleeto.api import technician_board as board


def _engineer(name):
    emp = frappe.db.get_value("Employee", {"employee_name": name})
    if emp:
        return emp
    company = frappe.db.get_single_value("Global Defaults", "default_company") or frappe.get_all(
        "Company", pluck="name", limit=1)[0]
    return frappe.get_doc({"doctype": "Employee", "first_name": name, "gender": "Male",
                           "date_of_birth": "1990-01-01", "date_of_joining": "2020-01-01",
                           "company": company, "status": "Active", "designation": "Service Engineer"}).insert().name


class TestBoardCalendar(IntegrationTestCase):
    def setUp(self):
        self.day = add_days(nowdate(), 2)
        self.a, self.b = _engineer("FX Board Engineer A"), _engineer("FX Board Engineer B")
        for tech in (self.a, self.b):
            frappe.db.delete("FX Technician Booking", {"technician": tech, "booking_date": self.day})
            frappe.get_doc({"doctype": "FX Technician Booking", "technician": tech, "booking_date": self.day,
                            "from_time": "14:30:00", "to_time": "16:30:00", "status": "Blocked",
                            "notify": 0}).insert()

    def test_month_lists_bookings_with_engineer_names(self):
        cal = board.get_calendar("month", self.day)
        mine = [b for b in cal["bookings"] if b["technician"] in (self.a, self.b)]
        self.assertEqual({b["employee_name"] for b in mine}, {"FX Board Engineer A", "FX Board Engineer B"})
        self.assertLessEqual(getdate(cal["start"]), getdate(self.day))
        self.assertGreaterEqual(getdate(cal["end"]), getdate(self.day))

    def test_engineer_filter_keeps_only_that_engineer(self):
        cal = board.get_calendar("week", self.day, technician=self.a)
        self.assertTrue(cal["bookings"])
        self.assertEqual({b["technician"] for b in cal["bookings"]}, {self.a})

    def test_day_board_can_be_filtered_too(self):
        day = board.get_board(self.day, technician=self.b)
        self.assertEqual([r["technician"] for r in day["rows"]], [self.b])

    def test_previous_and_next_come_with_the_data(self):
        cal = board.get_calendar("week", self.day)
        self.assertEqual(getdate(cal["next"]), getdate(add_days(self.day, 7)))
