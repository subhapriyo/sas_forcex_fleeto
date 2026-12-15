"""Configuration applied on every migrate (install.py), checked without a site."""

import json
import os
import unittest

from sas_forcex_fleeto.forcex_fleeto import install

DOCTYPE_DIR = os.path.join(os.path.dirname(__file__), "..", "doctype")


class TestInstallConfig(unittest.TestCase):
    def test_helpdesk_status_list_in_client_order(self):
        self.assertEqual([s[0] for s in install.HELPDESK_STATUSES], [
            "Open", "Replied", "Assigned to Tech Coordinator", "Visit Scheduled", "Visited", "Resolved", "Closed"])

    def test_helpdesk_statuses_use_helpdesk_colours_and_categories(self):
        colours = {"Black", "Gray", "Blue", "Green", "Red", "Pink", "Orange", "Amber", "Yellow", "Cyan", "Teal",
                   "Violet", "Purple"}
        for name, colour, category in install.HELPDESK_STATUSES:
            self.assertIn(colour, colours, name)
            self.assertIn(category, {"Open", "Paused", "Resolved"}, name)

    def test_no_service_status_pauses_the_sla_clock(self):
        # Client, 9 Dec: keep the clock running while a ticket is Replied too.
        paused = [s[0] for s in install.HELPDESK_STATUSES if s[2] == "Paused"]
        self.assertEqual(paused, [])

    def test_party_customer_groups_exist(self):
        self.assertEqual(set(install.CUSTOMER_GROUPS), {"Distributor", "Dealer", "C&F"})

    def test_a_dealers_distributor_must_be_a_distributor(self):
        f = next(x for x in install.CUSTOM_FIELDS["Customer"] if x["fieldname"] == "fx_distributor")
        self.assertIn("Distributor", f["link_filters"])

    def test_coordinators_can_create_a_customer_from_the_quick_create_popup(self):
        # audit finding, 15-Dec-2026: the Helpdesk "+ Add Customer" popup calls
        # frappe.client.insert straight from the browser, so the agent's own role needs
        # create on Customer - FX Coordinator and FX Technical Coordinator didn't have it,
        # so the button threw a PermissionError for the agents it was built for.
        self.assertIn("Customer", install.QUICK_CREATE_RIGHTS)
        self.assertEqual(set(install.QUICK_CREATE_RIGHTS["Customer"]),
                         {"FX Coordinator", "FX Technical Coordinator"})

    def test_coordinators_can_create_an_fx_vehicle_registry_from_the_quick_create_popup(self):
        # Same audit finding, same date - but FX Vehicle Registry is hand-maintained in its own
        # JSON (tools/doctype_specs.py's header forbids regenerating it), not through install.py's
        # Custom DocPerm grant, so this checks the JSON file directly rather than QUICK_CREATE_RIGHTS.
        path = os.path.join(DOCTYPE_DIR, "fx_vehicle_registry", "fx_vehicle_registry.json")
        with open(path) as f:
            perms = json.load(f)["permissions"]
        for role in ("FX Coordinator", "FX Technical Coordinator"):
            row = next(p for p in perms if p["role"] == role)
            self.assertEqual(row.get("create"), 1, f"{role} cannot create FX Vehicle Registry")
