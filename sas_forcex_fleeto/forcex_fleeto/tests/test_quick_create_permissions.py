"""Who may see the inline "+" quick-create buttons on HD Ticket (scoped 16-Dec-2026).

    bench --site <site> run-tests --module sas_forcex_fleeto.forcex_fleeto.tests.test_quick_create_permissions

Needs a real site (frappe.get_roles reads the logged-in user's roles), so this is an
IntegrationTestCase - unlike test_helpdesk_screens.py's pure-function FORM_SCRIPT checks.
"""

import frappe
from frappe.tests import IntegrationTestCase

from sas_forcex_fleeto.forcex_fleeto.integrations import helpdesk

TEST_USER = "quickcreate.test@example.com"


def _user_with_roles(*roles):
    if frappe.db.exists("User", TEST_USER):
        user = frappe.get_doc("User", TEST_USER)
    else:
        user = frappe.get_doc({"doctype": "User", "email": TEST_USER, "first_name": "Quick Create Test",
                               "user_type": "System User", "send_welcome_email": 0, "enabled": 1}).insert(
            ignore_permissions=True)
    have = {r.role for r in user.roles}
    for r in have - set(roles):
        user.remove_roles(r)
    new = [r for r in roles if r not in have]
    if new:
        user.add_roles(*new)
    return user


class TestCanQuickCreate(IntegrationTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")

    def test_administrator_may_quick_create(self):
        self.assertTrue(helpdesk.can_quick_create())

    def test_an_ordinary_user_with_no_fx_role_may_not(self):
        _user_with_roles()
        frappe.set_user(TEST_USER)
        self.assertFalse(helpdesk.can_quick_create())

    def test_each_of_the_six_original_fx_roles_may_quick_create(self):
        for role in helpdesk.QUICK_CREATE_ROLES:
            _user_with_roles(role)
            frappe.set_user(TEST_USER)
            self.assertTrue(helpdesk.can_quick_create(), role)
            frappe.set_user("Administrator")

    def test_a_business_partner_tier_role_added_after_13_nov_does_not_count(self):
        # these are the newer BP-tier roles (FX C&F, FX Distributor, FX Dealer, ...), distinct
        # from the six original FRD-deck roles that "FX Business Partner" stands in for - client
        # confirmed (16-Dec) the inline buttons are scoped to the six original roles only.
        _user_with_roles("FX C&F")
        frappe.set_user(TEST_USER)
        self.assertFalse(helpdesk.can_quick_create())

    def test_system_manager_may_quick_create(self):
        _user_with_roles("System Manager")
        frappe.set_user(TEST_USER)
        self.assertTrue(helpdesk.can_quick_create())

    def test_quick_create_roles_are_exactly_the_six_original_fx_roles(self):
        # client answer, 16-Dec-2026: "all six FX roles" = the six roles from the FRD deck
        # (slide 4) that existed before the 13-Nov Business Partner tiers were added.
        self.assertEqual(helpdesk.QUICK_CREATE_ROLES, {
            "FX CRM", "FX Coordinator", "FX Technical Coordinator",
            "FX Warranty Service Head", "FX Operations Head", "FX Business Partner",
        })
