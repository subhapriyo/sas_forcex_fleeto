"""Dealer / Distributor / C&F dropdowns show only the parties related to what is already picked
(client ask, 29-Dec-2026). Pure: party_of is a plain dict lookup, no site data needed."""
import unittest

from sas_forcex_fleeto.forcex_fleeto.api.party import related_party_filters

PARTIES = {
    "Dealer A": {"customer_group": "Dealer", "fx_distributor": "Dist 1", "fx_cnf": "CF 1"},
    "Dist 1": {"customer_group": "Distributor", "fx_distributor": None, "fx_cnf": "CF 1"},
    "Loose Dealer": {"customer_group": "Dealer", "fx_distributor": None, "fx_cnf": None},
}


def rows(group, **picked):
    return related_party_filters(group, party_of=lambda n: PARTIES.get(n, {}), **picked)


BASE = lambda group: [["customer_group", "=", group], ["disabled", "=", 0]]


class TestRelatedPartyFilters(unittest.TestCase):
    def test_nothing_picked_lists_the_whole_group(self):
        for group in ("Dealer", "Distributor", "C&F"):
            self.assertEqual(rows(group), BASE(group))

    def test_dealers_follow_distributor_and_cnf(self):
        self.assertEqual(rows("Dealer", distributor="Dist 1", cnf="CF 1"),
                         BASE("Dealer") + [["fx_distributor", "=", "Dist 1"], ["fx_cnf", "=", "CF 1"]])

    def test_distributor_follows_dealer_and_cnf(self):
        self.assertEqual(rows("Distributor", dealer="Dealer A", cnf="CF 1"),
                         BASE("Distributor") + [["name", "=", "Dist 1"], ["fx_cnf", "=", "CF 1"]])

    def test_cnf_follows_dealer_and_distributor(self):
        self.assertEqual(rows("C&F", dealer="Dealer A", distributor="Dist 1"),
                         BASE("C&F") + [["name", "=", "CF 1"], ["name", "=", "CF 1"]])

    def test_party_with_nothing_on_file_shows_nothing_related(self):
        self.assertEqual(rows("Distributor", dealer="Loose Dealer"), BASE("Distributor") + [["name", "=", ""]])

    def test_distributor_held_in_a_dealer_field_is_its_own_distributor(self):
        # FX Vehicle Registry's "Distributor / Dealer Name" may hold either one.
        self.assertEqual(rows("Distributor", dealer="Dist 1"), BASE("Distributor") + [["name", "=", "Dist 1"]])

    def test_a_field_never_narrows_itself(self):
        self.assertEqual(rows("Dealer", dealer="Dealer A"), BASE("Dealer"))
        self.assertEqual(rows("Distributor", distributor="Dist 1"), BASE("Distributor"))
        self.assertEqual(rows("C&F", cnf="CF 1"), BASE("C&F"))

    def test_unknown_group_is_refused(self):
        with self.assertRaises(ValueError):
            rows("End Customer")
