"""Old stage notes in the ticket activity show "at 08-12-2026 20:03"; rewrite them as "08:03 PM" (9 Dec).

New notes are written with the 12-hour clock already (services/expenses.stage_log_entry).
Only the note text changes; plain set_value, no other rules run. Safe to run again.
"""

import frappe

from sas_forcex_fleeto.forcex_fleeto.services.expenses import note_to_12_hour


def execute():
    for dt in ("Comment", "HD Ticket Comment"):
        if not frappe.db.table_exists(dt):
            continue
        rows = frappe.get_all(dt, filters={"content": ["like", "%Stage: % at %"]}, fields=["name", "content"])
        for r in rows:
            new = note_to_12_hour(r.content)
            if new != r.content:
                frappe.db.set_value(dt, r.name, "content", new, update_modified=False)
