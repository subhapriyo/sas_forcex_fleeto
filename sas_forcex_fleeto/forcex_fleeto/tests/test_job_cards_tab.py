"""Client ask, 31-Dec-2026: a Job Cards tab listing the cards of a vehicle, an HD Customer or a
service engineer."""

import json
import shutil
import subprocess
import unittest

import frappe
from frappe.tests import IntegrationTestCase

IGNORE_TEST_RECORD_DEPENDENCIES = []

TABS = {
    "FX Vehicle Registry": ("tab_job_cards", "job_cards_html"),
    "HD Customer": ("fx_job_cards_tab", "fx_job_cards_html"),
    "Employee": ("fx_job_cards_tab", "fx_job_cards_html"),
}

# runs the real script with just enough of Frappe around it
HARNESS = """
const calls = [], handlers = {};
global.__ = (s) => s;
global.frappe = {
  ui: {form: {on: (dt, h) => (handlers[dt] = h)}},
  utils: {escape_html: (s) => s.replace(/</g, "&lt;"), get_form_link: (dt, n) => `/desk/${dt}/${n}`},
  datetime: {str_to_user: (s) => s}, model: {can_read: () => true},
  db: {get_list: async (dt, args) => { calls.push({dt, ...args}); return dt === "FX Job Card"
    ? [{name: "abc", job_card_no: "0007", ticket_no: "12", chassis_no: "<CH>", technician_name: "Amit", docstatus: 1}]
    : [{job_card: "abc", grand_total: 100}]; }},
};
require(process.argv[1]);
(async () => {
  const out = {};
  for (const [dt, html] of [["FX Vehicle Registry", "job_cards_html"], ["HD Customer", "fx_job_cards_html"],
                            ["Employee", "fx_job_cards_html"]]) {
    let shown = "";
    const frm = {doctype: dt, doc: {name: "X"}, is_new: () => false,
      get_field: (f) => f === html ? {$wrapper: {html: (h) => (shown = h)}} : null};
    await handlers[dt].refresh(frm);
    out[dt] = shown;
  }
  console.log(JSON.stringify({out, calls}));
})();
"""


class TestJobCardsTab(IntegrationTestCase):
    def test_each_form_has_the_tab(self):
        for doctype, (tab, html) in TABS.items():
            with self.subTest(doctype=doctype):
                meta = frappe.get_meta(doctype, cached=False)
                names = [f.fieldname for f in meta.fields]
                self.assertEqual(meta.get_field(tab).fieldtype, "Tab Break")
                self.assertEqual(meta.get_field(html).fieldtype, "HTML")
                self.assertEqual(names.index(html) > names.index(tab), True)

    @unittest.skipUnless(shutil.which("node"), "node is not on PATH")
    def test_the_grid_lists_the_cards_of_that_record(self):
        script = frappe.get_app_path("sas_forcex_fleeto", "public", "js", "fx_job_cards_tab.js")
        done = subprocess.run(["node", "-e", HARNESS, script], capture_output=True, text=True, check=True)
        result = json.loads(done.stdout)
        cards = [c for c in result["calls"] if c["dt"] == "FX Job Card"]
        self.assertEqual([c["or_filters"] for c in cards], [
            [["vehicle", "=", "X"], ["chassis_no", "=", "X"]],
            [["hd_customer", "=", "X"]],
            [["technician", "=", "X"]],
        ])
        vehicle, engineer = result["out"]["FX Vehicle Registry"], result["out"]["Employee"]
        for text in ("0007", "/desk/FX Job Card/abc", "Amit", "Submitted", "100"):
            self.assertIn(text, vehicle)
        # each page leaves out the column that would only repeat itself
        self.assertNotIn("Chassis No", vehicle)
        self.assertNotIn("Service Engineer", engineer)
        self.assertIn("&lt;CH>", engineer)

    def test_on_employee_it_sits_just_before_exit(self):
        fields = frappe.get_meta("Employee", cached=False).fields
        tabs = [f.fieldname for f in fields if f.fieldtype == "Tab Break"]
        self.assertEqual(tabs[tabs.index("exit") - 1], "fx_job_cards_tab")
        # the tab holds its own grid only, not fields that belonged to Joining
        names = [f.fieldname for f in fields]
        self.assertEqual(names[names.index("fx_job_cards_tab") + 1:names.index("exit")], ["fx_job_cards_html"])

    def test_the_script_is_loaded_on_desk(self):
        self.assertIn("/assets/sas_forcex_fleeto/js/fx_job_cards_tab.js", frappe.get_hooks("app_include_js"))
