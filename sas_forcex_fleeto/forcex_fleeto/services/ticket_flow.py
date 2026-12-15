"""
Ticket lifecycle = a small, explicit state machine.

Why not Frappe's Workflow DocType?
    The stage changes from code as well as from people (e.g. submitting an
    inspection moves the ticket), and the branches depend on component type
    and warranty status. Keeping the allowed moves in one Python dict makes
    them testable and greppable.

Four rules live here:
    assert_transition()    is old -> new an allowed move on this lane?
    check_warranty_gate()  inspection only for in-warranty claims, or with goodwill approved
    check_expense_gate()   a service ticket leaves Job Expense only once the expense is approved
    after_material_receipt() which way the claim goes once the part arrives

To change the flow: edit TRANSITIONS, then run tests/test_ticket_flow.py.
Helpdesk and the Desk form read `next_statuses()` to show only valid buttons.
"""

from __future__ import annotations

from .constants import Status as S
from .constants import TicketType as T

TRANSITIONS: dict[str, dict[str, set[str]]] = {
    # ---------------- blue lane: the review sheet's columns, left to right ----------------
    # Case I: visit(s) then resolved. Case II: resolved without a visit. Case III: a second visit.
    T.SERVICE: {
        S.DRAFT: {S.OPEN},
        S.OPEN: {S.REPLIED, S.REJECTED},                         # CRM's first response
        S.REPLIED: {S.ASSIGNED_TECH_CO, S.REJECTED},
        S.ASSIGNED_TECH_CO: {S.TECH_CO_REPLIED},                 # Tech Coordinator's first response
        S.TECH_CO_REPLIED: {S.VISIT_SCHEDULED, S.RESOLVED},      # book a visit, or resolve without one
        S.VISIT_SCHEDULED: {S.VISITED},                          # job card submitted
        S.VISITED: {S.JOB_EXPENSE},                              # technician's expense form submitted
        S.JOB_EXPENSE: {S.RESOLVED, S.VISIT_SCHEDULED},          # after approval: done, or visit again
        S.RESOLVED: {S.FEEDBACK_PENDING},
        S.FEEDBACK_PENDING: {S.CLOSED, S.ASSIGNED_TECH_CO},      # unhappy customer: back to the Tech Co
        S.REJECTED: set(),
        S.CLOSED: set(),
    },
    # ---------------- yellow lane ----------------
    T.WARRANTY: {
        S.DRAFT: {S.OPEN},
        S.OPEN: {S.MATERIAL_RECEIVED, S.REJECTED},
        S.MATERIAL_RECEIVED: {S.UNDER_INSPECTION, S.GOODWILL_PENDING, S.REJECTED},
        # From here on a multi-part claim moves as its parts do (services/claim_parts.ticket_stage):
        # parts inspected while another waits for goodwill, or settled at the supplier while
        # another goes back to the dealer, can land the claim on any later stage.
        S.GOODWILL_PENDING: {S.UNDER_INSPECTION, S.AT_SUPPLIER, S.RECEIVED_FROM_SUPPLIER,
                             S.READY_TO_DISPATCH, S.CREDIT_NOTE_PENDING, S.REJECTED},
        S.UNDER_INSPECTION: {S.AT_SUPPLIER, S.RECEIVED_FROM_SUPPLIER, S.READY_TO_DISPATCH,
                             S.CREDIT_NOTE_PENDING, S.REJECTED},
        S.AT_SUPPLIER: {S.RECEIVED_FROM_SUPPLIER, S.READY_TO_DISPATCH, S.CREDIT_NOTE_PENDING, S.REJECTED},
        S.RECEIVED_FROM_SUPPLIER: {S.READY_TO_DISPATCH},
        S.READY_TO_DISPATCH: {S.DISPATCHED},
        S.DISPATCHED: {S.DELIVERED},
        S.DELIVERED: {S.FEEDBACK_PENDING},
        S.CREDIT_NOTE_PENDING: {S.CLOSED, S.FEEDBACK_PENDING},
        S.FEEDBACK_PENDING: {S.CLOSED},
        S.REJECTED: set(),
        S.CLOSED: set(),
    },
}

TERMINAL = {S.CLOSED, S.REJECTED}

# Warranty stages left only by documents (goodwill decision, inspection, Supplier RMA),
# never by a button: the parts decide where the claim goes next.
DOCUMENT_DRIVEN = {S.MATERIAL_RECEIVED, S.GOODWILL_PENDING, S.UNDER_INSPECTION, S.AT_SUPPLIER}

# Service moves made by documents, never by a button: a booking schedules the visit, the job card
# marks it visited, the expense form opens Job Expense. (Leaving Job Expense IS a button, once approved.)
SERVICE_DOCUMENT_MOVES = {S.VISIT_SCHEDULED, S.VISITED, S.JOB_EXPENSE}

# A service ticket can be booked from here: after the Tech Co's reply, or for a second visit.
BOOKABLE_STAGES = (S.TECH_CO_REPLIED, S.JOB_EXPENSE)

