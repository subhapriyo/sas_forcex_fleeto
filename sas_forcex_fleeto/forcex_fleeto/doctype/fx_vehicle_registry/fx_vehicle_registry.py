# Copyright (c) 2026, SAS Infosystem Pvt. Ltd.
"""Vehicle Registry: one sold vehicle with its components and invoice chain (Annex 1 / 1A).

Rules live in services/vehicle_catalog.py; this controller only fetches what they need.
"""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.model.naming import getseries
from frappe.utils import cint, getdate

from sas_forcex_fleeto.forcex_fleeto.integrations.helpdesk import normalise_chassis
from sas_forcex_fleeto.forcex_fleeto.services import vehicle_catalog, warranty_rules
from sas_forcex_fleeto.forcex_fleeto.services.constants import ComponentType
from sas_forcex_fleeto.forcex_fleeto.utils import business_rules

PRODUCT_FIELDS = ("model", "volt", "ah", "colour", "battery_chemistry")

# Columns a component row carries beyond what the BOM supplies - not touched by merge_bom's
# matching/fill logic, so they ride through a model change on a row that survives it unchanged.
EXTRA_COMPONENT_FIELDS = ("warranty_start", "warranty_end", "status", "replaced_by_serial", "source_column")


SERIAL_KEY = "FX-VR-SNO-"

# Data fields elsewhere that hold a chassis number as a copy. Link fields are renamed by Frappe.
# (doctype, field, extra filters)
CHASSIS_COPIES = (
    ("HD Ticket", "fx_chassis_no", {}),
    ("FX Claimed Part", "serial_no", {"component_type": ComponentType.CHASSIS}),
    ("FX Material Receipt", "serial_no", {"component_type": ComponentType.CHASSIS}),
    ("FX Material Inspection", "serial_no", {"component_type": ComponentType.CHASSIS}),
    ("FX Job Card Part", "serial_no", {}),
    ("FX Supplier RMA", "component_serial", {}),
    ("FX Technician Booking", "serial_no", {}),
)

# HD Customer fields that make up the postal address, in the order they are written
ADDRESS_FIELDS = ("address", "city", "state", "district", "pin", "country")


class FXVehicleRegistry(Document):
    def before_insert(self):
        # Running number shown as the listing page's leftmost column (Vehicle No), same
        # pattern as FX Job Card's job_card_no / FX Technician Booking's serial_no.
        self.vehicle_no = getseries(SERIAL_KEY, 4)

    def before_rename(self, old, new, merge=False):
        """Frappe itself refuses a Chassis No that another vehicle already has."""
        if merge:
            frappe.throw(_("Two vehicles cannot be merged. Enter a Chassis No no other vehicle has."))
        return normalise_chassis(new)

    def after_rename(self, old, new, merge=False):
        # sync_key keeps the old number on purpose: it is how a Konnect re-sync of the same
        # file row still finds this vehicle instead of creating the old one again.
        for field in ("serial_no", "replaced_by_serial"):
            frappe.db.set_value("FX Vehicle Component", {"parent": new, "parenttype": self.doctype,
                                "component_type": ComponentType.CHASSIS, field: old}, field, new)
        for doctype, field, filters in CHASSIS_COPIES:
            # the record was not edited by anyone, so its Modified date stays
            frappe.db.set_value(doctype, {**filters, field: old}, field, new, update_modified=False)

    def validate(self):
        with business_rules("Vehicle Registry"):
            self.aadhaar_last4 = vehicle_catalog.aadhaar_last4(self.get("aadhaar_last4"))
        self._fill_from_product()
        self._fill_bill_to_party()
        self._fill_customer_address()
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

    def _fill_customer_address(self):
        """Kept in step with the Customer on every save. Without a Customer the stored text stays."""
        if self.get("customer"):
            self.customer_address = _address_of(self.customer)

    def _fill_chassis_serial(self):
        """The Chassis component's Serial No is the Chassis No, so it is only typed once.

        A vehicle whose chassis was replaced or scrapped is left alone: its rows are history.
        """
        rows = [r for r in self.components if r.component_type == ComponentType.CHASSIS]
        if any(r.status in ("Replaced", "Scrapped") for r in rows):
            return
        row = rows[0] if rows else self.append("components", {"component_type": ComponentType.CHASSIS})
        # the name is the chassis number; an edit to the field is reverted to it by Frappe
        row.serial_no = self.name or self.chassis_no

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
        self._fill_chassis_serial()
        for row in self.components:
            # Annex 1A: warranty starts on the invoice date; the end follows from the BOM's months.
            # Ends set by the Konnect import (warranty policies) or by a replacement are never touched.
            start = row.warranty_start or self.get("invoice_date")
            if cint(row.get("warranty_months")) and not row.warranty_end and start:
                row.warranty_start = start
                row.warranty_end = warranty_rules.warranty_end(getdate(start), cint(row.warranty_months))


def _address_of(customer):
    row = frappe.db.get_value("HD Customer", customer, ADDRESS_FIELDS, as_dict=True) or {}
    return vehicle_catalog.full_address(**row)


@frappe.whitelist()
def customer_full_address(customer):
    """The picked Customer's whole address, shown on the form before it is saved."""
    frappe.has_permission("HD Customer", "read", customer, throw=True)
    return _address_of(customer)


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

