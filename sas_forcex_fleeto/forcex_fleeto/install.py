"""Install / migrate hooks.

before_*: create the FX roles. DocType permissions reference them, and
migrate syncs DocTypes BEFORE fixtures, so roles must exist first.

after_*: custom fields on STANDARD DocTypes.

We never edit Customer / Sales Invoice JSON. Custom Fields survive ERPNext
upgrades and are recreated idempotently on every migrate.
"""

import json

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from .services.constants import ROLES

CUSTOM_FIELDS = {
    # date_of_retirement is the last field before the Exit tab
    "Employee": [
        {"fieldname": "fx_job_cards_tab", "label": "Job Cards", "fieldtype": "Tab Break",
         "insert_after": "date_of_retirement", "depends_on": "eval:!doc.__islocal"},
        {"fieldname": "fx_job_cards_html", "label": "Job Cards", "fieldtype": "HTML",
         "insert_after": "fx_job_cards_tab"},
    ],
    "HD Customer": [
        {"fieldname": "fx_job_cards_tab", "label": "Job Cards", "fieldtype": "Tab Break",
         "insert_after": "contact_html", "depends_on": "eval:!doc.__islocal"},
        {"fieldname": "fx_job_cards_html", "label": "Job Cards", "fieldtype": "HTML",
         "insert_after": "fx_job_cards_tab"},
    ],
    "Customer": [
        {"fieldname": "fx_konnect_party_code", "label": "Konnect Party Code", "fieldtype": "Data",
         "insert_after": "customer_name", "unique": 1, "search_index": 1},
        {"fieldname": "fx_distributor", "label": "Distributor", "fieldtype": "Link", "options": "Customer",
         "insert_after": "fx_konnect_party_code",
         "link_filters": '[["Customer", "customer_group", "=", "Distributor"]]'},
        # Closes the chain one level up: which C&F a Distributor (or any BP) reports to.
        # Same pattern as fx_distributor (BP-hierarchy ask, 26-Dec-2026).
        {"fieldname": "fx_cb_basic", "fieldtype": "Column Break", "insert_after": "fx_distributor"},
        {"fieldname": "fx_cnf", "label": "C&F", "fieldtype": "Link", "options": "Customer",
         "insert_after": "fx_cb_basic",
         "link_filters": '[["Customer", "customer_group", "=", "C&F"]]'},
    ],
    "Sales Invoice": [
        {"fieldname": "fx_service_ticket", "label": "Service Ticket", "fieldtype": "Link",
         "options": "HD Ticket", "insert_after": "customer", "read_only": 1},
    ],
    "Delivery Note": [
        {"fieldname": "fx_service_ticket", "label": "Service Ticket", "fieldtype": "Link",
         "options": "HD Ticket", "insert_after": "customer", "read_only": 1},
    ],
}


# Standard Customer fields after which a column starts, so each section of Business Partners
# has three columns. An anchor this site lacks (gstin needs India Compliance) is skipped.
CUSTOMER_COLUMN_ANCHORS = (
    "payment_terms", "gstin", "tax_withholding_group", "is_internal_customer", "disabled",
    "lead_name", "industry",
)

# Customer groups for the ticket's Distributor / Dealer / C&F dropdowns (decided 9-Dec-2026).
CUSTOMER_GROUPS = ("Distributor", "Dealer", "C&F")

# Native settings, as (doctype, property, value, type).
# Not Employee "show title in link": it hides the EMP ID on every link. Bookings, job cards and
# expenses show the ID and a Technician Name field beside it instead (client note, 9 Dec).
# HD Customer form layout, as designed in Customize Form.
HD_CUSTOMER_FIELD_ORDER = [
    "sb_basic_info", "customer_name", "column_break_fead", "customer_type",
    "cb_basic_2", "erpnext_customer", "sb_contact", "email_id", "cb_contact_1",
    "mobile_no", "cb_contact_2", "whatsapp", "same_as_mobile",
    "sb_address", "address", "cb_address_1", "city",
    "district", "state", "cb_address_2", "pin", "country",
    "sb_demographics", "sex", "cb_demo_1", "age_group",
    "cb_demo_2", "employment_status", "sb_kyc", "aadhaar_no",
    "cb_kyc_1", "pan", "cb_kyc_2", "gst",
    "sb_dealer", "dealer", "cb_dealer_1", "distributor",
    "sb_additional", "image", "cb_additional_1", "domain",
    "cb_additional_2", "primary_contact", "section_break_fxor", "contacts",
    "references_tab", "contact_html",
    "fx_job_cards_tab", "fx_job_cards_html",
]

PROPERTY_SETTERS: list[tuple[str, str, str, str]] = [
    ("HD Customer", "field_order", json.dumps(HD_CUSTOMER_FIELD_ORDER), "Text"),
]

