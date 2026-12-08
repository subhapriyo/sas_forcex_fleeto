"""FX Job Expense: Annex 2. The Service Engineer's trips for one job card, approved by the
Service Head and then CRM (Frappe Workflow "FX Job Expense Approval", built by setup).

Sending it for approval moves the ticket from Visited to Job Expense; the ticket can leave
Job Expense only once this is Approved (services/ticket_flow.check_expense_gate)."""

import frappe
from frappe import _
from frappe.model.document import Document

from sas_forcex_fleeto.forcex_fleeto.services import expenses as ex
from sas_forcex_fleeto.forcex_fleeto.services.constants import Status
from sas_forcex_fleeto.forcex_fleeto.utils import move_ticket


class FXJobExpense(Document):
    def validate(self):
        try:
            self.update(ex.totals([r.as_dict() for r in self.expenses]))
        except ValueError as e:
            frappe.throw(_(str(e)))
        if frappe.db.get_value("FX Job Card", self.job_card, "docstatus") != 1:
            frappe.throw(_("Submit the job card first, then fill its expenses."))

    def on_update(self):
        before = self.get_doc_before_save()
        old = before.get("workflow_state") if before else None
        if ex.opens_job_expense(old, self.get("workflow_state")) and self.ticket:
            if frappe.db.get_value("HD Ticket", self.ticket, "fx_stage") == Status.VISITED:
                move_ticket(self.ticket, Status.JOB_EXPENSE)


def is_approved(ticket: str) -> bool:
    """The latest expense of this ticket is fully approved (submitted by CRM)."""
    last = frappe.get_all("FX Job Expense", filters={"ticket": ticket, "docstatus": ["<", 2]},
                          fields=["docstatus"], order_by="creation desc", limit=1)
    return bool(last) and last[0].docstatus == 1
