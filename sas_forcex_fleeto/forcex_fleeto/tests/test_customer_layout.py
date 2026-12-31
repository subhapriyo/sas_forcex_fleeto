"""Business Partners is ERPNext's own Customer form. It is laid out in three columns like the
FLEETO forms by adding Column Breaks only, so no standard field is moved or edited."""

import frappe
from frappe.tests import IntegrationTestCase

# Tables and the address / contact cards keep their standard layout. So does Block Customer: it ends
# a tab, where Frappe moves any added column into the next tab, even one added mid-section.
SECTIONS = ("basic_info", "section_break_hwkr", "tax_details_section", "taxation_section",
            "section_break_ario", "references_section", "section_break_objq")
PAIRS = ("loyalty_points_tab", "internal_customer_section", "sales_team_section")


def _columns():
    """{section: [[fieldnames of column 1], ...]} of the Customer form as the Desk builds it."""
    sections, name = {}, None
    for f in frappe.get_meta("Customer", cached=False).fields:
        if f.fieldtype in ("Section Break", "Tab Break"):
            name = f.fieldname
            sections[name] = [[]]
        elif name and f.fieldtype == "Column Break":
            sections[name].append([])
        elif name:
            sections[name][-1].append(f.fieldname)
    return sections


class TestBusinessPartnerColumns(IntegrationTestCase):
    def test_every_field_section_has_three_columns(self):
        columns = _columns()
        counts = {s: len(columns[s]) for s in SECTIONS if s in columns}
        self.assertEqual(counts, dict.fromkeys(counts, 3))

    def test_sections_of_two_fields_use_two_columns(self):
        columns = _columns()
        self.assertEqual({s: len(columns[s]) for s in PAIRS}, dict.fromkeys(PAIRS, 2))

    def test_no_added_column_strays_into_another_section(self):
        strays = [(section, name) for section, columns in _columns().items() if section not in SECTIONS + PAIRS
                  for column in columns for name in column if name.startswith("fx_cb_")]
        breaks, section = [], None
        for f in frappe.get_meta("Customer", cached=False).fields:
            if f.fieldtype in ("Section Break", "Tab Break"):
                section = f.fieldname
            elif f.fieldname.startswith("fx_cb_") and section not in SECTIONS + PAIRS:
                breaks.append((section, f.fieldname))
        self.assertEqual(strays + breaks, [])

    def test_the_main_details_are_spread_evenly(self):
        self.assertEqual(_columns()["basic_info"], [
            ["naming_series", "customer_name", "fx_konnect_party_code", "fx_distributor"],
            ["fx_cnf", "customer_type", "alias", "gender"],
            ["customer_group", "territory", "image"],
        ])
