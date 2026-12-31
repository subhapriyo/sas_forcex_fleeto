"""Client ask, 31-Dec-2026: the Job Card captures the engineer's latitude, longitude and address."""

import json
import os
import shutil
import subprocess
import unittest
from unittest.mock import patch

import frappe
import requests
from frappe.tests import IntegrationTestCase

from sas_forcex_fleeto.forcex_fleeto.services import location

_MODULE = os.path.dirname(os.path.dirname(__file__))
IGNORE_TEST_RECORD_DEPENDENCIES = []


class _Reply:
    def raise_for_status(self):
        pass

    def json(self):
        return {"display_name": "Salt Lake, Kolkata, West Bengal, 700091, India"}


# The map service is mocked: tests must not depend on, or send data to, an outside server
class TestAddressLookup(IntegrationTestCase):
    def test_coordinates_become_an_address(self):
        with patch.object(location.requests, "get", return_value=_Reply()) as get:
            address = location.reverse_geocode("22.5726", "88.4331")
        self.assertEqual(address, "Salt Lake, Kolkata, West Bengal, 700091, India")
        self.assertEqual((get.call_args.kwargs["params"]["lat"], get.call_args.kwargs["params"]["lon"]),
                         (22.5726, 88.4331))
        self.assertIn("User-Agent", get.call_args.kwargs["headers"])

    def test_an_unreachable_service_gives_a_blank_address_not_an_error(self):
        with patch.object(location.requests, "get", side_effect=requests.ConnectionError()):
            self.assertEqual(location.reverse_geocode(22.5, 88.4), "")

    def test_impossible_coordinates_are_never_sent(self):
        with patch.object(location.requests, "get") as get:
            self.assertRaises(frappe.ValidationError, location.reverse_geocode, 91, 0)
        get.assert_not_called()

    def test_only_job_card_editors_may_look_up(self):
        frappe.set_user("Guest")
        try:
            with patch.object(location.requests, "get") as get:
                self.assertRaises(frappe.PermissionError, location.reverse_geocode, 22.5, 88.4)
            get.assert_not_called()
        finally:
            frappe.set_user("Administrator")


