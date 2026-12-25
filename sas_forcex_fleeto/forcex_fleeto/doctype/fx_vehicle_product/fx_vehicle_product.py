# Copyright (c) 2026, SAS Infosystem Pvt. Ltd.
"""A sellable product (Konnect's product description): model, volt, Ah, chemistry, colour (Annex 1)."""

from frappe.model.document import Document
from frappe.model.naming import getseries

SERIAL_KEY = "FX-VP-SNO-"


class FXVehicleProduct(Document):
    def before_insert(self):
        # Running number shown as the listing page's leftmost column (Product No), same pattern as
        # FX Job Card's job_card_no / FX Technician Booking's serial_no.
        self.product_no = getseries(SERIAL_KEY, 4)

