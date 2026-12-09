"""Create the Vehicle Model and Vehicle Product masters from the vehicles already registered.

Model and Product Description became dropdowns (Annex 1, 9-Dec-2026); every value already in use
must exist as a master, or the next save of that vehicle would fail. BOMs are left for MDM to fill.

Existing vehicles also get Volt, Ah, Colour and Battery Chemistry from their product, but only
where the vehicle has none yet. Direct update, no save: no rules or notifications are re-run.
"""

import frappe

from sas_forcex_fleeto.forcex_fleeto import vehicle_masters

BACKFILL = ("volt", "ah", "colour", "battery_chemistry")


def execute():
    rows = frappe.db.sql("""select distinct model, product_name from `tabFX Vehicle Registry`""", as_dict=True)
    for row in rows:
        vehicle_masters.ensure_model(row.model)
        vehicle_masters.ensure_product(row.product_name, row.model)

    products = {p.name: p for p in frappe.get_all("FX Vehicle Product", fields=["name", *BACKFILL])}
    for v in frappe.get_all("FX Vehicle Registry", filters={"product_name": ["is", "set"]},
                            fields=["name", "product_name", *BACKFILL]):
        product = products.get(v.product_name)
        if not product:
            continue
        missing = {f: product[f] for f in BACKFILL if not v.get(f) and product.get(f)}
        if missing:
            frappe.db.set_value("FX Vehicle Registry", v.name, missing, update_modified=False)
