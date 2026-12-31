"""Address for a GPS position, from OpenStreetMap's Nominatim service (no key, light use only:
https://operations.osmfoundation.org/policies/nominatim/). The coordinates leave this server."""

import frappe
import requests
from frappe import _
from frappe.utils import flt

LOOKUP_URL = "https://nominatim.openstreetmap.org/reverse"


@frappe.whitelist()
def reverse_geocode(lat: float, lng: float) -> str:
    frappe.has_permission("FX Job Card", "write", throw=True)
    lat, lng = flt(lat), flt(lng)
    if not (-90 <= lat <= 90 and -180 <= lng <= 180):
        frappe.throw(_("Not a valid position"))
    try:
        reply = requests.get(LOOKUP_URL, params={"format": "jsonv2", "lat": lat, "lon": lng},
                             headers={"User-Agent": "ForceX-Fleeto/1.0"}, timeout=10)
        reply.raise_for_status()
        return reply.json().get("display_name") or ""
    except (requests.RequestException, ValueError):
        # The position is what matters for proof of visit; a missing address must not block it
        frappe.log_error(title="Address lookup failed")
        return ""
