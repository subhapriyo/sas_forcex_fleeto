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
# Steps that are not stages: the ticket being created, and case II's resolve without a visit.
CREATED, NO_VISIT = "Created", "Resolved without visit"

MAIN_ROAD: dict[str, list[str]] = {
    # Client's steps (review sheet F, confirmed 9 Dec). Job Expense is a stage but not a step:
    # a ticket waiting on its expense shows under Visited.
    T.SERVICE: [S.OPEN, S.REPLIED, S.ASSIGNED_TECH_CO, S.TECH_CO_REPLIED, S.VISIT_SCHEDULED, S.VISITED,
                S.RESOLVED, S.FEEDBACK_PENDING, S.CLOSED],
    T.WARRANTY: [S.OPEN, S.MATERIAL_RECEIVED, S.UNDER_INSPECTION, S.READY_TO_DISPATCH, S.DISPATCHED,
                 S.DELIVERED, S.FEEDBACK_PENDING, S.CLOSED],
}

# Step names: the client's words from review sheet F (9 Dec) for the service lane, short names
# for the rest so the steps fit across a laptop screen. The full stage name goes in the tooltip.
SHORT_LABELS = {
    S.REPLIED: "First Response",
    S.ASSIGNED_TECH_CO: "Tech Co Assign",
    S.TECH_CO_REPLIED: "First Response (Tech Co)",
    NO_VISIT: "Resolve without visit",
    S.CLOSED: "Close",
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


# A service visit is a round of these steps; a second visit (review sheet F, case III) is a second round.
VISIT_ROUND = (S.VISIT_SCHEDULED, S.VISITED)


def visits_from_bookings(statuses: list[str]) -> int:
    """Visits a ticket's bookings stand for: each finished one, plus one for any still open
    (a rebooked slot is the same visit). Cancelled and blocked time are not visits."""
    done = sum(1 for s in statuses if s == "Done")
    return done + (1 if any(s in ("Assigned", "In Progress") for s in statuses) else 0)


def steps(ticket_type: str, current: str, moves: list[Move], created: Move | None = None,
          visits_on_record: int = 0) -> list[Step]:
    """The steps to draw for a ticket on `current`, given its stage log (oldest first).

    `created` (who opened the ticket, when) fills the first step. Review sheet F, service lane:
    case II (resolved without a visit) shows one "Resolved without visit" step; case III
    (visited again) shows each visit as its own round, each with its own who and when.
    `visits_on_record` (the ticket's bookings) covers older tickets whose log missed the visit.
    """
    road = MAIN_ROAD.get(ticket_type)
    if not road:
        return []

    # Each move lands on a key: (stage, visit round); round 0 for stages outside a visit.
    rounds, seen = 0, {}
    for m in moves:
        if m.stage == S.VISIT_SCHEDULED:
            rounds += 1
        key = (m.stage, max(rounds, 1)) if m.stage in VISIT_ROUND else (m.stage, 0)
        seen[key] = m   # the same key reached again (unhappy customer) shows its latest move
    rounds = max(rounds, visits_on_record)
    # Only while the ticket sits at Resolved or later: sent back to the Tech Co, a visit may still come.
    resolved_without_visit = (ticket_type == T.SERVICE and not rounds
                              and current in (S.RESOLVED, S.FEEDBACK_PENDING, S.CLOSED))

    keys = [(CREATED, 0)]
    for stage in road:
        if stage == S.VISIT_SCHEDULED and resolved_without_visit:
            keys.append((NO_VISIT, 0))
            seen[(NO_VISIT, 0)] = seen.get((S.RESOLVED, 0))
        elif stage == S.VISIT_SCHEDULED:
            # Round by round: Visit Scheduled, Visited, Visit Scheduled (2), Visited (2) ...
            keys += [(s, n) for n in range(1, max(rounds, 1) + 1) for s in VISIT_ROUND]
        elif stage not in VISIT_ROUND:
            keys.append((stage, 0))
    if created:
        seen[(CREATED, 0)] = created

    if current == S.DRAFT:
        here_key = (CREATED, 0)
    elif current == S.JOB_EXPENSE and ticket_type == T.SERVICE:
        here_key = (S.VISITED, max(rounds, 1))   # waiting on the visit's expense: still at Visited
    elif current in VISIT_ROUND:
        here_key = (current, max(rounds, 1))
    else:
        here_key = (current, 0)
    if here_key not in keys:
        # Side road (goodwill, rejection ...): place it after the furthest main step reached so far.
        reached = [keys.index(k) for k in seen if k in keys and k != here_key and k[0] != CREATED]
        keys.insert(max(reached) + 1 if reached else 1, here_key)
    here = keys.index(here_key)
    if current == S.REJECTED:
        keys = keys[: here + 1]   # nothing comes after a rejection

    out = []
    for i, (stage, n) in enumerate(keys):
        move = seen.get((stage, n))
        if i < here:
            # The service lane never jumps a step (case II has its own step), so a step behind the
            # ticket with no log line was done before the log was kept: done, who and when unknown.
            state = DONE if move or ticket_type == T.SERVICE else SKIPPED
        elif i == here:
            state = REJECTED if stage == S.REJECTED else DONE if stage == S.CLOSED else CURRENT
        else:
            state, move = TODO, None   # a later step reached before (unhappy customer) is to do again
        text = label(stage) + (f" ({n})" if n > 1 else "")
        out.append(Step(stage, text, state, move.by if move else "", move.at if move else None))
    return out
