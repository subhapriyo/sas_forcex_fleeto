"""Distributor / C&F on save: cleared only when a Dealer already saved on the ticket is removed
(client ask, 29-Dec-2026), so a Distributor claim with no Dealer keeps its party. Pure: no site."""
import unittest
from unittest.mock import patch

from sas_forcex_fleeto.forcex_fleeto.integrations import helpdesk as hd
from sas_forcex_fleeto.forcex_fleeto.integrations.helpdesk import _fill_bp_chain


class Doc(dict):
    __getattr__ = dict.get
    __setattr__ = dict.__setitem__

    def get_doc_before_save(self):
        return self.get("before")


def saved(before=None, **now):
    doc = Doc(before=Doc(before) if before is not None else None, **now)
    _fill_bp_chain(doc)
    return doc.fx_distributor, doc.fx_cnf


class TestNoDealer(unittest.TestCase):
    def test_new_ticket_keeps_a_distributor_picked_without_a_dealer(self):
        self.assertEqual(saved(fx_distributor="Dist 1", fx_cnf="CF 1"), ("Dist 1", "CF 1"))

    def test_saved_ticket_that_never_had_a_dealer_keeps_them(self):
        before = {"fx_dealer": None, "fx_distributor": "Dist 1", "fx_cnf": "CF 1"}
        self.assertEqual(saved(before, fx_distributor="Dist 1", fx_cnf="CF 1"), ("Dist 1", "CF 1"))

    def test_removing_the_dealer_clears_both(self):
        before = {"fx_dealer": "Dealer A", "fx_distributor": "Dist 1", "fx_cnf": "CF 1"}
        self.assertEqual(saved(before, fx_dealer=None, fx_distributor="Dist 1", fx_cnf="CF 1"), (None, None))


class TestFillFromCustomer(unittest.TestCase):
    """Picking a Customer brings its Dealer and Mobile No onto the ticket."""

    def fill(self, record, **now):
        doc = Doc(customer="Cust", **now)
        with patch.object(hd, "frappe") as fake:
            fake.db.get_value.return_value = Doc(record)
            hd._fill_from_customer(doc)
        return doc.fx_dealer, doc.fx_mobile

    def test_dealer_and_mobile_are_filled(self):
        self.assertEqual(self.fill({"dealer": "Dealer A", "mobile_no": "999"}), ("Dealer A", "999"))

    def test_a_typed_mobile_is_not_overwritten(self):
        self.assertEqual(self.fill({"dealer": None, "mobile_no": "999"}, fx_mobile="111"), (None, "111"))