_SHOWN_HARNESS = r"""
const fs = require("fs"), vm = require("vm");
let handlers;
const frappe = { ui: { form: { on: (dt, h) => { handlers = h; } } } };
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), vm.createContext({ frappe, __: (s) => s }));
// Frappe answers "None" for an empty read-only field, which hides it and the section around it
const control = (hidden) => ({ df: { hidden }, get_status: () => "None", refresh() { this.shown = this.get_status(); } });
const fields = {
	arrival_time: control(0), departure_time: control(0), arrival_address: control(0),
	arrival_lat: control(0), arrival_lng: control(1),
};
handlers.refresh({ doc: { docstatus: 1 }, fields_dict: fields, set_query: () => {} });
console.log(JSON.stringify(Object.values(fields).map((f) => f.get_status())));
"""


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class TestEmptyLocationStaysOnTheForm(unittest.TestCase):
    def test_the_visit_fields_show_when_empty_unless_hidden_on_purpose(self):
        path = os.path.join(_MODULE, "doctype", "fx_job_card", "fx_job_card.js")
        out = subprocess.run(["node", "-e", _SHOWN_HARNESS, path], capture_output=True, text=True, timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(json.loads(out.stdout), ["Read", "Read", "Read", "Read", "None"])


_HARNESS = r"""
const fs = require("fs"), vm = require("vm");
const scenario = JSON.parse(process.argv[2]);
let handlers, messages = 0; const buttons = {};
const loader = [], timers = [];
const frappe = {
	ui: { form: { on: (dt, h) => { handlers = h; } } },
	datetime: { now_datetime: () => "NOW" },
	msgprint: () => messages++,
	// each entry notes the address on the form at that moment, so "hidden" can be checked against "filled"
	dom: { freeze: () => loader.push(["shown"]), unfreeze: () => loader.push(["hidden", doc.arrival_address || ""]) },
	session: { user: "me@example.com" },
	model: { can_write: () => !scenario.readOnly },
	db: { get_value: () => Promise.resolve({ message: { name: "EMP-ME" } }) },
	call: () => scenario.lookupFails ? Promise.reject(new Error("down")) : Promise.resolve({ message: "Salt Lake" }),
};
const navigator = { geolocation: { getCurrentPosition: (ok, fail) => {
	if (scenario.noReply) return; // the permission prompt was closed without an answer
	scenario.denied ? fail({ message: "denied" }) : ok({ coords: { latitude: 22.5, longitude: 88.4 } });
} } };
const globals = { frappe, navigator, __: (s) => s,
	setTimeout: (fn) => timers.push(fn), clearTimeout: (id) => { timers[id - 1] = null; } };
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), vm.createContext(globals));
const doc = Object.assign({ name: "JC-1", docstatus: 0 }, scenario.doc);
const frm = {
	doc,
	fields_dict: {},
	set_query: () => {},
	set_value: (values, v) => Object.assign(doc, typeof values === "string" ? { [values]: v } : values),
	add_custom_button: (label, fn) => { buttons[label] = fn; return { addClass: () => {} }; },
};
handlers.refresh(frm);
const labels = Object.keys(buttons);
if (buttons[scenario.press]) buttons[scenario.press]();
setTimeout(() => {
	if (scenario.noReply) timers.forEach((fn) => fn && fn());
	console.log(JSON.stringify({ labels, doc, messages, loader }));
}, 20);
"""


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class TestLocationButtons(unittest.TestCase):
    def run_form(self, **scenario):
        path = os.path.join(_MODULE, "doctype", "fx_job_card", "fx_job_card.js")
        out = subprocess.run(["node", "-e", _HARNESS, path, json.dumps(scenario)],
                             capture_output=True, text=True, timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)

    def test_mark_arrival_records_time_position_and_address(self):
        doc = self.run_form(doc={}, press="Mark Arrival (GPS)")["doc"]
        self.assertEqual((doc["arrival_time"], doc["arrival_lat"], doc["arrival_lng"], doc["arrival_address"]),
                         ("NOW", 22.5, 88.4, "Salt Lake"))

    def test_position_is_kept_when_the_address_lookup_fails(self):
        doc = self.run_form(doc={"arrival_address": "old place"}, press="Mark Arrival (GPS)", lookupFails=True)["doc"]
        self.assertEqual((doc["arrival_lat"], doc["arrival_address"]), (22.5, ""))

    def test_get_location_fills_a_missing_position_without_moving_the_arrival_time(self):
        result = self.run_form(doc={"arrival_time": "EARLIER"}, press="Get Location")
        self.assertEqual((result["doc"]["arrival_time"], result["doc"]["arrival_lat"]), ("EARLIER", 22.5))

    def test_no_location_buttons_once_submitted(self):
        self.assertEqual(self.run_form(doc={"docstatus": 1})["labels"], [])

    def test_the_engineers_own_draft_is_located_on_opening(self):
        doc = self.run_form(doc={"technician": "EMP-ME"})["doc"]
        self.assertEqual((doc["arrival_lat"], doc["arrival_address"]), (22.5, "Salt Lake"))
        self.assertNotIn("arrival_time", doc)  # arriving is still the engineer's own button press

    def test_nobody_elses_position_is_recorded_on_opening(self):
        self.assertNotIn("arrival_lat", self.run_form(doc={"technician": "EMP-OTHER"})["doc"])

    def test_refused_permission_on_opening_stays_quiet(self):
        result = self.run_form(doc={"technician": "EMP-ME"}, denied=True)
        self.assertEqual((result["messages"], "arrival_lat" in result["doc"]), (0, False))

    def test_get_location_keeps_a_recorded_position_and_only_adds_its_address(self):
        doc = self.run_form(doc={"arrival_time": "EARLIER", "arrival_lat": 1.5, "arrival_lng": 2.5},
                            press="Get Location")["doc"]
        self.assertEqual((doc["arrival_lat"], doc["arrival_lng"], doc["arrival_address"]), (1.5, 2.5, "Salt Lake"))

    def test_a_recorded_position_gets_its_address_without_a_button(self):
        doc = self.run_form(doc={"technician": "EMP-OTHER", "arrival_lat": 1.5, "arrival_lng": 2.5})["doc"]
        self.assertEqual((doc["arrival_lat"], doc["arrival_lng"], doc["arrival_address"]), (1.5, 2.5, "Salt Lake"))

    def test_no_address_lookup_for_a_reader_or_a_submitted_card(self):
        position = {"arrival_lat": 1.5, "arrival_lng": 2.5}
        self.assertNotIn("arrival_address", self.run_form(doc=position, readOnly=True)["doc"])
        self.assertNotIn("arrival_address", self.run_form(doc={**position, "docstatus": 1})["doc"])

    def test_the_technician_is_shown_once_by_name(self):
        with open(os.path.join(_MODULE, "doctype", "fx_job_card", "fx_job_card.json"), encoding="utf-8") as f:
            fields = {x["fieldname"]: x for x in json.load(f)["fields"]}
        self.assertEqual((fields["technician"].get("hidden"), fields["technician_name"].get("hidden")), (1, None))

    def test_arrival_and_position_are_read_only_but_departure_can_be_typed(self):
        with open(os.path.join(_MODULE, "doctype", "fx_job_card", "fx_job_card.json"), encoding="utf-8") as f:
            fields = {x["fieldname"]: x for x in json.load(f)["fields"]}
        names = ("arrival_time", "arrival_address", "arrival_lat", "arrival_lng")
        self.assertEqual([fields[n].get("read_only") for n in names], [1] * 4)
        self.assertFalse(fields["departure_time"].get("read_only"))
        self.assertEqual(fields["sec_location"]["label"], "Visit")
        self.assertEqual((fields["arrival_address"]["fieldtype"], fields["arrival_address"]["label"]),
                         ("Small Text", "Location"))


    def test_a_loader_shows_while_arrival_is_marked_and_hides_once_filled(self):
        loader = self.run_form(doc={}, press="Mark Arrival (GPS)")["loader"]
        self.assertEqual(loader, [["shown"], ["hidden", "Salt Lake"]])

    def test_the_loader_also_hides_when_gps_or_the_address_lookup_fails(self):
        for failure in ({"denied": True}, {"lookupFails": True}, {"noReply": True}):
            loader = self.run_form(doc={}, press="Mark Arrival (GPS)", **failure)["loader"]
            self.assertEqual([entry[0] for entry in loader], ["shown", "hidden"], failure)

    def test_get_location_shows_the_same_loader(self):
        position = {"arrival_time": "EARLIER", "arrival_lat": 1.5, "arrival_lng": 2.5}
        loader = self.run_form(doc=position, press="Get Location", readOnly=True)["loader"]
        self.assertEqual([entry[0] for entry in loader], ["shown", "hidden"])

    def test_locating_on_opening_does_not_block_the_form(self):
        self.assertEqual(self.run_form(doc={"technician": "EMP-ME"})["loader"], [])
