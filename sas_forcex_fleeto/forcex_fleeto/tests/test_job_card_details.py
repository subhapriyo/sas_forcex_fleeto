"""Client ask, 31-Dec-2026: the Job Card shows the HD Customer and the vehicle, with chassis no,
as the paper Service Job Card does."""

import frappe
from frappe.tests import IntegrationTestCase

IGNORE_TEST_RECORD_DEPENDENCIES = []

TICKET, CUSTOMER, VEHICLE, BOOKING = "990001", "FX Test Rider", "FXTESTCHASSIS0001", "fx-test-booking-details"


def raw(doctype, name, **values):
    # fixtures only: the values are what matter here, not each doctype's own rules
    frappe.db.delete(doctype, {"name": name})
    frappe.get_doc({"doctype": doctype, "name": name, **values}).db_insert()


class TestJobCardDetails(IntegrationTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        raw("HD Customer", CUSTOMER, customer_name=CUSTOMER, mobile_no="9800000001", address="12 Test Road",
            city="Kolkata", pin="700001")
        raw("FX Vehicle Registry", VEHICLE, chassis_no=VEHICLE, model="FX Cargo", volt=48, customer=CUSTOMER)
        raw("HD Ticket", TICKET, subject="Range dropped", customer=CUSTOMER, fx_vehicle=VEHICLE)
        raw("FX Technician Booking", BOOKING, ticket=TICKET)

    def card(self):
        card = frappe.get_doc({"doctype": "FX Job Card", "booking": BOOKING})
        card.insert(ignore_permissions=True, ignore_mandatory=True, ignore_links=True)
        return card

    def test_saving_a_card_brings_in_the_customer_and_vehicle(self):
        card = self.card()
        self.assertEqual(card.hd_customer, CUSTOMER)
        self.assertEqual(card.mobile_no, "9800000001")
        self.assertEqual(card.customer_address, "12 Test Road, Kolkata, 700001")
        self.assertEqual(card.vehicle, VEHICLE)
        self.assertEqual(card.chassis_no, VEHICLE)
        self.assertEqual(card.model_name, "FX Cargo")
        self.assertEqual(card.operating_voltage, "48 V")

    def test_the_form_can_ask_as_soon_as_a_booking_is_picked(self):
        from sas_forcex_fleeto.forcex_fleeto.doctype.fx_job_card.fx_job_card import booking_details

        details = booking_details(BOOKING)
        self.assertEqual((details["hd_customer"], details["chassis_no"]), (CUSTOMER, VEHICLE))

    def test_older_cards_are_filled_in(self):
        from sas_forcex_fleeto.forcex_fleeto.patches.fill_job_card_details import execute

        card = self.card()
        frappe.db.set_value("FX Job Card", card.name, {"chassis_no": None, "hd_customer": None})
        execute()
        self.assertEqual(frappe.db.get_value("FX Job Card", card.name, ["hd_customer", "chassis_no"]),
                         (CUSTOMER, VEHICLE))

    def test_the_sections_show_before_a_booking_is_picked(self):
        # Frappe collapses a section whose fields are all empty and read-only; it has to be re-checked
        # after they are made visible (seen in the browser: both sections were missing)
        with open(frappe.get_app_path("sas_forcex_fleeto", "forcex_fleeto", "doctype", "fx_job_card",
                                      "fx_job_card.js"), encoding="utf-8") as f:
            self.assertIn("frm.layout?.refresh_sections()", f.read())
