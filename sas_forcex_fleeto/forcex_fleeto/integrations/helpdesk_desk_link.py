"""Two small additions to the ForceX Helpdesk page (/helpdesk), made in after_request.

1. crypto.randomUUID for sites served over plain http (every visitor).
   Browsers only offer crypto.randomUUID on https (or localhost). Helpdesk calls it when
   a comment is posted, so on an http site the Comment button silently does nothing
   ("TypeError: crypto.randomUUID is not a function"). A tiny inline script in <head>
   supplies it from crypto.getRandomValues, which http pages do have. On https the
   browser's own function is kept. The real fix is serving the site over https.

2. A "All tickets (full details)" sidebar link to the Desk's HD Ticket list (Desk users only;
   portal customers cannot open the Desk). public/js/helpdesk_desk_link.js adds it and
   puts it back whenever Helpdesk redraws the sidebar.

Helpdesk's page (helpdesk/www/helpdesk/index.html) is a built Vue app with no hook for
extra scripts, hence the response rewrite. Never raises: a failure only means the page
is served as Helpdesk built it.

hooks.py: after_request
"""

from __future__ import annotations

import logging

import frappe

_log = logging.getLogger(__name__)
SCRIPT_URL = "/assets/sas_forcex_fleeto/js/helpdesk_desk_link.js"
_LINK_TAG = f'<script src="{SCRIPT_URL}" defer></script>'
_UUID_MARK = "fx-random-uuid"
_UUID_TAG = (
    f'<script id="{_UUID_MARK}">(function(c){{if(!c||typeof c.randomUUID==="function"||!c.getRandomValues)return;'
    'c.randomUUID=function(){var b=c.getRandomValues(new Uint8Array(16));b[6]=(b[6]&15)|64;b[8]=(b[8]&63)|128;'
    'var h="";for(var i=0;i<16;i++)h+=(b[i]+256).toString(16).slice(1);'
    'return h.slice(0,8)+"-"+h.slice(8,12)+"-"+h.slice(12,16)+"-"+h.slice(16,20)+"-"+h.slice(20);};'
    "})(window.crypto);</script>"
)


def after_request(response, request):
    try:
        path = getattr(request, "path", "") or ""
        if not (path == "/helpdesk" or path.startswith("/helpdesk/")):
            return
        if response is None or response.direct_passthrough or response.mimetype != "text/html":
            return
        html = response.get_data(as_text=True)
        changed = False
        if _UUID_MARK not in html and "<head>" in html:
            html = html.replace("<head>", "<head>" + _UUID_TAG, 1)
            changed = True
        if _desk_user() and SCRIPT_URL not in html and "</body>" in html:
            html = html.replace("</body>", _LINK_TAG + "</body>", 1)
            changed = True
        if changed:
            response.set_data(html)
    except Exception:
        _log.exception("Could not add the Helpdesk page scripts to %s", getattr(request, "path", "?"))


def _desk_user() -> bool:
    user = frappe.session.user if getattr(frappe.local, "session", None) else "Guest"
    return user != "Guest" and frappe.db.get_value("User", user, "user_type") == "System User"
