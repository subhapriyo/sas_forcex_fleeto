"""Saved list columns are kept across updates, so take the second ticket column out of them."""

import json

import frappe


def execute():
	for doctype in ("FX Job Card", "FX Job Expense"):
		# saving list columns on desk also leaves a Property Setter that brings the column back
		frappe.db.delete("Property Setter", {"doc_type": doctype, "field_name": "ticket", "property": "in_list_view"})
		frappe.clear_cache(doctype=doctype)
		saved = frappe.db.get_value("List View Settings", doctype, "fields")
		if not saved:
			continue
		columns = json.loads(saved)
		kept = [c for c in columns if c.get("fieldname") != "ticket"]
		if kept != columns:
			frappe.db.set_value("List View Settings", doctype, "fields", json.dumps(kept))
			frappe.clear_document_cache("List View Settings", doctype)
