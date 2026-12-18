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
