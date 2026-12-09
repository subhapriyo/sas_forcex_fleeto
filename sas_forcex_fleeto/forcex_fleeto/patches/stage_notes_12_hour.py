"""Old stage notes in the ticket activity show "at 08-12-2026 20:03" (or "08:03 PM"); rewrite them in
the current style, "Tue, Dec 8, 2026 8:03 PM" (client, 9 Dec), matching new notes and the stepper.

Only the note text changes; plain set_value, no other rules run. Safe to run again: patches.txt
lists it twice (12-hour on 9 Dec afternoon, then the Helpdesk-like style that evening).
"""

import frappe

from sas_forcex_fleeto.forcex_fleeto.services.expenses import restamp_note


def execute():
    for dt in ("Comment", "HD Ticket Comment"):
        if not frappe.db.table_exists(dt):
            continue
        rows = frappe.get_all(dt, filters={"content": ["like", "%Stage: % at %"]}, fields=["name", "content"])
        for r in rows:
            new = restamp_note(r.content)
            if new != r.content:
                frappe.db.set_value(dt, r.name, "content", new, update_modified=False)
