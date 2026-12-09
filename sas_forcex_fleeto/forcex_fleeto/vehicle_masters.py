"""Vehicle Model and Vehicle Product masters behind the registry's dropdowns (Annex 1).

Konnect is the source of the model and product names, so an import never fails on a name the
masters do not have yet: the master is created on the spot, with volt / Ah / chemistry / colour
read from the product name. MDM users then complete it (e.g. the model's BOM) in Desk.
"""

import frappe

from sas_forcex_fleeto.forcex_fleeto.services.vehicle_catalog import parse_product


def ensure_model(name: str | None) -> str | None:
    if not name:
        return None
    if not frappe.db.exists("FX Vehicle Model", name):
        # Created by the system from Konnect data, whoever is importing.
        frappe.get_doc({"doctype": "FX Vehicle Model", "model_name": name}).insert(ignore_permissions=True)
    return name


def ensure_product(name: str | None, model: str | None = None) -> str | None:
    if not name:
        return None
    if not frappe.db.exists("FX Vehicle Product", name):
        info = parse_product(name)
        frappe.get_doc({"doctype": "FX Vehicle Product", "product_description": name, "model": ensure_model(model),
                        "volt": info.volt, "ah": info.ah, "colour": info.colour,
                        "battery_chemistry": info.chemistry or ""}).insert(ignore_permissions=True)
    return name
