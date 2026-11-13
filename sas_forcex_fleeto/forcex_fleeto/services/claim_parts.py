"""
Multi-part claims: one ticket, several faulty parts of the same vehicle.

Each claimed part (a row in the ticket's Claimed Parts table) moves on its own:

    received ──► To Inspect ──► inspection ──► To Return / Credit Note / Rejected
             └─► Goodwill Pending ──► (approved) To Inspect, (refused) Rejected
                                  inspection "Send to Supplier" ──► To Send to Supplier
                                     ──► At Supplier ──► Received from Supplier / Credit Note
             └─► Rejected (expired, no goodwill asked)

The ticket waits for its slowest part: ticket_stage() reads every part and returns
the one stage the whole claim is at. No Frappe imports, so all of it is unit-tested.
"""

from __future__ import annotations

from .constants import PartState as P
from .constants import SettlementAction as A
from .constants import Status as S


class PartRuleError(ValueError):
    """A part was asked to do something its state does not allow."""


def on_receipt(in_warranty: bool, wants_goodwill: bool) -> P:
    """Material Received: what happens to this part next."""
    if in_warranty:
        return P.TO_INSPECT
    return P.GOODWILL if wants_goodwill else P.REJECTED


def on_goodwill(state: str, approve: bool) -> P:
    """The Operations Head's goodwill decision for one part."""
    if state != P.GOODWILL:
        raise PartRuleError(f"This part is '{state}', not waiting for a goodwill decision")
    return P.TO_INSPECT if approve else P.REJECTED


# What a submitted inspection does to its part
_AFTER_INSPECTION = {
    A.SAME_RETURN: P.TO_RETURN,
    A.REPAIR_RETURN: P.TO_RETURN,
    A.REPLACE: P.TO_RETURN,
    A.CREDIT_NOTE: P.CREDITED,
    A.REJECT: P.REJECTED,
    A.SUPPLIER_RMA: P.TO_SUPPLIER,
}


def on_inspection(action: str) -> P:
    try:
        return _AFTER_INSPECTION[action]
    except KeyError:
        raise PartRuleError(f"Unknown settlement action '{action}'") from None


# What a Supplier RMA status change does to its part (Draft changes nothing)
_AFTER_RMA = {
    "Sent to Supplier": P.AT_SUPPLIER,
    "Supplier Acknowledged": P.AT_SUPPLIER,
    "Repaired Pack Returned": P.FROM_SUPPLIER,
    "Supplier Credited": P.CREDITED,
}


def on_rma(status: str) -> P | None:
    return _AFTER_RMA.get(status)


# Checked top to bottom: the first state any part is in decides the ticket's stage.
# Waiting states come first, so the claim never runs ahead of its slowest part.
_STAGE_ORDER = [
    ({P.GOODWILL}, S.GOODWILL_PENDING),
    ({P.NEW, P.TO_INSPECT, P.TO_SUPPLIER}, S.UNDER_INSPECTION),
    ({P.AT_SUPPLIER}, S.AT_SUPPLIER),
    ({P.FROM_SUPPLIER}, S.RECEIVED_FROM_SUPPLIER),
    ({P.TO_RETURN}, S.READY_TO_DISPATCH),
    ({P.CREDITED}, S.CREDIT_NOTE_PENDING),
]


def ticket_stage(states: list[str]) -> S:
    """The one stage a multi-part claim is at, given each part's state."""
    if not states:
        raise PartRuleError("Add at least one part to the claim")
    present = set(states)
    for group, stage in _STAGE_ORDER:
        if present & group:
            return stage
    return S.REJECTED  # every part was rejected


def summary(parts: list[tuple[str, str, str, str]]) -> str:
    """One line for the Helpdesk sidebar, which cannot show tables.

    parts = [(component type, serial, warranty status, part state), ...]
    """
    if not parts:
        return ""
    items = "; ".join(f"{c} {s} ({w or 'Unknown'}, {st})" for c, s, w, st in parts)
    return f"{len(parts)} part{'s' if len(parts) != 1 else ''}: {items}"


# Moving an existing one-part ticket into the parts table: its single part is wherever
# the ticket was. Used once, by patches/move_parts_to_table.py.
_LEGACY = {
    S.DRAFT: P.NEW, S.OPEN: P.NEW, S.MATERIAL_RECEIVED: P.NEW,
    S.GOODWILL_PENDING: P.GOODWILL, S.UNDER_INSPECTION: P.TO_INSPECT,
    S.AT_SUPPLIER: P.AT_SUPPLIER, S.RECEIVED_FROM_SUPPLIER: P.FROM_SUPPLIER,
    S.READY_TO_DISPATCH: P.TO_RETURN, S.DISPATCHED: P.TO_RETURN, S.DELIVERED: P.TO_RETURN,
    S.CREDIT_NOTE_PENDING: P.CREDITED, S.REJECTED: P.REJECTED,
}


def legacy_state(stage: str, *, has_credit_note: bool, has_rma: bool) -> P:
    if stage == S.UNDER_INSPECTION and has_rma:
        return P.TO_SUPPLIER   # inspected, RMA raised but not yet sent
    if stage in _LEGACY:
        return _LEGACY[stage]
    return P.CREDITED if has_credit_note else P.TO_RETURN   # Feedback Pending / Closed
