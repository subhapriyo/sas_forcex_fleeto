"""FX Vehicle Registry controller: the model's BOM is applied on save (Annex 1A), and a model
change does not strand or silently lose the old model's parts (audit F1, 15-Dec-2026)."""

import frappe
from frappe.tests import IntegrationTestCase

from sas_forcex_fleeto.forcex_fleeto.services.constants import ComponentType as C

# HD Customer leads on to ERPNext's Customer tests, whose import builds ERPNext's test masters; their
# calendar-year Fiscal Years clash with the site's own April-March one
IGNORE_TEST_RECORD_DEPENDENCIES = ["FX Vehicle Model", "FX Vehicle Registry", "Customer", "HD Customer", "FX Vehicle Product"]

LEAD_MODEL = "FX Test Lead Model"
LITHIUM_MODEL = "FX Test Lithium Model"


def ensure_model(name, bom_rows):
    if not frappe.db.exists("FX Vehicle Model", name):
        m = frappe.get_doc({"doctype": "FX Vehicle Model", "model_name": name})
        for comp, desc in bom_rows:
            m.append("bom", {"component_type": comp, "description": desc, "qty": 1, "warranty_months": 12})
        m.insert(ignore_permissions=True)
    return name


class TestVehicleModelChange(IntegrationTestCase):
    """A vehicle switched between models of a different chemistry (audit F1, 15-Dec-2026)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        ensure_model(LEAD_MODEL, [(C.LEAD_ACID_BATTERY, "Lead pack"), (C.LEAD_CHARGER, "Lead charger")])
        ensure_model(LITHIUM_MODEL, [(C.LITHIUM_BATTERY, "Li pack"), (C.LITHIUM_CHARGER, "Li charger")])

    def vehicle(self, chassis):
        v = frappe.get_doc({"doctype": "FX Vehicle Registry", "chassis_no": chassis, "model": LEAD_MODEL,
                            "customer_name": "F1 Test Customer"})
        v.insert(ignore_permissions=True)
        self.addCleanup(lambda: frappe.delete_doc("FX Vehicle Registry", v.name, force=True, ignore_permissions=True))
        return v

    def test_switching_to_a_different_chemistry_drops_the_unfitted_old_parts(self):
        v = self.vehicle("F1TEST0001")
        self.assertEqual({r.component_type for r in v.components}, {C.LEAD_ACID_BATTERY, C.LEAD_CHARGER, C.CHASSIS})
        v.model = LITHIUM_MODEL
        v.save(ignore_permissions=True)
        self.assertEqual({r.component_type for r in v.components}, {C.LITHIUM_BATTERY, C.LITHIUM_CHARGER, C.CHASSIS})

    def test_switching_to_a_different_chemistry_refuses_to_drop_a_fitted_part(self):
        v = self.vehicle("F1TEST0002")
        battery = next(r for r in v.components if r.component_type == C.LEAD_ACID_BATTERY)
        battery.serial_no = "LEADBATT-001"
        v.save(ignore_permissions=True)
        v.model = LITHIUM_MODEL
        with self.assertRaises(frappe.ValidationError):
            v.save(ignore_permissions=True)
