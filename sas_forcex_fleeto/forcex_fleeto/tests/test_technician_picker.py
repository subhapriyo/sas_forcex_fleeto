"""Client ask, 31-Dec-2026: the technician dropdown on a booking reads name first, then ID and email."""

import json
import os
import shutil
import subprocess
import unittest

import frappe
from unittest.mock import patch

from frappe.tests import IntegrationTestCase

from sas_forcex_fleeto.forcex_fleeto.doctype.fx_technician_booking import fx_technician_booking as booking

_MODULE = os.path.dirname(os.path.dirname(__file__))
IGNORE_TEST_RECORD_DEPENDENCIES = []


class TestTechnicianQuery(IntegrationTestCase):
    def test_rows_keep_the_standard_order_and_add_the_email(self):
        found = [("EMP-2", "Bipin"), ("EMP-1", "Asha")]
        people = [{"name": "EMP-1", "employee_name": "Asha", "user_id": None,
                   "company_email": "asha@work.test", "personal_email": "asha@home.test"},
                  {"name": "EMP-2", "employee_name": "Bipin", "user_id": None,
                   "company_email": None, "personal_email": None}]
        with patch.object(booking, "search_widget", return_value=found) as search, \
             patch.object(booking.frappe, "get_list", return_value=[booking.frappe._dict(p) for p in people]):
            rows = booking.technician_query("Employee", "a", "name", 0, 10)
        self.assertEqual(rows, [("EMP-2", "Bipin"), ("EMP-1", "Asha\nasha@work.test")])
        self.assertEqual(search.call_args.args[:2], ("Employee", "a"))


