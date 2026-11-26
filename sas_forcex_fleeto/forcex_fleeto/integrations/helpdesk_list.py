"""ForceX Helpdesk ticket list: Customer shown right after ID, then Subject.

What it changes
    /helpdesk/tickets builds its default columns from HD Ticket.default_list_data().
    FleetoHDTicket moves Customer next to ID; every bit of Helpdesk's ticket logic
    comes from the parent class unchanged (hooks.py: override_doctype_class).
    The standard Public Views (Pending Tickets, SLA Alerts, ...) store their own
    column lists in HD View, so reorder_standard_views() moves Customer there too
    (after_migrate, idempotent).

What it leaves alone
    - the customer portal's list (it has no Customer column)
    - a person's own saved view (their HD View with their own columns)

Good to know
    sas_fortuna overrides the HD Ticket class the same way. Only one class can win, so
    the two apps must not be installed on the same site.
"""

from __future__ import annotations

import json

import frappe
from helpdesk.helpdesk.doctype.hd_ticket.hd_ticket import HDTicket

CUSTOMER = "customer"
ID = "name"


class FleetoHDTicket(HDTicket):
    @staticmethod
    def default_list_data(show_customer_portal_fields=False):
        """Helpdesk's default list (columns + rows), with Customer moved next to ID."""
        data = HDTicket.default_list_data(show_customer_portal_fields)
        data["columns"] = customer_after_id(data["columns"])
        return data


def customer_after_id(columns: list[dict]) -> list[dict]:
    """A copy of the columns with Customer right after ID (first when there is no ID).
    Unchanged (as a new list) when there is no Customer column. Never modifies the input."""
    customer = next((c for c in columns if c.get("key") == CUSTOMER), None)
    if not customer:
        return list(columns)
    rest = [c for c in columns if c is not customer]
    after_id = next((i + 1 for i, c in enumerate(rest) if c.get("key") == ID), 0)
    return rest[:after_id] + [customer] + rest[after_id:]


def reorder_standard_views() -> int:
    """Move Customer after ID in the standard, agent-side HD Ticket views. Returns how many changed."""
    if not frappe.db.exists("DocType", "HD View"):
        return 0
    changed = 0
    for view in frappe.get_all("HD View", filters={"dt": "HD Ticket", "is_standard": 1, "is_customer_portal": 0},
                               fields=["name", "columns"]):
        try:
            columns = json.loads(view.columns or "[]")
        except ValueError:
            continue
        new = customer_after_id(columns)
        if [c.get("key") for c in new] != [c.get("key") for c in columns]:
            frappe.db.set_value("HD View", view.name, "columns", json.dumps(new), update_modified=False)
            changed += 1
    return changed