# The same, for one field: (doctype, field, property, value, type).
FIELD_PROPERTY_SETTERS = [
    ("HD Customer", "customer_type", "options", "End Customer\nStaff\nB2B\nCorporate", "Text"),
    ("HD Customer", "customer_type", "default", "End Customer", "Text"),
    ("HD Customer", "customer_type", "in_list_view", "1", "Check"),
    ("HD Customer", "mobile_no", "in_list_view", "1", "Check"),
    ("HD Customer", "mobile_no", "read_only", "0", "Check"),
    ("HD Customer", "email_id", "read_only", "0", "Check"),
    ("HD Customer", "state", "in_list_view", "1", "Check"),
    ("HD Customer", "domain", "in_list_view", "0", "Check"),
]

# Helpdesk status dropdown, in the client's order (9 Dec): (status, colour, SLA category).
# Colours are Helpdesk's fixed palette, one palette colour per status, so the page script
# (public/js/fleeto_helpdesk.js, STATUS_SHADES) can repaint each with the client's exact shade.
# The ticket's stage sets the status (services/ticket_flow.helpdesk_status).
HELPDESK_STATUSES = [
    ("Open", "Red", "Open"),
    # Shipped by Helpdesk as Paused; the client wants the SLA clock to keep running (9 Dec).
    # Customers still see Helpdesk's own "Awaiting Response" for it.
    ("Replied", "Blue", "Open"),
    ("Assigned to Tech Coordinator", "Yellow", "Open"),
    ("Visit Scheduled", "Amber", "Open"),               # Open: the SLA clock keeps running through the visit
    ("Visited", "Teal", "Open"),
    ("Resolved", "Green", "Resolved"),
    ("Closed", "Gray", "Resolved"),
]


def ensure_helpdesk_statuses():
    """Idempotent: adds the missing statuses; sets colour, order and SLA category on all."""
    for order, (status, colour, category) in enumerate(HELPDESK_STATUSES, 1):
        if frappe.db.exists("HD Ticket Status", status):
            frappe.db.set_value("HD Ticket Status", status,
                                {"color": colour, "order": order, "enabled": 1, "category": category})
        else:
            frappe.get_doc({"doctype": "HD Ticket Status", "label_agent": status, "color": colour,
                            "category": category, "order": order, "enabled": 1}).insert(ignore_permissions=True)


def ensure_customer_groups():
    """Idempotent: one leaf group per party type under the root customer group."""
    root = frappe.db.get_value("Customer Group", {"is_group": 1, "parent_customer_group": ["in", ["", None]]}) \
        or "All Customer Groups"
    for group in CUSTOMER_GROUPS:
        if not frappe.db.exists("Customer Group", group):
            frappe.get_doc({"doctype": "Customer Group", "customer_group_name": group,
                            "parent_customer_group": root, "is_group": 0}).insert(ignore_permissions=True)


def ensure_customer_columns():
    meta = frappe.get_meta("Customer")
    create_custom_fields({"Customer": [
        {"fieldname": f"fx_cb_{anchor}", "fieldtype": "Column Break", "insert_after": anchor}
        for anchor in CUSTOMER_COLUMN_ANCHORS if meta.has_field(anchor)
    ]}, update=True)


def ensure_property_setters():
    from frappe.custom.doctype.property_setter.property_setter import make_property_setter

    for doctype, prop, value, prop_type in PROPERTY_SETTERS:
        # A Property Setter overrides the DocType's own value when the meta loads; the DocType row is untouched.
        if not frappe.db.exists("Property Setter", {"doc_type": doctype, "property": prop, "value": value}):
            make_property_setter(doctype, None, prop, value, prop_type, for_doctype=True,
                                 validate_fields_for_doctype=False)
    for doctype, field, prop, value, prop_type in FIELD_PROPERTY_SETTERS:
        key = {"doc_type": doctype, "field_name": field, "property": prop, "value": value}
        if not frappe.db.exists("Property Setter", key):
            make_property_setter(doctype, field, prop, value, prop_type, validate_fields_for_doctype=False)


def ensure_roles():
    """Idempotent: creates any missing FX role, leaves existing ones alone."""
    for role in ROLES:
        if not frappe.db.exists("Role", role):
            frappe.get_doc({"doctype": "Role", "role_name": role, "desk_access": 1}).insert(ignore_permissions=True)


before_install = ensure_roles
before_migrate = ensure_roles


# Bulk upload (Data Import) on STANDARD DocTypes for the two head roles.
# FLEETO DocTypes carry their import rights in their own JSON (tools/doctype_specs.py).
BULK_IMPORTERS = ["FX Warranty Service Head", "FX Operations Head"]
BULK_IMPORT_RIGHTS = {
    "Customer": ("read", "write", "create", "report", "import"),
    "HD Ticket": ("read", "write", "create", "report", "import"),
    "Data Import": ("read", "write", "create"),  # the import tool itself
}


def grant_bulk_import():
    """Idempotent. Adds Custom DocPerm rows; Frappe copies the standard rules first,
    so existing access on these DocTypes is kept."""
    from frappe.permissions import add_permission, update_permission_property

    for doctype, rights in BULK_IMPORT_RIGHTS.items():
        for role in BULK_IMPORTERS:
            if not frappe.db.exists("Custom DocPerm", {"parent": doctype, "role": role, "permlevel": 0, "if_owner": 0}):
                add_permission(doctype, role, 0)
            for ptype in rights:
                update_permission_property(doctype, role, 0, ptype, 1, validate=False)


