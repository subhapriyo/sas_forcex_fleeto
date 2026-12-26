# Copyright (c) 2026, SAS Infosystem Pvt. Ltd.
"""Vehicle Registry: one sold vehicle with its components and invoice chain (Annex 1 / 1A).

Rules live in services/vehicle_catalog.py; this controller only fetches what they need.
"""

import frappe
from frappe.model.document import Document
from frappe.model.naming import getseries
from frappe.utils import cint, getdate

from sas_forcex_fleeto.forcex_fleeto.services import vehicle_catalog, warranty_rules
from sas_forcex_fleeto.forcex_fleeto.utils import business_rules

PRODUCT_FIELDS = ("model", "volt", "ah", "colour", "battery_chemistry")

# Columns a component row carries beyond what the BOM supplies - not touched by merge_bom's
# matching/fill logic, so they ride through a model change on a row that survives it unchanged.
EXTRA_COMPONENT_FIELDS = ("warranty_start", "warranty_end", "status", "replaced_by_serial", "source_column")


SERIAL_KEY = "FX-VR-SNO-"


class FXVehicleRegistry(Document):
    def before_insert(self):
        # Running number shown as the listing page's leftmost column (Vehicle No), same
        # pattern as FX Job Card's job_card_no / FX Technician Booking's serial_no.
        self.vehicle_no = getseries(SERIAL_KEY, 4)

    def validate(self):
        with business_rules("Vehicle Registry"):
            self.aadhaar_last4 = vehicle_catalog.aadhaar_last4(self.get("aadhaar_last4"))
        self._fill_from_product()
        self._fill_bill_to_party()
        # merge_bom can refuse the save (a fitted, serialised part that no longer fits the model) -
        # audit F1, 15-Dec-2026 - so this needs the same clean-dialog wrapper as the Aadhaar check.
        with business_rules("Vehicle Registry"):
            self._apply_model_bom()

    def _fill_from_product(self):
        """The product decides model, volt, Ah, colour and chemistry; values already typed are kept."""
        if not self.get("product_name"):
            return
        product = frappe.db.get_value("FX Vehicle Product", self.product_name, PRODUCT_FIELDS, as_dict=True) or {}
        for field in PRODUCT_FIELDS:
            if not self.get(field) and product.get(field):
                self.set(field, product[field])

    def _fill_bill_to_party(self):
        """Annex 1 'auto fetch': BTP code, and the BTP's own distributor as the Beneficiary Distributor."""
        code, distributor = (frappe.db.get_value("Customer", self.btp, ["fx_konnect_party_code", "fx_distributor"])
                             if self.get("btp") else (None, None))
        self.btp_code = code
        self.bd = distributor
        self.bd_code = frappe.db.get_value("Customer", distributor, "fx_konnect_party_code") if distributor else None

    def _apply_model_bom(self):
        """Every BOM line of the model appears once on the vehicle (Annex 1A), and a part whose
        type has left the model entirely is dropped or blocks the save (audit F1, 15-Dec-2026),
        then warranty ends are worked out for whatever components remain.

        merge_bom's output REPLACES the component list rather than only topping it up, so a stale
        row it chose to drop actually disappears from the vehicle instead of lingering untouched.
        """
        if self.get("model"):
            bom = frappe.get_all("FX Model BOM Item", filters={"parent": self.model, "parenttype": "FX Vehicle Model"},
                                 fields=["component_type", *vehicle_catalog.BOM_FIELDS], order_by="idx asc")
            # The BOM is authored once per model with lithium battery/charger lines (Annex 3 BOM
            # sheet is chemistry-neutral); retype them to this vehicle's own chemistry before
            # checking fit, or every lead-acid vehicle of a lithium-authored model is refused.
            bom = vehicle_catalog.resolve_bom_chemistry(bom, self.get("battery_chemistry"))
            have = [{k: c.get(k) for k in ("component_type", "serial_no", *vehicle_catalog.BOM_FIELDS,
                                           *EXTRA_COMPONENT_FIELDS)} for c in self.components]
            merged = vehicle_catalog.merge_bom(have, bom)
            self.set("components", [])
            for values in merged:
                self.append("components", values)
        for row in self.components:
            # Annex 1A: warranty starts on the invoice date; the end follows from the BOM's months.
            # Ends set by the Konnect import (warranty policies) or by a replacement are never touched.
            start = row.warranty_start or self.get("invoice_date")
            if cint(row.get("warranty_months")) and not row.warranty_end and start:
                row.warranty_start = start
                row.warranty_end = warranty_rules.warranty_end(getdate(start), cint(row.warranty_months))


@frappe.whitelist()
def compute_warranty_end(warranty_start, warranty_months):
    """Warranty End for a given start date and months - usable live in the Desk form, before the
    parent document is saved (client ask, 26-Dec-2026). Same formula _apply_model_bom() uses."""
    months = cint(warranty_months)
    if not warranty_start or not months:
        return None
    return warranty_rules.warranty_end(getdate(warranty_start), months)


@frappe.whitelist()
def preview_components(model=None, battery_chemistry=None, invoice_date=None):
    """The model's BOM, resolved to `battery_chemistry` and with warranty dates filled in where
    `invoice_date` is known - a read-only preview for the Desk form's Components grid on a brand-new,
    unsaved Vehicle Registry (client ask, 26-Dec-2026). Mirrors _apply_model_bom()'s logic for an
    empty component list, but never writes anything."""
    if not model:
        return []
    bom = frappe.get_all("FX Model BOM Item", filters={"parent": model, "parenttype": "FX Vehicle Model"},
                         fields=["component_type", *vehicle_catalog.BOM_FIELDS], order_by="idx asc")
    bom = vehicle_catalog.resolve_bom_chemistry(bom, battery_chemistry)
    rows = []
    for line in bom:
        row = {"component_type": line.get("component_type"), "serial_no": "",
               **{k: line.get(k) for k in vehicle_catalog.BOM_FIELDS}}
        if invoice_date and cint(row.get("warranty_months")):
            start = getdate(invoice_date)
            row["warranty_start"] = start
            row["warranty_end"] = warranty_rules.warranty_end(start, cint(row["warranty_months"]))
        rows.append(row)
    return rows

