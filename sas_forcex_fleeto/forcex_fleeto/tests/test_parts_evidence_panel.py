"""The "Parts & evidence" panel's JS (public/js/fleeto_helpdesk.js), read as a plain string -
no site needed, same convention as test_helpdesk_screens.py's FORM_SCRIPT checks.

    bench --site <site> run-tests --module sas_forcex_fleeto.forcex_fleeto.tests.test_parts_evidence_panel
"""

import os
import unittest


def _panel_js() -> str:
    # tests/ -> forcex_fleeto/ -> sas_forcex_fleeto/ (app root) -> public/js/fleeto_helpdesk.js,
    # same three-dirname-up path integrations/helpdesk_desk_link.py:script_version() uses.
    root = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
    path = os.path.join(root, "public", "js", "fleeto_helpdesk.js")
    with open(path, encoding="utf-8") as f:
        return f.read()


class TestAddPartOverrideReason(unittest.TestCase):
    """Bug found live, 16-Dec-2026: integrations/helpdesk.py:add_part() accepts an
    override_reason (needed whenever the serial isn't on the vehicle in Konnect -
    _match_and_warranty() throws without one), but the panel never collected or sent it -
    there was no way to add such a part from Helpdesk at all."""

    def setUp(self):
        self.js = _panel_js()

    def test_panel_has_an_override_reason_input(self):
        self.assertIn("override", self.js.lower())
        self.assertIn('placeholder:', self.js)

    def test_add_part_call_sends_override_reason(self):
        add_part_call = self.js[self.js.index('act("add_part"'):self.js.index('act("add_part"') + 400]
        self.assertIn("override_reason", add_part_call)
