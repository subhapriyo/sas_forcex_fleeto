"""Print format helpers (hooks.py: jinja methods), so prints write dates like the screens:
"Thu, Nov 5, 2026" and "Thu, Nov 5, 2026 4:32 PM" (services/when, client 9 Dec).
Prefixed fx_ so they never clash with another app's helpers.
"""

from frappe.utils import get_datetime, getdate

from sas_forcex_fleeto.forcex_fleeto.services import when


def fx_day(value) -> str:
    return when.day(getdate(value)) if value else ""


def fx_stamp(value) -> str:
    return when.stamp(get_datetime(value)) if value else ""
