"""Line up Helpdesk's status with the FLEETO stage on tickets saved before the two were linked.

Direct update, no controller: re-saving every ticket would re-run stage rules and send mail.
Only Service and Warranty tickets are touched; other Helpdesk tickets keep their status.
"""

import frappe

from sas_forcex_fleeto.forcex_fleeto.services.ticket_flow import helpdesk_status


def execute():
    if not frappe.db.has_column("HD Ticket", "fx_stage"):
        return
    rows = frappe.get_all("HD Ticket", filters={"ticket_type": ["in", ["Service", "Warranty"]]},
                          fields=["name", "fx_stage"])
    category = dict(frappe.get_all("HD Ticket Status", fields=["name", "category"], as_list=True))
    for row in rows:
        status = helpdesk_status(row.fx_stage or "Draft")
        # Category too: Helpdesk's SLA and reports read it, and it is not recomputed on its own.
        frappe.db.set_value("HD Ticket", row.name, {"status": status, "status_category": category.get(status)},
                            update_modified=False)
