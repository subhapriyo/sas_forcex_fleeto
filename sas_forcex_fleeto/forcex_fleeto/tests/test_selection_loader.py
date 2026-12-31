"""Client ask, 31-Dec-2026: when picking a value fills other fields, show a loader until they are
filled, and say so if it fails."""

import json
import os
import shutil
import subprocess
import unittest

from sas_forcex_fleeto import hooks
from sas_forcex_fleeto.forcex_fleeto.integrations import helpdesk as hd

_APP = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
_SHARED = os.path.join(_APP, "public", "js", "fx_busy.js")

_DESK_HARNESS = r"""
const fs = require("fs"), vm = require("vm");
let frozen = 0, shown = 0; const messages = [];
class ControlLink { validate_link_and_fetch(value) { return this.result || value; } }
const frappe = {
	dom: { freeze: () => { frozen++; shown++; }, unfreeze: () => frozen-- },
	msgprint: (m) => messages.push(m.indicator),
	ui: { form: { ControlLink } },
};
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), vm.createContext({ frappe, __: (s) => s, Promise }));
const link = (module, fetch_map, result) => Object.assign(new ControlLink(),
	{ frm: { meta: { module } }, fetch_map, result });
(async () => {
	const out = {};
	const step = async (name, work) => {
		shown = 0; messages.length = 0; let failed = false, value;
		try { value = await work(); } catch (e) { failed = true; }
		out[name] = { shown, frozen, messages: [...messages], failed, value };
	};
	await step("filled", () => link("ForceX FLEETO", { a: "b" }, Promise.resolve("X")).validate_link_and_fetch("X"));
	await step("broken", () => link("ForceX FLEETO", { a: "b" }, Promise.reject(new Error("down"))).validate_link_and_fetch("X"));
	await step("fills_nothing", () => link("ForceX FLEETO", {}, Promise.resolve("X")).validate_link_and_fetch("X"));
	await step("other_app", () => link("Selling", { a: "b" }, Promise.resolve("X")).validate_link_and_fetch("X"));
	await step("nothing_to_do", () => frappe.fx_busy(undefined));
	console.log(JSON.stringify(out));
})();
"""


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class TestDeskSelectionLoader(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        run = subprocess.run(["node", "-e", _DESK_HARNESS, _SHARED], capture_output=True, text=True, timeout=30)
        assert run.returncode == 0, run.stderr
        cls.out = json.loads(run.stdout)

    def test_a_pick_that_fills_fields_shows_the_loader_and_removes_it(self):
        self.assertEqual(self.out["filled"], {"shown": 1, "frozen": 0, "messages": [], "failed": False, "value": "X"})

    def test_a_failure_removes_the_loader_says_so_and_keeps_failing(self):
        # still failing matters: Frappe must not store the value as if its details had loaded
        got = self.out["broken"]
        self.assertEqual((got["frozen"], got["messages"], got["failed"]), (0, ["red"], True))

    def test_no_loader_when_nothing_is_filled_or_the_form_is_not_ours(self):
        self.assertEqual([self.out[n]["shown"] for n in ("fills_nothing", "other_app", "nothing_to_do")], [0, 0, 0])

    def test_the_shared_script_is_loaded_in_desk(self):
        self.assertIn("/assets/sas_forcex_fleeto/js/fx_busy.js", hooks.app_include_js)


_VEHICLE_HARNESS = r"""
const fs = require("fs"), vm = require("vm");
let handlers; const covered = [], log = [];
const frappe = {
	ui: { form: { on: (dt, h) => { if (dt === "FX Vehicle Registry") handlers = h; } } },
	fx_busy: (work) => { covered.push(!!(work && work.then)); return work && work.then(() => log.push("hidden")); },
	db: { get_value: () => Promise.resolve({ message: { model: "M", fx_distributor: "D", fx_cnf: "C" } }) },
	call: () => new Promise((ok) => setTimeout(() => ok({ message: [{}] }), 5)),
	model: {},
};
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), vm.createContext({ frappe, __: (s) => s, Promise, setTimeout }));
const frm = {
	doc: { model: "M", product_name: "P", dealer: "DL" }, is_new: () => true,
	set_value: () => {}, clear_table: () => {}, refresh_field: () => {}, add_child: () => log.push("row"),
};
(async () => {
	await handlers.product_name(frm);
	const product = [...log]; log.length = 0;
	await handlers.dealer(frm);
	console.log(JSON.stringify({ product, covered }));
})();
"""


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class TestVehicleRegistryLoader(unittest.TestCase):
    def test_the_loader_stays_until_the_components_are_in(self):
        path = os.path.join(_APP, "public", "js", "fx_vehicle_registry.js")
        run = subprocess.run(["node", "-e", _VEHICLE_HARNESS, path], capture_output=True, text=True, timeout=30)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(json.loads(run.stdout), {"product": ["row", "hidden"], "covered": [True, True]})


_PORTAL_HARNESS = r"""
const vm = require("vm");
let box = null; const errors = [];
const element = () => ({ style: {}, appendChild() {}, animate() {}, remove() { box = null; } });
const document = { createElement: element, body: { appendChild: (e) => { box = e; } } };
const context = vm.createContext({ document, Promise, setTimeout, clearTimeout });
vm.runInContext(process.argv[1], context);
const toast = { error: (m) => errors.push(m) };
(async () => {
	const work = context.fxBusy(Promise.resolve(1), toast, "no");
	const during = !!box; await work; const after = !!box;
	await context.fxBusy(Promise.reject(new Error("down")), toast, "Could not load").catch(() => {});
	console.log(JSON.stringify({ during, after, afterFailure: !!box, errors }));
	process.exit(0);
})();
"""


class TestPortalSelectionLoader(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_the_helpdesk_loader_shows_hides_and_reports_errors(self):
        run = subprocess.run(["node", "-e", _PORTAL_HARNESS, hd.FX_BUSY_JS], capture_output=True, text=True, timeout=30)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(json.loads(run.stdout),
                         {"during": True, "after": False, "afterFailure": False, "errors": ["Could not load"]})

    def test_every_new_ticket_lookup_uses_it(self):
        self.assertIn(hd.FX_BUSY_JS.strip(), hd.FORM_SCRIPT)
        for message in ("Could not load the Customer's details", "Could not load the Dealer's Distributor and C&F",
                        "Could not load the Distributor's C&F", "Could not load vehicle details",
                        "Could not look up the C&F"):
            self.assertIn(message, hd.FORM_SCRIPT + hd.QUICK_CREATE_POPUP)


class TestTicketDetailsFailure(unittest.TestCase):
    def test_the_booking_ticket_box_says_when_it_cannot_load(self):
        path = os.path.join(_APP, "forcex_fleeto", "doctype", "fx_technician_booking", "fx_technician_booking.js")
        with open(path, encoding="utf-8") as f:
            self.assertIn("Could not load ticket details", f.read())
