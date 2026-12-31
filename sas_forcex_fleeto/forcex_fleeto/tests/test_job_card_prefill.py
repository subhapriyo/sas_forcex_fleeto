"""Client ask, 31-Dec-2026: the Service Job Card printout comes mostly pre-filled, drawing on the
booking, ticket, vehicle, customer and Job Expense for whatever the card itself does not hold."""

import frappe
from frappe.tests import IntegrationTestCase

IGNORE_TEST_RECORD_DEPENDENCIES = []

TICKET, CUSTOMER, VEHICLE, BOOKING = "990003", "FX Prefill Rider", "FXPREFILLCHASSIS1", "fx-test-booking-prefill"


def raw(doctype, name, **values):
    # fixtures only: the values are what matter here, not each doctype's own rules
    frappe.db.delete(doctype, {"name": name})
    frappe.get_doc({"doctype": doctype, "name": name, **values}).db_insert()


class TestJobCardPrefill(IntegrationTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # the ticket and HD Customer are thin on purpose: the rest has to come from elsewhere
        raw("HD Customer", CUSTOMER, customer_name=CUSTOMER)
        raw("FX Vehicle Registry", VEHICLE, chassis_no=VEHICLE, model="FX Cargo", volt=60, customer=CUSTOMER,
            mobile="9800000002", customer_address="4 Prefill Lane, Howrah")
        raw("HD Ticket", TICKET, customer=CUSTOMER, fx_vehicle=VEHICLE)
        raw("FX Technician Booking", BOOKING, ticket=TICKET, ticket_subject="Motor cuts out",
            technician_name="Prefill Engineer", booking_date="2026-12-30")

    def card(self):
        """A card as it stands before the visit: only the booking, nothing copied onto it."""
        card = frappe.get_doc({"doctype": "FX Job Card", "booking": BOOKING})
        card.insert(ignore_permissions=True, ignore_mandatory=True, ignore_links=True)
        card.db_set({field: None for field in (
            "customer_voice", "hd_customer", "mobile_no", "customer_address", "vehicle", "chassis_no",
            "model_name", "operating_voltage", "ticket", "ticket_no", "technician_name")})
        return card

    def printed(self, card):
        return frappe.get_print("FX Job Card", card.name, "FX Service Job Card")

    def test_a_card_with_only_a_booking_prints_filled(self):
        html = self.printed(self.card())
        for text in (TICKET, "Motor cuts out", "Prefill Engineer", CUSTOMER, "9800000002", "4 Prefill Lane, Howrah",
                     VEHICLE, "FX Cargo", "60 V", "30, 2026"):
            self.assertIn(text, html)

    def test_printing_does_not_change_the_card(self):
        card = self.card()
        self.printed(card)
        self.assertFalse(frappe.db.get_value("FX Job Card", card.name, "chassis_no"))

    def test_trips_and_place_come_from_the_job_expense(self):
        card = self.card()
        raw("FX Job Expense", "fx-test-expense-prefill", job_card=card.name, place="Santragachi Depot",
            note="Toll paid in cash", expense_date="2026-12-31")
        raw("FX Expense Row", "fx-test-expense-row", parent="fx-test-expense-prefill", parenttype="FX Job Expense",
            parentfield="expenses", idx=1, from_place="Liluah", to_place="Santragachi", km=9)
        html = self.printed(card)
        for text in ("Santragachi Depot", "Liluah", "Toll paid in cash", "31, 2026"):
            self.assertIn(text, html)
