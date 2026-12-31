"""Bookings list the technician by name only (client ask, 31-Dec-2026).

A site that saved its own list columns keeps the old ID column until that setting is cleaned.
"""

import json

import frappe

DOCTYPE = "FX Technician Booking"


def execute():
    frappe.db.delete("Property Setter", {"doc_type": DOCTYPE, "field_name": "technician", "property": "in_list_view"})
    saved = frappe.db.get_value("List View Settings", DOCTYPE, "fields")
    if saved:
        columns = [c for c in json.loads(saved) if c.get("fieldname") != "technician"]
        frappe.db.set_value("List View Settings", DOCTYPE, "fields", json.dumps(columns))
    frappe.clear_cache(doctype=DOCTYPE)
