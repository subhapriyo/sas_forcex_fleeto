"""Show stage notes written before the fix in the Helpdesk ticket's Comments.

Earlier notes were saved as HD Ticket Comment, which Helpdesk 16 no longer
displays. Helpdesk's own migration copies them to core Comment and skips rows
already copied, so running it again is safe.
"""

import frappe


def execute():
    if not frappe.db.table_exists("HD Ticket Comment"):
        return  # nothing left in the old place
    from helpdesk.patches.migrate_hd_ticket_comment_to_comment import execute as copy_to_comment

    copy_to_comment()
