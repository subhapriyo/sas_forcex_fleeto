"""Expenses made before Job Expense No existed are numbered in the order they were made,
and get the numbers a new one takes from its job card."""

import frappe
from frappe.model.naming import getseries

from sas_forcex_fleeto.forcex_fleeto.doctype.fx_job_expense.fx_job_expense import SERIAL_KEY


def execute():
    for (name,) in frappe.db.sql("""select name from `tabFX Job Expense`
            where ifnull(job_expense_no, '') not regexp '^[0-9]+$' order by creation"""):
        frappe.db.set_value("FX Job Expense", name, "job_expense_no", getseries(SERIAL_KEY, 4),
                            update_modified=False)
    # Only blanks are filled. Older cards have no ticket or booking number of their own,
    # so those come from the ticket's name and the booking itself.
    frappe.db.sql("""update `tabFX Job Expense` e
        join `tabFX Job Card` c on c.name = e.job_card
        left join `tabFX Technician Booking` b on b.name = ifnull(nullif(e.booking, ''), c.booking)
        set e.job_card_no = ifnull(nullif(e.job_card_no, ''), c.job_card_no),
            e.booking = ifnull(nullif(e.booking, ''), c.booking),
            e.booking_no = ifnull(nullif(e.booking_no, ''), b.serial_no),
            e.ticket_subject = coalesce(nullif(e.ticket_subject, ''), b.ticket_subject),
            e.ticket_no = coalesce(nullif(e.ticket_no, ''), nullif(c.ticket_no, ''), c.ticket)""")
