"""Two small additions to the ForceX Helpdesk page (/helpdesk), made in after_request.

1. crypto.randomUUID fallback (every visitor).
   Browsers only offer crypto.randomUUID on https (or localhost). Helpdesk calls it when a
   comment is posted, so on a plain-http site the Comment button silently did nothing.
   A tiny inline script in <head> supplies it from crypto.getRandomValues, which http pages
   do have. On https the browser's own function is kept. Real fix: serve the site on https.

2. "All tickets (full details)" sidebar link to the Desk's HD Ticket list (Desk users only;
   portal customers cannot open the Desk). public/js/helpdesk_desk_link.js draws it.

Helpdesk's page is a built Vue app with no hook for extra scripts, hence the response rewrite.
The HTML change is a pure function (add_page_scripts) so it is unit-tested without a site.
Never raises: a failure only means the page is served as Helpdesk built it.

hooks.py: after_request
"""

from __future__ import annotations

import logging

import frappe

_log = logging.getLogger(__name__)

SCRIPT_URL = "/assets/sas_forcex_fleeto/js/helpdesk_desk_link.js"
UUID_MARK = "fx-random-uuid"  # id of the inline <script>; also how we spot it is already there

_LINK_TAG = f'<script src="{SCRIPT_URL}" defer></script>'
# RFC 4122 version-4 UUID from 16 random bytes (same shape as the browser's own randomUUID)
_UUID_TAG = (
    f'<script id="{UUID_MARK}">(function(c){{if(!c||typeof c.randomUUID==="function"||!c.getRandomValues)return;'
    'c.randomUUID=function(){var b=c.getRandomValues(new Uint8Array(16));b[6]=(b[6]&15)|64;b[8]=(b[8]&63)|128;'
    'var h="";for(var i=0;i<16;i++)h+=(b[i]+256).toString(16).slice(1);'
    'return h.slice(0,8)+"-"+h.slice(8,12)+"-"+h.slice(12,16)+"-"+h.slice(16,20)+"-"+h.slice(20);};'
    "})(window.crypto);</script>"
)


# ---------------------------------------------------------------- pure helpers (unit-tested)
def is_helpdesk_path(path: str) -> bool:
    """/helpdesk and everything under it; not look-alikes such as /helpdesks."""
    return path == "/helpdesk" or path.startswith("/helpdesk/")


def add_page_scripts(html: str, desk_user: bool) -> str:
    """The page with the fallback (always) and the sidebar link (Desk users). Adding twice is a no-op."""
    if UUID_MARK not in html and "<head>" in html:
        html = html.replace("<head>", "<head>" + _UUID_TAG, 1)  # first in <head>: before Helpdesk's scripts
    if desk_user and SCRIPT_URL not in html and "</body>" in html:
        html = html.replace("</body>", _LINK_TAG + "</body>", 1)
    return html


# ---------------------------------------------------------------- Frappe hook
def after_request(response, request):
    try:
        if not is_helpdesk_path(getattr(request, "path", "") or ""):
            return
        if response is None or response.direct_passthrough or response.mimetype != "text/html":
            return
        html = response.get_data(as_text=True)
        new = add_page_scripts(html, desk_user=_desk_user())
        if new != html:
            response.set_data(new)
    except Exception:
        _log.exception("Could not add the Helpdesk page scripts to %s", getattr(request, "path", "?"))


def _desk_user() -> bool:
    """Signed in as a System User (can open the Desk), not Guest or a portal customer."""
    user = frappe.session.user if getattr(frappe.local, "session", None) else "Guest"
    return user != "Guest" and frappe.db.get_value("User", user, "user_type") == "System User"
