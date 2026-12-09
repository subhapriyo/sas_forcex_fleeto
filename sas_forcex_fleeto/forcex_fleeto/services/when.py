"""How FLEETO writes dates and times for people: "Thu, Nov 5, 2026 4:32 PM" (client, 9 Dec),
the same style as Helpdesk's own tooltips. One place, so every message and screen matches.

Pure module (no Frappe). English names on purpose: %a / %b would follow the server's locale.
"""

from __future__ import annotations

import datetime as dt

_DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def day(d: dt.date | None) -> str:
    """Thu, Nov 5, 2026"""
    if not d:
        return ""
    return f"{_DAYS[d.weekday()]}, {_MONTHS[d.month - 1]} {d.day}, {d.year}"


def clock(t: dt.time | dt.datetime | None) -> str:
    """4:32 PM (12-hour clock, no leading zero)"""
    if t is None:
        return ""
    return f"{(t.hour % 12) or 12}:{t.minute:02d} {'PM' if t.hour >= 12 else 'AM'}"


def stamp(at: dt.datetime | None) -> str:
    """Thu, Nov 5, 2026 4:32 PM"""
    return f"{day(at)} {clock(at)}" if at else ""
