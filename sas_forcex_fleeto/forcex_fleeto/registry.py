"""
Vehicle registry changes after warranty work.

register_replacement() is the ONE place a new serial is put on a vehicle in place of a
faulty part, whether FLEETO swapped it from stock (inspection "Replace Unit") or the
supplier sent back a different pack (Supplier RMA "Repaired Pack Returned").

Non-reset warranty (SOW Phase 3): the new serial keeps the OLD part's end date. A 3-year
lithium pack replaced after 6 months leaves the new pack 30 months, not a fresh 3 years
(services/warranty_rules.continued_warranty_end). A part already out of warranty cannot
be replaced under warranty; that goes through goodwill.
"""

import frappe
from frappe import _
from frappe.utils import getdate, nowdate

from sas_forcex_fleeto.forcex_fleeto.integrations.helpdesk import resolve_ticket_vehicle
from sas_forcex_fleeto.forcex_fleeto.services import warranty_rules
from sas_forcex_fleeto.forcex_fleeto.utils import business_rules


def register_replacement(ticket: str, old_serial: str, new_serial: str, source: str):
    """Mark `old_serial` Replaced on the ticket's vehicle and add `new_serial` with the same
    warranty end date. Returns that end date."""
    # Through the resolver, not fx_vehicle directly (audit F4, 15-Dec-2026).
    vehicle = resolve_ticket_vehicle(ticket)
    if not vehicle:
        frappe.throw(_("Set the vehicle on ticket {0} first").format(ticket))
    reg = frappe.get_doc("FX Vehicle Registry", vehicle)
    old = next((c for c in reg.components if c.serial_no == old_serial and c.status != "Replaced"), None)
    if not old or not old.warranty_end:
        frappe.throw(_("Serial {0} is not an active part with a warranty end date on vehicle {1}")
                     .format(old_serial, vehicle))
    if any(c.serial_no == new_serial for c in reg.components):
        frappe.throw(_("Serial {0} is already on vehicle {1}").format(new_serial, vehicle))

    with business_rules("Replacement not allowed"):
        end = warranty_rules.continued_warranty_end(getdate(old.warranty_end), getdate(nowdate()))
    old.status, old.replaced_by_serial = "Replaced", new_serial
    reg.append("components", {
        "component_type": old.component_type, "serial_no": new_serial, "status": "Active",
        "warranty_start": old.warranty_start, "warranty_end": end, "source_column": f"Replacement ({source})",
    })
    reg.flags.ignore_permissions = True
    reg.save()
    return end
