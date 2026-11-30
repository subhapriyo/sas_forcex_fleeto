"""helpdesk.setup() against a real site (it runs after every migrate).

Guards the two things that broke once: the New Ticket template must keep rows a site
added, and both Helpdesk pages must get the FLEETO button script.
"""

import frappe
from frappe.tests import IntegrationTestCase

from sas_forcex_fleeto.forcex_fleeto.integrations import helpdesk as hd


class TestHelpdeskSetup(IntegrationTestCase):
    def _template_fields(self):
        name = frappe.db.get_value("HD Ticket Template", {"name": "Default"}) or frappe.db.get_value("HD Ticket Template", {})
        return name, [r.fieldname for r in frappe.get_doc("HD Ticket Template", name).fields]

    def test_setup_keeps_rows_the_site_added(self):
        name, before = self._template_fields()
        extra = next((f for f in before if f not in hd.TEMPLATE_FIELDS), None)
        for candidate in ("agent_group", "contact", "fx_component_serial_no", "opening_date"):
            if extra:
                break
            tpl = frappe.get_doc("HD Ticket Template", name)
            tpl.append("fields", {"fieldname": candidate})
            try:  # Helpdesk refuses some core fields; take the first one it accepts
                tpl.save(ignore_permissions=True)
                extra = candidate
            except frappe.ValidationError:
                frappe.clear_messages()
        self.assertTrue(extra, "no extra row could be added to the template")
        hd.setup()
        _, after = self._template_fields()
        self.assertIn(extra, after)
        self.assertEqual(after[: len(hd.TEMPLATE_FIELDS)], hd.TEMPLATE_FIELDS)

    def test_setup_puts_the_script_on_both_pages(self):
        hd.setup()
        flags = sorted(
            frappe.db.get_value("HD Form Script", r["name"], "apply_on_new_page") for r in hd.form_script_records()
        )
        self.assertEqual(flags, [0, 1])

    def test_setup_twice_is_harmless(self):
        hd.setup()
        hd.setup()
        _, after = self._template_fields()
        self.assertEqual(len(after), len(set(after)))  # no duplicated rows
