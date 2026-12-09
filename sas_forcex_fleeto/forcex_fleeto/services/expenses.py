"""Job Expense (Annex 2) and the ticket's stage log: the rules, with no Frappe in them.

Job Expense: after the job card, the Service Engineer lists each trip (From, To, Mode, KM,
travel and food costs). The Service Head approves first, then CRM. The approval itself runs
on Frappe's own Workflow (setup builds it from WORKFLOW_STATES / WORKFLOW_TRANSITIONS below),
so who may approve is configuration, not code. Unit-tested in tests/test_job_expense.py.
"""

from __future__ import annotations

import re
from datetime import datetime

from . import when

# ---------------------------------------------------------------- workflow, as data
WORKFLOW_NAME = "FX Job Expense Approval"
DRAFT = "Draft"
PENDING_SH = "Pending Service Head"
PENDING_CRM = "Pending CRM"
APPROVED = "Approved"

ENGINEER_ROLE = "FX Service Engineer"
SERVICE_HEAD_ROLE = "FX Warranty Service Head"
CRM_ROLE = "FX CRM"

# doc_status: 0 = still editable, 1 = submitted (only a fully approved expense is final)
WORKFLOW_STATES = [
    {"state": DRAFT, "doc_status": "0", "allow_edit": ENGINEER_ROLE},
    {"state": PENDING_SH, "doc_status": "0", "allow_edit": SERVICE_HEAD_ROLE},
    {"state": PENDING_CRM, "doc_status": "0", "allow_edit": CRM_ROLE},
    {"state": APPROVED, "doc_status": "1", "allow_edit": CRM_ROLE},
]
WORKFLOW_TRANSITIONS = [
    {"state": DRAFT, "action": "Send for Approval", "next_state": PENDING_SH, "allowed": ENGINEER_ROLE},
    {"state": PENDING_SH, "action": "Approve", "next_state": PENDING_CRM, "allowed": SERVICE_HEAD_ROLE},
    {"state": PENDING_SH, "action": "Reject", "next_state": DRAFT, "allowed": SERVICE_HEAD_ROLE},
    {"state": PENDING_CRM, "action": "Approve", "next_state": APPROVED, "allowed": CRM_ROLE},
    {"state": PENDING_CRM, "action": "Reject", "next_state": DRAFT, "allowed": CRM_ROLE},
]


def opens_job_expense(old_state: str | None, new_state: str) -> bool:
    """Sending the expense for approval is what moves the ticket from Visited to Job Expense."""
    return new_state == PENDING_SH and old_state != PENDING_SH


# ---------------------------------------------------------------- money
def _num(value) -> float:
    return float(value or 0)


def totals(rows: list[dict]) -> dict:
    """KM, travel, food and grand totals of the expense rows. Negative amounts are refused."""
    km = travel = food = 0.0
    for row in rows:
        r_km, r_travel, r_food = _num(row.get("km")), _num(row.get("travel_exp")), _num(row.get("food_bev"))
        if min(r_km, r_travel, r_food) < 0:
            raise ValueError("KM and amounts cannot be negative")
        km, travel, food = km + r_km, travel + r_travel, food + r_food
    return {"total_km": km, "total_travel": travel, "total_food": food, "grand_total": travel + food}


# ---------------------------------------------------------------- stage log
def stage_log_entry(old: str | None, new: str, who: str, at: datetime) -> dict:
    """One row of the ticket's stage log, and the sentence shown in Helpdesk's activity feed."""
    move = f"{old} → {new}" if old else new
    return {"from_stage": old, "to_stage": new, "changed_on": at,
            "note": f"Stage: {move}, by {who} at {when.stamp(at)}"}


# A stage note in an earlier style: "at 08-12-2026 20:03" (before 9 Dec) or "at 08-12-2026 08:03 PM".
_OLD_NOTE_TIME = re.compile(r"(Stage: [^<]*? at )(\d{2})-(\d{2})-(\d{4}) (\d{1,2}):(\d{2})(?: ?([AP]M))?")


def restamp_note(text: str) -> str:
    """Rewrite an old stage note's date and time in the current style: "Tue, Dec 8, 2026 8:03 PM"."""
    def new_style(m):
        hour = int(m.group(5))
        if m.group(7):   # already 12-hour: back to 24-hour first
            hour = hour % 12 + (12 if m.group(7) == "PM" else 0)
        at = datetime(int(m.group(4)), int(m.group(3)), int(m.group(2)), hour, int(m.group(6)))
        return m.group(1) + when.stamp(at)
    return _OLD_NOTE_TIME.sub(new_style, text or "")
