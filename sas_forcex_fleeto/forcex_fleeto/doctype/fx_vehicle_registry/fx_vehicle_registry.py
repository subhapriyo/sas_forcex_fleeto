# Copyright (c) 2026, SAS Infosystem Pvt. Ltd.
"""Vehicle Registry: one sold vehicle with its components and invoice chain (Annex 1 / 1A).

Rules live in services/vehicle_catalog.py; this controller only fetches what they need.
"""

import frappe
from frappe.model.document import Document
from frappe.utils import cint, getdate

from sas_forcex_fleeto.forcex_fleeto.services import vehicle_catalog, warranty_rules
from sas_forcex_fleeto.forcex_fleeto.utils import business_rules

PRODUCT_FIELDS = ("model", "volt", "ah", "colour", "battery_chemistry")


class FXVehicleRegistry(Document):
    def validate(self):
        with business_rules("Vehicle Registry"):
            self.aadhaar_last4 = vehicle_catalog.aadhaar_last4(self.get("aadhaar_last4"))
        self._fill_from_product()
        self._fill_bill_to_party()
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
        """Every BOM line of the model appears once on the vehicle (Annex 1A), then warranty ends are worked out."""
        if self.get("model"):
            bom = frappe.get_all("FX Model BOM Item", filters={"parent": self.model, "parenttype": "FX Vehicle Model"},
                                 fields=["component_type", *vehicle_catalog.BOM_FIELDS], order_by="idx asc")
            have = [{k: c.get(k) for k in ("component_type", "serial_no", *vehicle_catalog.BOM_FIELDS)}
                    for c in self.components]
            merged = vehicle_catalog.merge_bom(have, bom)
            for row, values in zip(self.components, merged, strict=False):
                for k in vehicle_catalog.BOM_FIELDS:
                    if values.get(k) and not row.get(k):
                        row.set(k, values[k])
            for values in merged[len(self.components):]:
                self.append("components", values)
        for row in self.components:
            # Annex 1A: warranty starts on the invoice date; the end follows from the BOM's months.
            # Ends set by the Konnect import (warranty policies) or by a replacement are never touched.
            start = row.warranty_start or self.get("invoice_date")
            if cint(row.get("warranty_months")) and not row.warranty_end and start:
                row.warranty_start = start
                row.warranty_end = warranty_rules.warranty_end(getdate(start), cint(row.warranty_months))
