"""The HD Customer design ships with the app, so a fresh site or a deploy gets the same form."""

import unittest

from sas_forcex_fleeto.forcex_fleeto import install
from sas_forcex_fleeto.forcex_fleeto.integrations import helpdesk

FIELDS = {f["fieldname"]: f for f in helpdesk.CUSTOM_FIELDS["HD Customer"]}


class TestHdCustomerLayout(unittest.TestCase):
    def test_every_custom_field_has_a_place_in_the_layout(self):
        self.assertEqual(set(FIELDS) - set(install.HD_CUSTOMER_FIELD_ORDER), set())

    def test_no_field_is_listed_twice(self):
        order = install.HD_CUSTOMER_FIELD_ORDER
        self.assertEqual(len(order), len(set(order)))

    def test_fields_the_ticket_auto_fill_reads_exist(self):
        for name in ("dealer", "distributor"):
            self.assertIn(name, FIELDS)


class TestCustomerTypeTranslation(unittest.TestCase):
    """Each side must only ever receive a type its own dropdown accepts."""

    def test_erpnext_type_becomes_end_customer_on_a_new_hd_customer(self):
        doc = helpdesk.frappe._dict(customer_type="Company")
        helpdesk.set_hd_customer_type(doc)
        self.assertEqual(doc.customer_type, "End Customer")

    def test_hd_type_is_kept(self):
        doc = helpdesk.frappe._dict(customer_type="B2B")
        helpdesk.set_hd_customer_type(doc)
        self.assertEqual(doc.customer_type, "B2B")

    def test_hd_types_become_erpnext_types(self):
        for hd_type, erp_type in (("End Customer", "Individual"), ("Corporate", "Company"),
                                  ("Partnership", "Partnership")):
            doc = helpdesk.frappe._dict(customer_type=hd_type)
            helpdesk.set_erpnext_customer_type(doc)
            self.assertEqual(doc.customer_type, erp_type)
