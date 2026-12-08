"""
Horizontal stepper on the ticket (client request, Dec 2026): the road from start to end.

Each lane has one main road. A ticket that takes a side road (goodwill, supplier,
credit note, rejection) shows that stage right after the last main step it reached,
so the stepper always reads left to right in the order things happened.

Pure module: the Helpdesk integration feeds it the ticket's stage log.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

from .constants import Status as S
from .constants import TicketType as T

DONE, CURRENT, TODO, SKIPPED, REJECTED = "done", "current", "todo", "skipped", "rejected"

MAIN_ROAD: dict[str, list[str]] = {
    T.SERVICE: [S.OPEN, S.REPLIED, S.ASSIGNED_TECH_CO, S.TECH_CO_REPLIED, S.VISIT_SCHEDULED, S.VISITED,
                S.JOB_EXPENSE, S.RESOLVED, S.FEEDBACK_PENDING, S.CLOSED],
    T.WARRANTY: [S.OPEN, S.MATERIAL_RECEIVED, S.UNDER_INSPECTION, S.READY_TO_DISPATCH, S.DISPATCHED,
                 S.DELIVERED, S.FEEDBACK_PENDING, S.CLOSED],
}

# Short names so ten steps fit across a laptop screen; the full stage name goes in the tooltip.
SHORT_LABELS = {
    S.ASSIGNED_TECH_CO: "Tech Coordinator",
    S.TECH_CO_REPLIED: "Tech Co Replied",
    S.FEEDBACK_PENDING: "Feedback",
    S.MATERIAL_RECEIVED: "Received",
    S.UNDER_INSPECTION: "Inspection",
    S.READY_TO_DISPATCH: "Ready",
    S.GOODWILL_PENDING: "Goodwill",
    S.CREDIT_NOTE_PENDING: "Credit Note",
}


@dataclass(frozen=True)
class Move:
    """One line of the ticket's stage log."""

    stage: str
    by: str
    at: dt.datetime | None


@dataclass(frozen=True)
class Step:
    stage: str
    label: str
    state: str
    by: str = ""
    at: dt.datetime | None = None


def label(stage: str) -> str:
    return SHORT_LABELS.get(stage, stage)


def steps(ticket_type: str, current: str, moves: list[Move]) -> list[Step]:
    """The steps to draw for a ticket on `current`, given its stage log (oldest first)."""
    road = list(MAIN_ROAD.get(ticket_type, []))
    if not road:
        return []
    last_seen = {m.stage: m for m in moves}   # a stage reached twice (second visit) shows its latest move

    if current not in road:
        # Side road or Draft: place it after the furthest main step reached so far.
        reached = [road.index(m.stage) for m in moves if m.stage in road and m.stage != current]
        road.insert(max(reached) + 1 if reached else 0, current)
    here = road.index(current)
    if current == S.REJECTED:
        road = road[: here + 1]   # nothing comes after a rejection

    out = []
    for i, stage in enumerate(road):
        move = last_seen.get(stage)
        if i < here:
            state = DONE if move else SKIPPED
        elif i == here:
            state = REJECTED if stage == S.REJECTED else DONE if stage == S.CLOSED else CURRENT
        else:
            state, move = TODO, None   # a later step reached before (e.g. before a re-visit) is to do again
        out.append(Step(stage, label(stage), state, move.by if move else "", move.at if move else None))
    return out
