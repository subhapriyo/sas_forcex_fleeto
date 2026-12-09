"""Give existing technician bookings a Serial No (oldest first) and copy their Ticket No.

New bookings get both on save; this fills the ones made before the fields existed.
Plain set_value, so no booking rules (e.g. "not in the past") run on old visits.
"""

import frappe
from frappe.model.naming import getseries

from sas_forcex_fleeto.forcex_fleeto.doctype.fx_technician_booking.fx_technician_booking import SERIAL_KEY


def execute():
    rows = frappe.get_all("FX Technician Booking", fields=["name", "serial_no", "ticket"], order_by="creation asc")
    for r in rows:
        values = {"ticket_no": r.ticket or None}
        if not r.serial_no:
            values["serial_no"] = getseries(SERIAL_KEY, 4)
        frappe.db.set_value("FX Technician Booking", r.name, values, update_modified=False)
