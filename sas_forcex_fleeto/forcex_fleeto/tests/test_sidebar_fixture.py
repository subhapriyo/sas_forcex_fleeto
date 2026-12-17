"""ForceX FLEETO Desk Sidebar fixture (forcex_fleeto/sidebar/forcex_fleeto/forcex_fleeto.json),
read as plain JSON - no site needed.

Client ask, 17-Dec-2026: a link to the full Customer list in the ForceX FLEETO sidebar
menu, alongside Vehicle Registry/Models/Products under "1 · Konnect Data" (Customer is
shared master data used by claims, same as those).

    bench --site <site> run-tests --module sas_forcex_fleeto.forcex_fleeto.tests.test_sidebar_fixture
"""

import json
import os
import unittest


def _sidebar():
    # tests/ -> forcex_fleeto/ (module root) -> sidebar/forcex_fleeto/forcex_fleeto.json
    root = os.path.dirname(os.path.dirname(__file__))
    path = os.path.join(root, "sidebar", "forcex_fleeto", "forcex_fleeto.json")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _section(items, label):
    """Items between the Section Break with this label and the next Section Break."""
    start = next(i for i, it in enumerate(items) if it["type"] == "Section Break" and it["label"] == label)
    out = []
    for it in items[start + 1:]:
        if it["type"] == "Section Break":
            break
        out.append(it)
    return out


class TestKonnectDataSectionHasCustomerList(unittest.TestCase):
    def setUp(self):
        self.items = _sidebar()["items"]
        self.section = _section(self.items, "1 · Konnect Data")

    def test_customer_link_present(self):
        links_to = [it.get("link_to") for it in self.section]
        self.assertIn("Customer", links_to)

    def test_customer_link_points_at_the_doctype(self):
        customer_link = next(it for it in self.section if it.get("link_to") == "Customer")
        self.assertEqual(customer_link["type"], "Link")
        self.assertEqual(customer_link["link_type"], "DocType")

    def test_customer_link_matches_sibling_item_shape(self):
        # Same fields as its neighbours (Vehicle Registry etc.) - a fixture item missing one
        # of these is accepted by Frappe but renders inconsistently in the sidebar.
        sibling = next(it for it in self.section if it.get("link_to") == "FX Vehicle Registry")
        customer_link = next(it for it in self.section if it.get("link_to") == "Customer")
        self.assertEqual(set(customer_link.keys()), set(sibling.keys()))
