"""FX Job Card listing columns (client ask, 17-Dec-2026): Job Card No (running number,
placed before the system ID), Booking No, Ticket No -- all searchable and filterable,
mirroring the pattern already used on FX Technician Booking (serial_no / ticket_no)."""

import unittest

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_to_date, now_datetime

IGNORE_TEST_RECORD_DEPENDENCIES = [
    "Employee", "HD Ticket", "FX Technician Booking", "Company", "Fiscal Year",
    "Item", "FX Job Card Part", "HD Customer", "FX Vehicle Registry",
]

PNG = "data:image/png;base64,iVBORw0KGgo="

def site_company():
    return frappe.db.get_single_value("Global Defaults", "default_company") or next(
        iter(frappe.get_all("Company", pluck="name", limit=1)), None)

def technician(name="FX JC Test Tech"):
    emp = frappe.db.get_value("Employee", {"employee_name": name})
    if emp:
        return emp
    company = site_company()
    return frappe.get_doc({"doctype": "Employee", "first_name": name, "gender": "Male", "date_of_birth": "1990-01-01",
                           "date_of_joining": "2020-01-01", "company": company, "status": "Active"}).insert().name

def to_tech_co_replied(ticket_name):
    """Walk a fresh Service ticket through the real stages to Tech Co Replied -- the stage a
    booking (and thus a job card) requires, same sequence a Care Desk agent would click through."""
    from sas_forcex_fleeto.forcex_fleeto.integrations import helpdesk
    for s in ("Open", "Replied", "Assigned to Tech Coordinator", "Tech Co Replied"):
        helpdesk.set_stage(ticket_name, s)

def ticket(subject="JC listing test ticket"):
    t = frappe.get_doc({"doctype": "HD Ticket", "subject": subject, "ticket_type": "Service",
                        "raised_by": "jc.listing.test@example.com", "description": "test"}).insert(
        ignore_permissions=True)
    to_tech_co_replied(t.name)
    return t

def booking(tech, tkt, start="09:00:00", end="10:00:00"):
    from frappe.utils import add_days, nowdate
    return frappe.get_doc({"doctype": "FX Technician Booking", "technician": tech, "ticket": tkt.name,
                           "booking_date": add_days(nowdate(), 1), "from_time": start, "to_time": end,
                           "status": "Assigned", "notify": 0}).insert()

def job_card(b, tkt, tech):
    arrive = now_datetime()
    return frappe.get_doc({"doctype": "FX Job Card", "booking": b.name, "ticket": tkt.name, "technician": tech,
                           "arrival_time": arrive, "departure_time": add_to_date(arrive, minutes=30),
                           "arrival_lat": 22.57, "arrival_lng": 88.36, "odometer_km": 100,
                           "odometer_photo": "/files/odo.png", "vehicle_status": "READY",
                           "customer_signature": PNG, "technician_signature": PNG})

class TestJobCardListingColumns(IntegrationTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if not site_company():
            raise unittest.SkipTest("No Company on this site; create one (setup wizard) to run job card tests")

    def test_job_card_no_is_assigned_on_insert_as_a_4_digit_running_number(self):
        tech = technician()
        t = ticket("JC number test 1")
        b = booking(tech, t)
        jc = job_card(b, t, tech).insert()
        self.assertRegex(jc.job_card_no, r"^\d{4,}$")

    def test_job_card_no_increments_across_records(self):
        tech = technician()
        t1, t2 = ticket("JC number test 2a"), ticket("JC number test 2b")
        b1, b2 = booking(tech, t1, "11:00:00", "12:00:00"), booking(tech, t2, "13:00:00", "14:00:00")
        jc1 = job_card(b1, t1, tech).insert()
        jc2 = job_card(b2, t2, tech).insert()
        self.assertLess(int(jc1.job_card_no), int(jc2.job_card_no))

    def test_booking_no_is_fetched_from_the_bookings_own_running_number(self):
        tech = technician()
        t = ticket("JC fetch test booking_no")
        b = booking(tech, t, "15:00:00", "16:00:00")
        jc = job_card(b, t, tech).insert()
        self.assertEqual(jc.booking_no, b.serial_no)

    def test_ticket_no_is_fetched_from_the_tickets_name(self):
        tech = technician()
        t = ticket("JC fetch test ticket_no")
        b = booking(tech, t, "17:00:00", "18:00:00")
        jc = job_card(b, t, tech).insert()
        self.assertEqual(jc.ticket_no, t.name)

    def test_job_card_no_booking_no_and_ticket_no_are_searchable_and_filterable(self):
        meta = frappe.get_meta("FX Job Card")
        for fieldname in ("job_card_no", "booking_no", "ticket_no"):
            f = meta.get_field(fieldname)
            self.assertTrue(f.in_list_view, f"{fieldname} should show in the list view")
            self.assertTrue(f.in_standard_filter, f"{fieldname} should be filterable")
            self.assertTrue(f.search_index, f"{fieldname} should be searchable (indexed)")

    def test_job_card_no_is_the_title_field_so_it_sits_before_the_system_id_column(self):
        # Frappe's list view renders the title_field column first (before the system "ID"/name
        # column), so making job_card_no the title_field is how "place this before system ID" is done.
        meta = frappe.get_meta("FX Job Card")
        self.assertEqual(meta.title_field, "job_card_no")

