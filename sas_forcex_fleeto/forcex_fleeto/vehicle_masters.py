"""Vehicle Model and Vehicle Product masters behind the registry's dropdowns (Annex 1).

Konnect is the source of the model and product names, so an import never fails on a name the
masters do not have yet: the master is created on the spot, with volt / Ah / chemistry / colour
read from the product name. MDM users then complete it (e.g. the model's BOM) in Desk.

Product Code became FX Vehicle Product's name (Annex 3 SKU import, 25-Dec-2026), so a product is
no longer looked up or created by its description: ensure_product() matches on
product_description instead, and auto-generates a Product Code ("AUTO-00001"...) for anything
Konnect creates on the fly. Callers must use the name ensure_product() returns (the actual Product
Code) wherever they need the FX Vehicle Product Link value - it is no longer the same string as
the description passed in.
"""

import frappe
from frappe.model.naming import make_autoname

from sas_forcex_fleeto.forcex_fleeto.services.vehicle_catalog import parse_product


def ensure_model(name: str | None) -> str | None:
    if not name:
        return None
    if not frappe.db.exists("FX Vehicle Model", name):
        # Created by the system from Konnect data, whoever is importing.
        frappe.get_doc({"doctype": "FX Vehicle Model", "model_name": name}).insert(ignore_permissions=True)
    return name


def ensure_product(description: str | None, model: str | None = None) -> str | None:
    """Returns the FX Vehicle Product name (Product Code) for this description, creating it with
    an auto-generated code if no product with this description exists yet."""
    if not description:
        return None
    existing = frappe.db.get_value("FX Vehicle Product", {"product_description": description})
    if existing:
        return existing
    info = parse_product(description)
    doc = frappe.get_doc({
        "doctype": "FX Vehicle Product", "product_code": make_autoname("AUTO-.#####"),
        "product_description": description, "model": ensure_model(model),
        "volt": info.volt, "ah": info.ah, "colour": info.colour,
        "battery_chemistry": info.chemistry or "",
    }).insert(ignore_permissions=True)
    return doc.name
