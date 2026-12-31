import frappe

from sas_forcex_fleeto.forcex_fleeto.doctype.fx_job_card.fx_job_card import visit_details


def execute():
    """Cards saved before the Customer and Vehicle sections existed."""
    for card in frappe.get_all("FX Job Card", fields=["name", "booking", "ticket"]):
        frappe.db.set_value("FX Job Card", card.name, visit_details(card.booking, card.ticket), update_modified=False)
