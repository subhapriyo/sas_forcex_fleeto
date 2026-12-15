"""
FX Material Inspection (MIR) — Screen 5: the RMA router, one inspection per claimed part.

The inspector picks a part (by serial) from the ticket's Claimed Parts and records a
finding; submit() settles THAT part, and the ticket follows its parts:

    Same Return / Repair & Same Return / Replace  -> part To Return
    Send to Supplier                    -> draft FX Supplier RMA, part To Send to Supplier
    Issue Credit Note                   -> draft credit note,      part Credit Note
    Reject Claim                        -> part Rejected

Financial documents are created as DRAFTS. Accounts reviews and submits
them — the service team never posts to the ledger directly.
"""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate, nowdate

from sas_forcex_fleeto.forcex_fleeto.accounting import make_dealer_credit_note
from sas_forcex_fleeto.forcex_fleeto.integrations.helpdesk import (
    part_on_ticket,
    resolve_ticket_vehicle,
    update_part,
)
from sas_forcex_fleeto.forcex_fleeto.registry import register_replacement
from sas_forcex_fleeto.forcex_fleeto.services import claim_parts, settlement, warranty_rules
from sas_forcex_fleeto.forcex_fleeto.services.constants import (
    ComponentType,
    InspectionFinding,
    PartState,
)
from sas_forcex_fleeto.forcex_fleeto.services.constants import (
    SettlementAction as A,
)
from sas_forcex_fleeto.forcex_fleeto.utils import business_rules, settings


class FXMaterialInspection(Document):
    """The inspector's finding on one claimed part, and the settlement it leads to."""

    def validate(self):
        """Check the part, pre-fill the settlement from the lane default, then enforce the MD rules
        (lead-acid never replaced, replacement threshold, scrap tag)."""
        self._check_part()
        # Konnect invoice of the vehicle on the ticket (HD Ticket -> FX Vehicle Registry)
        if not self.original_invoice and self.ticket:
            # Through the resolver, not fx_vehicle directly (audit F4, 15-Dec-2026).
            vehicle = resolve_ticket_vehicle(self.ticket)
            self.original_invoice = frappe.db.get_value("FX Vehicle Registry", vehicle, "konnect_invoice_no") if vehicle else None
        with business_rules("Settlement not allowed"):
            if not self.settlement_action:  # pre-fill from the lane's default for this finding
                self.settlement_action = warranty_rules.default_action(self.component_type, self.finding)
            warranty_rules.validate_settlement(
                self.component_type, self.finding, self.settlement_action,
                value=self.replacement_value or 0,
                replace_threshold=settings().replace_threshold or None,
                md_approved=bool(self.md_approved),
            )
            if self.settlement_action == A.CREDIT_NOTE:
                self.credit_note_amount = settlement.credit_note_amount(
                    self.invoiced_value, self.credit_note_amount or None)

        # Pollution Control Board: irreparable lead-acid must carry a scrap manifest.
        if (self.component_type == ComponentType.LEAD_ACID_BATTERY
                and self.finding == InspectionFinding.IRREPARABLE and not self.scrap_tag):
            frappe.throw(_("Hazardous Scrap Tag is mandatory for irreparable lead-acid batteries"))

        if self.settlement_action == A.REPLACE and not self.replacement_serial:
            frappe.throw(_("Enter the Replacement Serial No"))

    def on_submit(self):
        """Settle this part and let the ticket follow its parts."""
        action = self.settlement_action
        values = {"state": claim_parts.on_inspection(action), "inspection": self.name, "settlement_action": action}

        if action == A.SUPPLIER_RMA:
            # The part waits as "To Send to Supplier" until the RMA is actually sent
            # (FX Supplier RMA -> "Sent to Supplier" moves it to At Supplier).
            values["supplier_rma"] = frappe.get_doc({
                "doctype": "FX Supplier RMA", "ticket": self.ticket, "component_serial": self.serial_no,
                "status": "Draft", "supplier": self._component_supplier(),
                "dealer_invoiced_value": self.invoiced_value}).insert(ignore_mandatory=True).name
        elif action == A.CREDIT_NOTE:
            values["credit_note"] = make_dealer_credit_note(
                self.ticket, self.credit_note_amount, remarks=f"MIR {self.name}: {self.serial_no} {self.finding}")
        elif action == A.REPLACE:
            # New serial from stock keeps the old part's warranty end date (registry.py).
            register_replacement(self.ticket, self.serial_no, self.replacement_serial, f"MIR {self.name}")
            values["replaced_by"] = self.replacement_serial

        update_part(self.ticket, self.serial_no, **values)

    def _check_part(self):
        """The serial must be a claimed part on the ticket that is waiting for inspection,
        and each part is inspected once."""
        if not (self.ticket and self.serial_no):
            return
        part = part_on_ticket(self.ticket, self.serial_no)
        self.component_type = part.component_type or self.component_type
        if not self.component_type:
            frappe.throw(_("Set the component type on claimed part {0} first").format(self.serial_no))
        if self.docstatus == 0 and part.state != PartState.TO_INSPECT:
            frappe.throw(_("Part {0} is '{1}'. Only parts that are To Inspect can be inspected.")
                         .format(self.serial_no, part.state))
        if frappe.db.exists("FX Material Inspection", {"ticket": self.ticket, "serial_no": self.serial_no,
                                                       "docstatus": 1, "name": ["!=", self.name]}):
            frappe.throw(_("Part {0} already has a submitted inspection").format(self.serial_no))

    # ----------------------------------------------------------------------
    def _component_supplier(self):
        """Supplier is picked on the RMA by the warranty team (no item master link yet)."""
        return None
