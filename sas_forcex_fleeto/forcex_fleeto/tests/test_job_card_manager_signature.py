"""Client ask, 31-Dec-2026: only the Operations Head or Warranty Service Head (and System Manager)
may sign a Job Card as Service Manager; everyone else on the card can still see it."""

import frappe
from frappe.tests import IntegrationTestCase

IGNORE_TEST_RECORD_DEPENDENCIES = []

SIGNATURE = "data:image/png;base64,iVBORw0KGgo="


def user(role):
    email = f"fx.sign.{frappe.scrub(role)}@example.com"
    if not frappe.db.exists("User", email):
        frappe.get_doc({"doctype": "User", "email": email, "first_name": role, "send_welcome_email": 0,
                        "roles": [{"role": role}]}).insert(ignore_permissions=True)
    return email


class TestManagerSignature(IntegrationTestCase):
    def tearDown(self):
        frappe.set_user("Administrator")

    def signed_by(self, role):
        """What is stored after someone with this role signs a card and saves it."""
        card = frappe.get_doc({"doctype": "FX Job Card"})
        card.insert(ignore_permissions=True, ignore_mandatory=True, ignore_links=True)
        frappe.set_user(user(role))
        card = frappe.get_doc("FX Job Card", card.name)
        card.manager_signature = SIGNATURE
        card.flags.ignore_mandatory = card.flags.ignore_links = True
        card.save()
        frappe.set_user("Administrator")
        return frappe.db.get_value("FX Job Card", card.name, "manager_signature")

    def test_the_service_heads_can_sign(self):
        for role in ("FX Operations Head", "FX Warranty Service Head"):
            with self.subTest(role=role):
                self.assertEqual(self.signed_by(role), SIGNATURE)

    def test_nobody_else_can(self):
        for role in ("FX Service Engineer", "FX Technical Coordinator"):
            with self.subTest(role=role):
                self.assertFalse(self.signed_by(role))

    def test_everyone_on_the_card_still_sees_the_signature(self):
        meta = frappe.get_meta("FX Job Card", cached=False)
        readers = {p.role for p in meta.permissions if p.permlevel == 1 and p.read}
        self.assertEqual(readers, {p.role for p in meta.permissions if p.permlevel == 0 and p.read})
