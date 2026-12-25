# Copyright (c) 2026, SAS Infosystem Pvt. Ltd.
"""A vehicle model and its bill of materials (Annex 1A)."""

from frappe.model.document import Document
from frappe.model.naming import getseries

SERIAL_KEY = "FX-VM-SNO-"


class FXVehicleModel(Document):
    def before_insert(self):
        # Running number shown as the listing page's leftmost column (Model No), same pattern as
        # FX Job Card's job_card_no / FX Technician Booking's serial_no.
        self.model_no = getseries(SERIAL_KEY, 4)

