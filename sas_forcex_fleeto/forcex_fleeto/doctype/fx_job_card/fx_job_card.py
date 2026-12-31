"""
FX Job Card — Screen 4 (mobile digital job card).

Submitting the job card is the technician's "I'm done" signal: the ticket moves to Visited.
Next the technician fills the Job Expense form (Annex 2); after approval the Tech Coordinator
either resolves the ticket (READY) or books another visit (FAIL).
"""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.model.naming import getseries
from frappe.utils import get_datetime

from sas_forcex_fleeto.forcex_fleeto.doctype.fx_job_expense.fx_job_expense import (
    check_card_trips_open,
    sync_from_card,
)
from sas_forcex_fleeto.forcex_fleeto.services.constants import Status
from sas_forcex_fleeto.forcex_fleeto.utils import move_ticket

SERIAL_KEY = "FX-JC-SNO-"


class FXJobCard(Document):
    """Technician's visit record. Submitting it closes the booking and moves the ticket on."""

    def before_insert(self):
        # Running number shown as the listing-page title column (Job Card No), same pattern as
        # FX Technician Booking's serial_no.
        self.job_card_no = getseries(SERIAL_KEY, 4)

    def validate(self):
        if self.arrival_time and self.departure_time and get_datetime(self.departure_time) <= get_datetime(self.arrival_time):
            frappe.throw(_("Departure must be after arrival"))
        # re-read while the card is a draft; submitting freezes what was true at the visit
        self.update(visit_details(self.booking, self.ticket))
        check_card_trips_open(self)

    def before_print(self, settings=None):
        """Fill the printout's blanks from what is known elsewhere. Nothing here is saved."""
        booking = (self.booking and frappe.db.get_value("FX Technician Booking", self.booking, [
            "ticket", "technician_name", "booking_date"], as_dict=True)) or frappe._dict()
        known = visit_details(self.booking, self.ticket)
        known.update(ticket_no=self.ticket or booking.ticket, technician_name=booking.technician_name)
        for field, value in known.items():
            if value and not self.get(field):
                self.set(field, value)

        expense = frappe.get_all("FX Job Expense", filters={"job_card": self.name, "docstatus": ["<", 2]},
                                 fields=["name", "place", "note", "expense_date"], order_by="creation desc", limit=1)
        expense = expense[0] if expense else frappe._dict()
        self.note = self.note or expense.get("note")
        self.service_place = self.arrival_address or expense.get("place")
        self.service_date = self.arrival_time or expense.get("expense_date") or booking.booking_date
        if not self.expenses and expense:
            for row in frappe.get_all("FX Expense Row", filters={"parent": expense.name}, order_by="idx",
                                      fields=["from_place", "to_place", "mode", "km", "travel_exp", "food_bev"]):
                self.append("expenses", row)

    def on_update(self):
        sync_from_card(self)

    def on_update_after_submit(self):
        sync_from_card(self)

    def before_update_after_submit(self):
        check_card_trips_open(self)

    def before_submit(self):
        # Signatures + GPS are the proof-of-visit; refuse to submit without them.
        """Proof of visit: both signatures, GPS arrival and the odometer photo are required to submit."""
        missing = [label for field, label in (
            ("customer_signature", _("Dealer / Customer Signature")),
            ("technician_signature", _("Technician Signature")),
            ("arrival_lat", _("GPS arrival location")),
            ("odometer_photo", _("Odometer Photo")),
        ) if not self.get(field)]
        if missing:
            frappe.throw(_("Required to submit: {0}").format(", ".join(missing)))

    def on_submit(self):
        frappe.db.set_value("FX Technician Booking", self.booking, "status", "Done")
        if self.ticket:
            move_ticket(self.ticket, Status.VISITED)


def visit_details(booking, ticket=None):
    """Customer and vehicle of the visit, as the paper Service Job Card shows them."""
    ticket = ticket or (booking and frappe.db.get_value("FX Technician Booking", booking, "ticket"))
    booked_subject = booking and frappe.db.get_value("FX Technician Booking", booking, "ticket_subject")
    ticket = (ticket and frappe.db.get_value("HD Ticket", ticket, [
        "subject", "customer", "fx_vehicle", "fx_chassis_no", "fx_dealer", "fx_distributor", "fx_cnf", "fx_business_partner",
    ], as_dict=True)) or frappe._dict()
    vehicle = (ticket.fx_vehicle and frappe.db.get_value(
        "FX Vehicle Registry", ticket.fx_vehicle, ["name", "chassis_no", "model", "volt", "customer",
        "mobile", "customer_address", "customer_dealer", "dealer"], as_dict=True,
    )) or frappe._dict()
    name = ticket.customer or vehicle.customer
    customer = (name and frappe.db.get_value(
        "HD Customer", name, ["name", "mobile_no", "address", "city", "district", "state", "pin", "dealer", "distributor"],
        as_dict=True,
    )) or frappe._dict()
    # the ticket's own partner first, then whoever the vehicle or the customer was sold through
    partner = (ticket.fx_dealer or ticket.fx_distributor or ticket.fx_cnf or ticket.fx_business_partner
               or vehicle.customer_dealer or vehicle.dealer or customer.dealer or customer.distributor)
    address = ", ".join(
        customer[key].strip() for key in ("address", "city", "district", "state", "pin") if customer.get(key))
    return {
        "customer_voice": ticket.subject or booked_subject,
        "hd_customer": customer.name,
        "mobile_no": customer.mobile_no or vehicle.mobile,
        "customer_address": address or vehicle.customer_address,
        "business_partner": partner and frappe.db.get_value("Customer", partner, "customer_name"),
        "vehicle": vehicle.name,
        "chassis_no": vehicle.chassis_no or ticket.fx_chassis_no,
        "model_name": vehicle.model,
        "operating_voltage": f"{vehicle.volt} V" if vehicle.volt else "",
    }


@frappe.whitelist()
def booking_details(booking: str):
    """Lets the form show the details before the card is first saved."""
    frappe.has_permission("FX Technician Booking", "read", booking, throw=True)
    return visit_details(booking)
