"""
FX Supplier RMA — Screen 6 (lithium lane).

One RMA per claimed part (component_serial):
    Draft -> Sent to Supplier -> Supplier Acknowledged   => part At Supplier
          -> Repaired Pack Returned   => part Received from Supplier; a different Returned Pack
                                         Serial replaces the old one on the vehicle (same end date)
          -> Supplier Credited        => dealer credit note (paired), part Credit Note
The ticket's stage follows its parts (integrations/helpdesk.sync_stage).
"""

from frappe.model.document import Document

from sas_forcex_fleeto.forcex_fleeto.accounting import make_dealer_credit_note
from sas_forcex_fleeto.forcex_fleeto.integrations.helpdesk import update_part
from sas_forcex_fleeto.forcex_fleeto.registry import register_replacement
from sas_forcex_fleeto.forcex_fleeto.services import claim_parts, settlement
from sas_forcex_fleeto.forcex_fleeto.utils import business_rules, settings


class FXSupplierRMA(Document):
    """A lithium part sent back to its supplier, tracked until it is repaired or credited."""

    def validate(self):
        """When the supplier credits us, work out the dealer's credit (services/settlement.pair_supplier_credit)."""
        if self.status == "Supplier Credited":
            with business_rules("Credit pairing failed"):
                pair = settlement.pair_supplier_credit(
                    self.supplier_credit, self.dealer_invoiced_value,
                    policy=settings().dealer_credit_policy or "pass_through",
                    supplier_cn_ref=self.supplier_cn_ref,
                )
            self.dealer_credit, self.margin_absorbed = pair.dealer_credit, pair.margin_absorbed

    def on_update(self):
        """Each status change moves its part along (and the ticket with it); a supplier credit can
        also raise the paired dealer credit note."""
        before = self.get_doc_before_save()
        if not before or before.status == self.status:
            return  # only react to status *changes*
        state = claim_parts.on_rma(self.status)
        if not state:
            return
        values = {"state": state, "supplier_rma": self.name}
        if self.status == "Repaired Pack Returned" and self.returned_serial and self.returned_serial != self.component_serial:
            # The supplier sent back a different pack: it takes the old pack's place and end date.
            register_replacement(self.ticket, self.component_serial, self.returned_serial, f"Supplier RMA {self.name}")
            values["replaced_by"] = self.returned_serial
        if self.status == "Supplier Credited" and self.auto_dealer_cn:
            values["credit_note"] = make_dealer_credit_note(
                self.ticket, self.dealer_credit, remarks=f"Paired with supplier CN {self.supplier_cn_ref}")
        update_part(self.ticket, self.component_serial, **values)
