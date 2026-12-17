"""New ask (17-Dec-2026): every FX role except FX Service Engineer should be able to create
(and read/write) HD Ticket, Customer and FX Vehicle Registry records -- the same access
FX Warranty Service Head / FX Operations Head already had. FX Service Engineer is left alone."""

import frappe
from frappe.tests import IntegrationTestCase

DOCTYPES = ["HD Ticket", "Customer", "FX Vehicle Registry"]

FX_ROLES_EXCEPT_SERVICE_ENGINEER = [
    "FX ASM", "FX Business Partner", "FX C&F", "FX CRM", "FX Coordinator", "FX Dealer",
    "FX Distributor", "FX Operations Head", "FX RSM", "FX Sales Head", "FX Sales Team",
    "FX Spare Store", "FX Technical Coordinator", "FX Warranty Service Head",
]


def user_with_role(role):
    email = f"{frappe.scrub(role)}.perm.test@example.com"
    if not frappe.db.exists("User", email):
        frappe.get_doc({"doctype": "User", "email": email, "first_name": role, "send_welcome_email": 0,
                        "roles": [{"role": role}]}).insert(ignore_permissions=True)
    else:
        u = frappe.get_doc("User", email)
        if not any(r.role == role for r in u.roles):
            u.append("roles", {"role": role})
            u.save(ignore_permissions=True)
    return email


class TestFXRolesCanCreateMasterDataExceptServiceEngineer(IntegrationTestCase):
    def test_every_fx_role_except_service_engineer_can_create_the_three_doctypes(self):
        for role in FX_ROLES_EXCEPT_SERVICE_ENGINEER:
            user = user_with_role(role)
            with self.set_user(user):
                for doctype in DOCTYPES:
                    with self.subTest(role=role, doctype=doctype):
                        self.assertTrue(frappe.has_permission(doctype, "create"),
                                        f"{role} should be able to create {doctype}")

    def test_fx_service_engineer_is_left_unchanged(self):
        user = user_with_role("FX Service Engineer")
        with self.set_user(user):
            for doctype in DOCTYPES:
                with self.subTest(doctype=doctype):
                    self.assertFalse(frappe.has_permission(doctype, "create"),
                                     f"FX Service Engineer should not gain create on {doctype}")
