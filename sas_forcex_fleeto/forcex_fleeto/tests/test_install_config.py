"""Configuration applied on every migrate (install.py), checked without a site."""

import unittest

from sas_forcex_fleeto.forcex_fleeto import install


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
