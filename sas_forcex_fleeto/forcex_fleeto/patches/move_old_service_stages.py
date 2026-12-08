"""Review of 3-Dec-2026: the service lane got new stages. Tickets still sitting on a removed
stage move to the nearest new one (services/ticket_flow.MIGRATE_OLD_STAGES). Straight to the
database: the transition rules do not know the old names any more."""

import frappe

from sas_forcex_fleeto.forcex_fleeto.services.ticket_flow import MIGRATE_OLD_STAGES


def execute():
    if not frappe.db.has_column("HD Ticket", "fx_stage"):
        return
    for old, new in MIGRATE_OLD_STAGES.items():
        frappe.db.sql("update `tabHD Ticket` set fx_stage=%s where fx_stage=%s", (new, old))