# Stages a booking may be made against (audit P1, 15-Dec-2026): BOOKABLE_STAGES, plus Visit
# Scheduled itself, so cancelling a booking and making a new one for the same ticket still works
# (cancelling does not move the ticket back off Visit Scheduled). Warranty claims and every other
# service stage are refused: the WhatsApp visit alert must never go out for a visit the ticket
# doesn't show.
ASSIGNABLE_STAGES = (*BOOKABLE_STAGES, S.VISIT_SCHEDULED)

# Stages removed by the 3-Dec-2026 review, and where tickets still sitting on them go (patch).
MIGRATE_OLD_STAGES = {"Invoice Verified": S.REPLIED, "Tele-Calling Triage": S.TECH_CO_REPLIED,
                      "Technician Assigned": S.VISIT_SCHEDULED, "Visit Done - Unresolved": S.VISITED}
START = {S.DRAFT, S.OPEN}   # a new ticket enters the flow here, never part-way through


class InvalidTransition(Exception):
    pass


# Helpdesk's own status is derived from the stage, so the status button and the stage never
# disagree (review sheet C). Only "Replied" is a Paused status (SLA clock stops); the visit
# steps are Open statuses, so the clock keeps running through them.
# Helpdesk status per stage: the service steps the client listed (9 Dec). Stages in between share
# the step they belong to; warranty stages in progress stay Open. Statuses: install.HELPDESK_STATUSES.
_HELPDESK_STATUS = {
    S.REPLIED: "Replied",
    S.ASSIGNED_TECH_CO: "Assigned to Tech Coordinator", S.TECH_CO_REPLIED: "Assigned to Tech Coordinator",
    S.VISIT_SCHEDULED: "Visit Scheduled",
    S.VISITED: "Visited", S.JOB_EXPENSE: "Visited",
    S.RESOLVED: "Resolved", S.FEEDBACK_PENDING: "Resolved",
    S.CLOSED: "Closed", S.REJECTED: "Closed",
}


def helpdesk_status(stage: str) -> str:
    """Helpdesk status for a FLEETO stage; Open for anything not listed above."""
    return _HELPDESK_STATUS.get(stage, "Open")


def next_statuses(ticket_type: str, current: str) -> list[str]:
    """Statuses reachable from `current`, in flow order — used to render action buttons.

    A stage that ends the ticket (Closed, Rejected) sorts last rather than wherever its name
    happens to fall alphabetically — plain alphabetical order put "Claim Rejected" ahead of
    "Replied" as the first, most prominent button on a fresh ticket (audit F2, 15-Dec-2026).
    Everything else keeps alphabetical order, same as before.
    """
    statuses = TRANSITIONS.get(ticket_type, {}).get(current, set())
    return sorted(statuses, key=lambda s: (s in TERMINAL, s))


def manual_next_statuses(ticket_type: str, current: str) -> list[str]:
    """The moves an agent may make by button (the rest happen through documents)."""
    if ticket_type == T.WARRANTY and current in DOCUMENT_DRIVEN:
        return []
    if ticket_type == T.SERVICE:
        return [s for s in next_statuses(ticket_type, current) if s not in SERVICE_DOCUMENT_MOVES]
    return next_statuses(ticket_type, current)


def assert_transition(ticket_type: str, old: str | None, new: str) -> None:
    """Raise InvalidTransition unless old -> new is allowed for this track."""
    if old is None:  # brand-new ticket
        if new not in START:
            raise InvalidTransition(f"A new {ticket_type} ticket starts as Draft or Open, not '{new}'")
        return
    if old == new:
        return
    lane = TRANSITIONS.get(ticket_type)
    if lane is None:
        raise InvalidTransition(f"Unknown ticket type '{ticket_type}'")
    if new not in lane.get(old, set()):
        allowed = ", ".join(next_statuses(ticket_type, old)) or "none (terminal)"
        raise InvalidTransition(f"{ticket_type} ticket cannot move from '{old}' to '{new}'. Allowed: {allowed}")


def check_warranty_gate(old: str | None, new: str, *, in_warranty: bool, may_approve_goodwill: bool) -> None:
    """Who may send a claim to inspection.

    The move table allows Material Received -> Under Inspection, but only an
    in-warranty claim may take it; an expired one must go through goodwill,
    and only a goodwill approver may release it from there.
    """
    if new != S.UNDER_INSPECTION:
        return
    if old == S.MATERIAL_RECEIVED and not in_warranty:
        raise InvalidTransition("This claim is out of warranty: request goodwill approval instead")
    if old == S.GOODWILL_PENDING and not may_approve_goodwill:
        raise InvalidTransition("Only a goodwill approver can send this claim to inspection")


def check_expense_gate(old: str | None, new: str, *, expense_approved: bool) -> None:
    """Annex 2: a ticket leaves Job Expense only once the Service Head and then CRM approved it."""
    if old == S.JOB_EXPENSE and new != old and not expense_approved:
        raise InvalidTransition("The job expense is not approved yet (Service Head, then CRM)")


def after_material_receipt(is_in_warranty: bool, wants_goodwill: bool) -> str:
    """The first diamond on the warranty lane."""
    if is_in_warranty:
        return S.UNDER_INSPECTION
    return S.GOODWILL_PENDING if wants_goodwill else S.REJECTED
