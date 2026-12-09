"""
Field-technician calendar (Screen 3) — pure overlap maths.

The DB-level guarantee against double booking lives in the DocType
controller (row lock); this module answers "would this clash?" so the
calendar UI and the server share one definition of "busy".
"""

from __future__ import annotations

import calendar
import datetime as dt
from dataclasses import dataclass

from . import when

# Statuses that occupy the technician. "Blocked" = transit / leave / training.
BUSY_STATUSES = {"Assigned", "In Progress", "Blocked"}


@dataclass
class Booking:
    """One booking, as the overlap rules see it."""

    technician: str
    day: dt.date
    start: dt.time
    end: dt.time
    ticket: str = ""
    status: str = "Assigned"
    name: str = ""   # the booking record's name; identifies "this same booking" when it is edited


@dataclass(frozen=True)
class Slot:
    start: dt.time
    end: dt.time

    @property
    def label(self) -> str:
        return f"{when.clock(self.start)} - {when.clock(self.end)}"


# Standard roster columns from the SOW prototype. Override in FX Service Settings.
DEFAULT_SLOTS = [
    Slot(dt.time(9, 0), dt.time(11, 0)),
    Slot(dt.time(11, 30), dt.time(13, 30)),
    Slot(dt.time(14, 30), dt.time(16, 30)),
    Slot(dt.time(17, 0), dt.time(19, 0)),
]


def validate_booking(b: Booking) -> None:
    if b.end <= b.start:
        raise ValueError(f"Booking end {b.end} must be after start {b.start}")


def check_not_in_past(b: Booking, now: dt.datetime) -> None:
    """Refuse a booking that starts before the current minute (client rule, Dec 2026).

    Seconds are dropped so the minute the coordinator is in still counts as "now".
    """
    if dt.datetime.combine(b.day, b.start) < now.replace(second=0, microsecond=0):
        raise ValueError(f"{when.day(b.day)} {when.clock(b.start)} has already passed. "
                         "Pick a later time or another day.")


def overlaps(a: Booking, b: Booking) -> bool:
    """Half-open intervals: 09-11 and 11-13 do NOT overlap."""
    return a.technician == b.technician and a.day == b.day and a.start < b.end and b.start < a.end


def find_conflicts(new: Booking, existing: list[Booking]) -> list[Booking]:
    """Busy bookings that overlap `new`. The booking being edited (same name) never clashes with itself."""
    validate_booking(new)
    return [
        e for e in existing
        if e.status in BUSY_STATUSES
        and not (new.name and e.name == new.name)  # the booking being edited is not its own clash
        and overlaps(new, e)
    ]


def free_slots(technician: str, day: dt.date, existing: list[Booking],
               slots: list[Slot] = DEFAULT_SLOTS) -> list[Slot]:
    """Slots still open for one technician — feeds the green 'AVAILABLE' cells."""
    probe = lambda s: Booking(technician, day, s.start, s.end)  # noqa: E731
    return [s for s in slots if not find_conflicts(probe(s), existing)]


@dataclass
class Cell:
    """One roster slot for one technician on the Technician Board."""

    slot: Slot
    bookings: list[Booking]   # every booking touching the slot, cancelled/done included

    @property
    def free(self) -> bool:
        return not any(b.status in BUSY_STATUSES for b in self.bookings)


def day_board(technicians: list[str], day: dt.date, bookings: list[Booking],
              slots: list[Slot] = DEFAULT_SLOTS) -> dict[str, list[Cell]]:
    """{technician: [Cell per slot]} for one day, technicians in the order given.

    A booking appears in every slot it overlaps, so a 12:00-15:00 job shows in
    both the 11:30 and the 14:30 column; the same overlap rule as the conflict check.
    """
    board = {}
    for tech in technicians:
        mine = [b for b in bookings if b.technician == tech and b.day == day]
        board[tech] = [Cell(s, [b for b in mine if b.start < s.end and s.start < b.end]) for s in slots]
    return board


# ---------------------------------------------------------------------------
# Calendar views of the Technician Board: Day, Week, Month (client request, Dec 2026).
# Weeks run Monday to Sunday, as in Outlook with an Indian locale.
VIEWS = ("day", "week", "month")


def _check_view(view: str) -> None:
    if view not in VIEWS:
        raise ValueError(f"Unknown calendar view {view!r}; use one of {', '.join(VIEWS)}")


def view_range(view: str, day: dt.date) -> tuple[dt.date, dt.date]:
    """First and last date shown by a view that contains `day`.

    The month view is a grid of whole weeks, so it starts on the Monday on or before
    the 1st and ends on the Sunday on or after the last day, like a printed calendar.
    """
    _check_view(view)
    if view == "day":
        return day, day
    if view == "week":
        monday = day - dt.timedelta(days=day.weekday())
        return monday, monday + dt.timedelta(days=6)
    first = day.replace(day=1)
    last = day.replace(day=calendar.monthrange(day.year, day.month)[1])
    return first - dt.timedelta(days=first.weekday()), last + dt.timedelta(days=6 - last.weekday())


def shift_view(view: str, day: dt.date, step: int) -> dt.date:
    """The date Previous (-1) or Next (+1) lands on: a day, a week or a month away.

    A month step keeps the day of the month where it can (31 Jan → 28 Feb).
    """
    _check_view(view)
    if view == "day":
        return day + dt.timedelta(days=step)
    if view == "week":
        return day + dt.timedelta(weeks=step)
    month_index = day.year * 12 + day.month - 1 + step
    year, month = divmod(month_index, 12)
    month += 1
    return dt.date(year, month, min(day.day, calendar.monthrange(year, month)[1]))

