"""Every ticket's stored SLA category matches its status (seen on dev, 9 Dec).

Helpdesk stores a ticket's status category and keeps it until the status changes. After
Replied stopped pausing the SLA clock, tickets outside the FLEETO lanes (no ticket type,
e.g. Helpdesk's own test tickets) kept "Paused". Only the category changes; the status,
stage and modified date stay. Safe to run again.
"""

import frappe


def execute():
    category = dict(frappe.get_all("HD Ticket Status", fields=["name", "category"], as_list=True))
    rows = frappe.get_all("HD Ticket", fields=["name", "status", "status_category"])
    for r in rows:
        want = category.get(r.status)
        if want and r.status_category != want:
            frappe.db.set_value("HD Ticket", r.name, "status_category", want, update_modified=False)
