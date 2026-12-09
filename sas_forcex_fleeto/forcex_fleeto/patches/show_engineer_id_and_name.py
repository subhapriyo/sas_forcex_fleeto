"""Employee links show the EMP ID again, with the engineer's name in its own field.

1. Drop the Property Setter that made every Employee link show the name instead of the ID.
2. Fill Technician Name on existing bookings, job cards and expenses.
Plain set_value, so no document rules run on old records.
"""

import frappe

DOCTYPES = ("FX Technician Booking", "FX Job Card", "FX Job Expense")


def execute():
    frappe.db.delete("Property Setter", {"doc_type": "Employee", "property": "show_title_field_in_link"})
    frappe.clear_cache(doctype="Employee")

    names = dict(frappe.get_all("Employee", fields=["name", "employee_name"], as_list=True))
    for dt in DOCTYPES:
        for r in frappe.get_all(dt, fields=["name", "technician"], filters={"technician": ["is", "set"]}):
            frappe.db.set_value(dt, r.name, "technician_name", names.get(r.technician), update_modified=False)