# Audit finding, 15-Dec-2026: the Helpdesk quick-create popups ("+ Add Customer") call
# frappe.client.insert straight from the browser, as the agent's own session - so the agent's
# role needs create on the doctype being inserted. FX Coordinator and FX Technical Coordinator
# (the day-to-day Helpdesk agents the popup was built for) had read only. FX Vehicle Registry's
# own equivalent gap is fixed in its doctype JSON instead, since that DocType is FLEETO's own
# and is hand-maintained there (see tools/doctype_specs.py's header note) - we never edit
# Customer's JSON, so its grant goes through Custom DocPerm here, same as grant_bulk_import.
# Audit finding, 16-Dec-2026: the "+ Add Customer" popup actually inserts into HD Customer, not
# Customer (see integrations/helpdesk.py's newCustomer) - HD Customer's own base permissions
# grant create only to Administrator/System Manager/Agent Manager, so FX Coordinator and FX
# Technical Coordinator need the same Custom DocPerm grant here that Customer already has.
# Customer's own grant is kept: HD Customer.after_insert() auto-creates a linked Customer under
# the same session, via frappe.get_doc(...).insert(ignore_permissions=True) - that insert
# doesn't need the agent's own Customer create right, but leaving the existing grant in place
# is harmless and avoids reopening this audit finding if anything else still inserts a plain
# Customer directly.
QUICK_CREATE_RIGHTS = {
    "Customer": ("FX Coordinator", "FX Technical Coordinator"),
    "HD Customer": ("FX Coordinator", "FX Technical Coordinator"),
}


def grant_quick_create_rights():
    """Idempotent. Adds Custom DocPerm rows; Frappe copies the standard rules first,
    so existing access on Customer (e.g. read, via whatever lets these roles use the
    Helpdesk Customer field today) is kept - only create is added."""
    from frappe.permissions import add_permission, update_permission_property

    for doctype, roles in QUICK_CREATE_RIGHTS.items():
        for role in roles:
            if not frappe.db.exists("Custom DocPerm", {"parent": doctype, "role": role, "permlevel": 0, "if_owner": 0}):
                add_permission(doctype, role, 0)
            update_permission_property(doctype, role, 0, "create", 1, validate=False)


# List columns shipped with the app. Created once, so a user's own choice of columns is kept.
LIST_VIEWS = {
    "FX Job Expense": [
        ("job_expense_no", "Job Expense No"),
        ("status_field", "Status"),
        ("job_card_no", "Job Card No"),
        ("booking_no", "Booking No"),
        ("ticket_no", "Ticket No"),
        ("technician_name", "Service Engineer"),
        ("grand_total", "Grand Total"),
        ("name", "ID"),
    ],
}


def ensure_list_views():
    for doctype, columns in LIST_VIEWS.items():
        if not frappe.db.exists("List View Settings", doctype):
            fields = json.dumps([{"fieldname": f, "label": label} for f, label in columns])
            frappe.get_doc({"doctype": "List View Settings", "name": doctype, "fields": fields}).insert(
                ignore_permissions=True)


def after_install():
    """Runs after install and after every migrate: custom fields, Helpdesk setup, import rights, settings defaults."""
    ensure_customer_groups()  # before the custom fields whose dropdowns filter on them
    create_custom_fields(CUSTOM_FIELDS, update=True)
    ensure_customer_columns()
    ensure_property_setters()
    ensure_list_views()
    ensure_helpdesk_statuses()
    from .integrations import helpdesk

    helpdesk.setup()  # FLEETO tickets live in ForceX Helpdesk (HD Ticket)
    from .integrations.helpdesk_list import reorder_standard_views

    reorder_standard_views()  # Public Views: Customer after ID, like the default list
    grant_bulk_import()
    grant_quick_create_rights()

    # Read-only field on a Single: defaults are not written for existing records
    from .tools.doctype_specs import SPECS

    endpoint = next(x["default"] for x in SPECS["FX Service Settings"]["fields"]
                    if x["fieldname"] == "konnect_inbound_endpoint")
    if frappe.db.get_single_value("FX Service Settings", "konnect_inbound_endpoint") != endpoint:
        frappe.db.set_single_value("FX Service Settings", "konnect_inbound_endpoint", endpoint)

    restore_workspace_file()


LANDING_PAGE = "ForceX FLEETO"


def restore_workspace_file():
    """Developer-mode benches only: put the landing page's JSON back in the app.

    When migrate replaces a changed standard Workspace it deletes the old record, and
    Workspace.after_delete removes the page's folder from the app (frappe v16,
    desk/doctype/workspace/workspace.py). The new record is not written back, so the
    next commit would silently drop the landing page. Re-export it from the database.
    """
    if not frappe.conf.developer_mode or not frappe.db.exists("Workspace", LANDING_PAGE):
        return
    import os

    path = frappe.get_module_path("ForceX FLEETO", "workspace", "forcex_fleeto", "forcex_fleeto.json")
    if not os.path.exists(path):
        frappe.get_doc("Workspace", LANDING_PAGE).export_workspace()


after_migrate = after_install
