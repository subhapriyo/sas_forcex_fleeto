"""Client ask, 1-Jan-2027: the lists showed the ticket twice; keep Ticket No only, linked."""

import json
import os
import shutil
import subprocess
import unittest

import frappe
from frappe.tests import IntegrationTestCase

from sas_forcex_fleeto.forcex_fleeto import install

IGNORE_TEST_RECORD_DEPENDENCIES = []
DOCTYPES = ("FX Job Card", "FX Job Expense")

_HARNESS = r"""
const fs = require("fs"), vm = require("vm");
const frappe = { listview_settings: {}, utils: { escape_html: (s) => String(s).replace(/</g, "&lt;") } };
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), vm.createContext({ frappe, __: (s) => s }));
const format = frappe.listview_settings[process.argv[2]].formatters.ticket_no;
console.log(JSON.stringify([format("0005"), format("<5"), format("")]));
"""


class TestOneTicketColumn(IntegrationTestCase):
    def test_the_ticket_link_field_is_not_a_column_or_filter(self):
        for doctype in DOCTYPES:
            with self.subTest(doctype=doctype):
                meta = frappe.get_meta(doctype, cached=False)
                link = meta.get_field("ticket")
                self.assertEqual((link.in_list_view, link.in_standard_filter), (0, 0))
                self.assertEqual(meta.get_field("ticket_no").in_list_view, 1)

    def test_no_shipped_column_list_has_it(self):
        for columns in install.LIST_VIEWS.values():
            self.assertNotIn("ticket", [field for field, _label in columns])

    def test_the_patch_drops_it_from_columns_already_saved(self):
        from sas_forcex_fleeto.forcex_fleeto.patches.drop_ticket_column import execute

        for doctype in DOCTYPES:
            frappe.db.delete("List View Settings", {"name": doctype})
            frappe.get_doc({"doctype": "List View Settings", "name": doctype, "fields": json.dumps(
                [{"fieldname": "ticket_no", "label": "Ticket No"}, {"fieldname": "ticket", "label": "Ticket"}]
            )}).insert(ignore_permissions=True)
        # saving list columns on desk leaves a Property Setter that would bring the column back
        for doctype in DOCTYPES:
            frappe.db.delete("Property Setter", {"doc_type": doctype, "field_name": "ticket"})
            frappe.get_doc({"doctype": "Property Setter", "name": f"{doctype}-ticket-in_list_view", "doc_type": doctype,
                            "doctype_or_field": "DocField", "field_name": "ticket", "property": "in_list_view",
                            "property_type": "Check", "value": "1"}).db_insert()
        execute()
        for doctype in DOCTYPES:
            self.assertFalse(frappe.get_meta(doctype, cached=False).get_field("ticket").in_list_view, doctype)
        for doctype in DOCTYPES:
            saved = frappe.db.get_value("List View Settings", doctype, "fields")
            self.assertEqual([c["fieldname"] for c in json.loads(saved)], ["ticket_no"])

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_ticket_no_in_the_list_opens_the_ticket(self):
        for doctype in DOCTYPES:
            name = frappe.scrub(doctype)
            script = os.path.join(os.path.dirname(os.path.dirname(__file__)), "doctype", name, f"{name}_list.js")
            run = subprocess.run(["node", "-e", _HARNESS, script, doctype], capture_output=True, text=True, timeout=30)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual(json.loads(run.stdout), [
                '<a href="/helpdesk/tickets/0005" title="Open ticket">0005</a>',
                '<a href="/helpdesk/tickets/%3C5" title="Open ticket">&lt;5</a>',
                "",
            ])
