"""FX Job Expense: Annex 2. The Service Engineer's trips for one job card, approved by the
Service Head and then CRM (Frappe Workflow "FX Job Expense Approval", built by setup).

Sending it for approval moves the ticket from Visited to Job Expense; the ticket can leave
Job Expense only once this is Approved (services/ticket_flow.check_expense_gate)."""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.model.naming import getseries
from frappe.utils import cint, getdate, nowdate

from sas_forcex_fleeto.forcex_fleeto.services import expenses as ex
from sas_forcex_fleeto.forcex_fleeto.services.constants import Status
from sas_forcex_fleeto.forcex_fleeto.utils import move_ticket


SERIAL_KEY = "FX-JE-SNO-"
TRIP_FIELDS = ("from_place", "to_place", "mode", "km", "travel_exp", "food_bev")


def trips(rows) -> list:
    """The travel rows as plain values, to compare and copy them."""
    return [{f: row.get(f) for f in TRIP_FIELDS} for row in rows or []]


def _expense_of(job_card):
    return frappe.db.get_value("FX Job Expense", {"job_card": job_card, "docstatus": ["<", 2]},
                               ["name", "workflow_state"], as_dict=True, order_by="creation desc")


def check_card_trips_open(card):
    """Once the expense is with the approvers, the card must not drift away from it."""
    before = card.get_doc_before_save()
    if not before or trips(before.expenses) == trips(card.expenses):
        return
    found = _expense_of(card.name)
    if found and (found.workflow_state or ex.DRAFT) != ex.DRAFT:
        frappe.throw(_("The expenses were already sent for approval and cannot be changed."))


def sync_from_card(card):
    """Write the job card's trips to its Job Expense, which people only view and approve."""
    found = _expense_of(card.name)
    if found and (found.workflow_state or ex.DRAFT) != ex.DRAFT:
        return
    if not card.expenses:
        before = card.get_doc_before_save()
        # only undo what an earlier save of this card wrote
        if found and before and before.expenses:
            frappe.delete_doc("FX Job Expense", found.name, ignore_permissions=True)
        return
    doc = frappe.get_doc("FX Job Expense", found.name) if found else frappe.new_doc("FX Job Expense")
    doc.job_card = card.name
    doc.expense_date = getdate(card.arrival_time or doc.expense_date or nowdate())
    doc.place = (card.arrival_address or "")[:140]
    doc.note = card.note
    doc.item_changed = ", ".join(f"{p.item_code} x {p.qty:g}" for p in card.parts if p.item_code)
    doc.set("expenses", trips(card.expenses))
    # the card may still be a draft; sending for approval checks that it has been submitted
    doc.flags.from_job_card = True
    doc.flags.ignore_links = card.flags.ignore_links
    doc.save(ignore_permissions=True)


class FXJobExpense(Document):
    def before_insert(self):
        # Running number shown as the listing-page title, same pattern as Job Card No.
        self.job_expense_no = getseries(SERIAL_KEY, 4)

    def validate(self):
        # older job cards hold the ticket link but not the copied number, which is the ticket's name
        self.ticket_no = self.ticket_no or self.ticket
        try:
            self.update(ex.totals([r.as_dict() for r in self.expenses]))
        except ValueError as e:
            frappe.throw(_(str(e)))
        if not self.flags.from_job_card and frappe.db.get_value("FX Job Card", self.job_card, "docstatus") != 1:
            frappe.throw(_("Submit the job card first, then fill its expenses."))

    def before_update_after_submit(self):
        # the row fields are editable after submit for the job card's sake, not for an approved claim
        before = self.get_doc_before_save()
        if before and trips(before.expenses) != trips(self.expenses):
            frappe.throw(_("An approved expense cannot be changed."))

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


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def job_card_query(doctype: str, txt: str, searchfield: str, start, page_len, filters=None) -> list:
    """Job Card picker on FX Job Expense: the number, then the ticket's subject and, on a second
    line, ticket, booking and engineer. get_list keeps the user's own permissions in force."""
    like = f"%{txt}%"
    matches = {field: ["like", like] for field in
               ("name", "job_card_no", "ticket_no", "booking_no", "technician_name")}
    or_filters = [[field, *condition] for field, condition in matches.items()]
    if txt:
        tickets = frappe.get_all("HD Ticket", filters={"subject": ["like", like]}, pluck="name", limit=200)
        if tickets:
            or_filters.append(["ticket", "in", [str(t) for t in tickets]])
    cards = frappe.get_list(
        "FX Job Card", filters={"docstatus": ["<", 2]}, or_filters=or_filters,
        fields=["name", "job_card_no", "ticket", "ticket_no", "booking", "booking_no", "technician_name"],
        order_by="modified desc", start=cint(start), page_length=cint(page_len))
    subjects = {
        str(t.name): t.subject for t in frappe.get_all(
            "HD Ticket", filters={"name": ["in", [c.ticket for c in cards if c.ticket]]},
            fields=["name", "subject"])
    }
    # older cards keep only the links, not the copied numbers
    bookings = {b.name: b for b in frappe.get_all(
        "FX Technician Booking", filters={"name": ["in", [c.booking for c in cards if c.booking]]},
        fields=["name", "serial_no", "ticket_subject"])}
    rows = []
    for card in cards:
        ticket_no = card.ticket_no or card.ticket
        booking = bookings.get(card.booking) or {}
        booking_no = card.booking_no or booking.get("serial_no")
        details = ", ".join(part for part in (
            ticket_no and _("Ticket {0}").format(ticket_no),
            booking_no and _("Booking {0}").format(booking_no),
            card.technician_name,
        ) if part)
        # a subject typed over two lines would otherwise push the details out of place
        subject = " ".join((subjects.get(str(card.ticket)) or booking.get("ticket_subject") or "").split())
        rows.append((card.name, card.job_card_no, subject + "\n" + details))
    return rows