_HARNESS = r"""
const fs = require("fs"), vm = require("vm");
let handlers; const queries = {};
const esc = (s) => String(s).replace(/</g, "&lt;");
const frappe = { ui: { form: { on: (dt, h) => { handlers = h; } } }, utils: { escape_html: esc } };
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), vm.createContext({ frappe, __: (s) => s }));
const control = { merge_duplicates: (rows) => rows };
const frm = {
	doc: {},
	get_field: (name) => (name === "technician" ? control : undefined),
	set_query: (name, fn) => { queries[name] = fn(); },
};
handlers.refresh(frm);
handlers.refresh(frm);
console.log(JSON.stringify({ query: (queries.technician || {}).query, rows: control.merge_duplicates([
	{ value: "EMP-1", label: "EMP-1", description: "Asha <A>\nasha@work.test" },
	{ value: "EMP-2", label: "EMP-2", description: "Bipin" },
	{ value: "advanced_search__link_option", html: "Advanced" },
]) }));
"""


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class TestTechnicianDropdown(unittest.TestCase):
    def test_name_is_the_first_line_and_the_value_stays_the_employee_id(self):
        path = os.path.join(_MODULE, "doctype", "fx_technician_booking", "fx_technician_booking.js")
        out = subprocess.run(["node", "-e", _HARNESS, path], capture_output=True, text=True, timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        result = json.loads(out.stdout)
        self.assertTrue(result["query"].endswith(".technician_query"))
        first, second, other = result["rows"]
        self.assertEqual((first["value"], first["label"], first["description"]), ("EMP-1", "EMP-1", ""))
        self.assertEqual(first["html"], '<strong>Asha &lt;A></strong><br><span class="small">EMP-1, asha@work.test</span>')
        self.assertEqual(second["html"], '<strong>Bipin</strong><br><span class="small">EMP-2</span>')
        self.assertEqual(other["html"], "Advanced")


_SUMMARY_HARNESS = r"""
const fs = require("fs"), vm = require("vm");
const frappe = { ui: { form: { on: () => {} } }, utils: { escape_html: (s) => String(s).replace(/</g, "&lt;") } };
const context = vm.createContext({ frappe, __: (s) => s });
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), context);
console.log(context.summary_html({ subject: "<b>x", raised_by: "a.very.long.name@example.com" }));
"""


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class TestTicketSummaryBox(unittest.TestCase):
    def test_long_values_wrap_inside_the_box(self):
        path = os.path.join(_MODULE, "doctype", "fx_technician_booking", "fx_technician_booking.js")
        out = subprocess.run(["node", "-e", _SUMMARY_HARNESS, path], capture_output=True, text=True, timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(out.stdout.count("overflow-wrap:anywhere"), 2)  # once for each value shown
        self.assertIn("a.very.long.name<wbr>@example.com", out.stdout)  # an email breaks at the @ first
        self.assertIn("&lt;b>x", out.stdout)  # values are still escaped


_LINK_HARNESS = r"""
const fs = require("fs"), vm = require("vm");
let handlers, redrawn = [];
const df = {};
const frappe = {
	ui: { form: { on: (dt, h) => { handlers = h; } } },
	meta: { get_docfield: (dt, name) => (name === "ticket_no" ? df : undefined) },
	utils: { escape_html: (s) => String(s) },
};
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), vm.createContext({ frappe, __: (s) => s }));
handlers.refresh({ doc: {}, get_field: () => undefined, set_query: () => {}, refresh_field: (f) => redrawn.push(f) });
console.log(JSON.stringify({ link: df.formatter("0022"), empty: df.formatter(""), redrawn }));
"""


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class TestTicketNoIsALink(unittest.TestCase):
    def test_ticket_no_opens_the_ticket_in_a_new_tab(self):
        path = os.path.join(_MODULE, "doctype", "fx_technician_booking", "fx_technician_booking.js")
        out = subprocess.run(["node", "-e", _LINK_HARNESS, path], capture_output=True, text=True, timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        result = json.loads(out.stdout)
        self.assertIn('href="/helpdesk/tickets/0022"', result["link"])
        self.assertIn('target="_blank"', result["link"])  # a half-filled booking must stay open
        self.assertEqual((result["empty"], result["redrawn"]), ("", ["ticket_no"]))


_NAME_HARNESS = r"""
const fs = require("fs"), vm = require("vm");
let handlers;
const df = {}, shown = [], hidden = {};
const frappe = {
	ui: { form: { on: (dt, h) => { handlers = h; } } },
	meta: { get_docfield: (dt, name) => (name === "technician" ? df : undefined) },
	utils: { escape_html: (s) => String(s) },
	db: { get_value: async () => ({ message: { employee_name: "Amit Das" } }) },
};
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), vm.createContext({ frappe, __: (s) => s }));
const control = { set_link_title: () => {}, translate_and_set_input_value: (text, value) => shown.push([text, value]) };
handlers.refresh({
	doc: {}, set_query: () => {}, refresh_field: () => {},
	get_field: (f) => (f === "technician" ? control : undefined),
	toggle_display: (f, show) => { hidden[f] = !show; },
});
control.set_link_title("HR-EMP-00001").then(() => console.log(JSON.stringify({
	shown, hidden, read_only: df.formatter("HR-EMP-00001", df, {}, { technician_name: "Amit Das" }),
})));
"""


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class TestTechnicianShownByName(unittest.TestCase):
    def test_the_field_shows_the_name_and_keeps_the_id_as_its_value(self):
        path = os.path.join(_MODULE, "doctype", "fx_technician_booking", "fx_technician_booking.js")
        out = subprocess.run(["node", "-e", _NAME_HARNESS, path], capture_output=True, text=True, timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        result = json.loads(out.stdout)
        self.assertEqual(result["shown"], [["Amit Das", "HR-EMP-00001"]])
        self.assertEqual(result["read_only"], "Amit Das")
        self.assertTrue(result["hidden"]["technician_name"])  # otherwise the name appears twice


class TestTechnicianIdColumnIsRemoved(unittest.TestCase):
    """A saved list setting overrides the DocType, so a site that has one needs it cleaned."""

    def setUp(self):
        # Undone straight away: a later test that commits would otherwise save this sample list
        frappe.db.savepoint("fx_saved_list")
        self.addCleanup(frappe.clear_cache)
        self.addCleanup(frappe.db.rollback, save_point="fx_saved_list")

    def test_the_patch_drops_only_the_id_column(self):
        from sas_forcex_fleeto.forcex_fleeto.patches import list_technician_by_name

        dt = "FX Technician Booking"
        if not frappe.db.exists("List View Settings", dt):
            frappe.get_doc({"doctype": "List View Settings", "name": dt}).db_insert()
        columns = [{"fieldname": f} for f in ("serial_no", "technician", "technician_name")]
        frappe.db.set_value("List View Settings", dt, "fields", json.dumps(columns))
        # db_insert, because the usual helper commits and would leave this sample data on the site
        frappe.get_doc({"doctype": "Property Setter", "name": f"{dt}-technician-in_list_view", "doc_type": dt,
                        "doctype_or_field": "DocField", "field_name": "technician", "property": "in_list_view",
                        "value": "1", "property_type": "Check"}).db_insert()
        frappe.clear_cache(doctype=dt)

        list_technician_by_name.execute()

        saved = json.loads(frappe.db.get_value("List View Settings", dt, "fields"))
        self.assertEqual([c["fieldname"] for c in saved], ["serial_no", "technician_name"])
        self.assertFalse(frappe.get_meta(dt).get_field("technician").in_list_view)
