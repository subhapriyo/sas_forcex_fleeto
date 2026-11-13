"""One ticket, many parts: move each one-part ticket's part into the Claimed Parts table.

Before this, an HD Ticket held a single part in its own fields (fx_component_serial,
fx_warranty_status, fx_inspection ...). Each such ticket gets ONE Claimed Part row
carrying those values, its state taken from the ticket's stage
(services/claim_parts.legacy_state). Then the retired one-part fields are removed.

Safe to run twice: tickets that already have parts are skipped, and the field
removal only touches fields that still exist.
"""

import frappe

from sas_forcex_fleeto.forcex_fleeto.integrations import helpdesk
from sas_forcex_fleeto.forcex_fleeto.services import claim_parts

# retired ticket field -> Claimed Part column
COPY = {"fx_component_serial": "serial_no", "fx_component_type": "component_type",
        "fx_override_reason": "override_reason", "fx_goodwill_requested": "goodwill_requested",
        "fx_warranty_status": "warranty_status", "fx_warranty_expires_on": "warranty_expires_on",
        "fx_goodwill_approved_by": "goodwill_decided_by", "fx_inspection": "inspection",
        "fx_supplier_rma": "supplier_rma", "fx_credit_note": "credit_note"}


def execute():
    if "helpdesk" not in frappe.get_installed_apps():
        return
    helpdesk.setup()  # the parts table and summary fields must exist before rows are added

    columns = set(frappe.db.get_table_columns("HD Ticket"))
    if "fx_component_serial" in columns:
        have = [c for c in COPY if c in columns]
        tickets = frappe.db.sql(
            f"""select name, subject, fx_stage, {", ".join(have)} from `tabHD Ticket`
                where ifnull(fx_component_serial, '') != ''""", as_dict=True)
        for t in tickets:
            if frappe.db.exists(helpdesk.PART_DOCTYPE, {"parent": t.name, "parenttype": "HD Ticket"}):
                continue
            row = {COPY[c]: t.get(c) for c in have}
            row["state"] = claim_parts.legacy_state(t.fx_stage, has_credit_note=bool(t.get("fx_credit_note")),
                                                    has_rma=bool(t.get("fx_supplier_rma")))
            if row.get("inspection"):
                row["settlement_action"] = frappe.db.get_value("FX Material Inspection", row["inspection"],
                                                               "settlement_action")
            frappe.get_doc({"doctype": helpdesk.PART_DOCTYPE, "parent": t.name, "parenttype": "HD Ticket",
                            "parentfield": "fx_parts", "idx": 1, "issue": t.subject, **row}).db_insert()
            frappe.db.set_value("HD Ticket", t.name, "fx_parts_summary", claim_parts.summary(
                [(row.get("component_type") or "Part", row["serial_no"], row.get("warranty_status"), row["state"])]),
                update_modified=False)

    for field in helpdesk.RETIRED_FIELDS:
        if frappe.db.exists("Custom Field", f"HD Ticket-{field}"):
            frappe.delete_doc("Custom Field", f"HD Ticket-{field}", ignore_permissions=True, force=True)
