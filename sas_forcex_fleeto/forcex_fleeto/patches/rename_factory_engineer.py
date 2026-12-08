"""Review of 3-Dec-2026: "Factory Engineer" is called "Service Engineer". Renames the Designation
(Employees follow the rename) and the name in FX Service Settings' technician list."""

import frappe

OLD, NEW = "Factory Engineer", "Service Engineer"


def execute():
    if frappe.db.exists("Designation", OLD):
        if frappe.db.exists("Designation", NEW):
            frappe.db.sql("update `tabEmployee` set designation=%s where designation=%s", (NEW, OLD))
            frappe.delete_doc("Designation", OLD, ignore_permissions=True, force=True)
        else:
            frappe.rename_doc("Designation", OLD, NEW, force=True)
    if frappe.db.exists("DocType", "FX Service Settings"):
        text = frappe.db.get_single_value("FX Service Settings", "technician_designations") or ""
        if OLD in text:
            frappe.db.set_single_value("FX Service Settings", "technician_designations", text.replace(OLD, NEW))
