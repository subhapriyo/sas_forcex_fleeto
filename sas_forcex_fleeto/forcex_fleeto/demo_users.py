"""FLEETO demo logins (no passwords: set each with `bench --site <site> set-password <email>`).

    bench --site <site> execute sas_forcex_fleeto.forcex_fleeto.demo_users.run

Idempotent: running it again only adds what is missing. Service Engineers also get an Employee
record (designation "Service Engineer", linked to the login), so they appear on the Technician
Board and can fill job cards and job expenses.
"""

import frappe

BASE_ROLES = ["Agent", "Sales User", "Purchase User", "HR User"]
# Every operational FLEETO role: video.demo gets them all so one person can run the whole demo
# (Service Engineer included: only that role can send a job expense for approval).
FX_ROLES = ["FX CRM", "FX Coordinator", "FX Technical Coordinator", "FX Operations Head",
            "FX Warranty Service Head", "FX Spare Store", "FX Service Engineer"]
ENGINEER = "Service Engineer"

# (email, full name, FX roles, is a Service Engineer)
USERS = [
    ("video.demo@fleeto.local", "Care Desk", FX_ROLES, False),
    ("crm.demo@fleeto.local", "Demo CRM Executive", ["FX CRM"], False),
    ("coordinator.demo@fleeto.local", "Demo Coordinator", ["FX Coordinator"], False),
    ("tech.coordinator.demo@fleeto.local", "Demo Technical Coordinator", ["FX Technical Coordinator"], False),
    ("ops.head.demo@fleeto.local", "Demo Operations Head", ["FX Operations Head"], False),
    ("warranty.head.demo@fleeto.local", "Demo Warranty Service Head", ["FX Warranty Service Head"], False),
    ("spare.store.demo@fleeto.local", "Demo Spare Store", ["FX Spare Store"], False),
    # review 3-Dec-2026: two demo Service Engineers
    ("serviceeng1.demo@fleeto.local", "Demo Service Engineer 1", ["FX Service Engineer"], True),
    ("serviceeng2.demo@fleeto.local", "Demo Service Engineer 2", ["FX Service Engineer"], True),
]


def _user(email, name, roles):
    if frappe.db.exists("User", email):
        user, made = frappe.get_doc("User", email), "updated"
    else:
        user = frappe.get_doc({"doctype": "User", "email": email, "first_name": name, "user_type": "System User",
                               "send_welcome_email": 0, "enabled": 1})
        user.flags.no_welcome_mail = True
        user.insert(ignore_permissions=True)
        made = "created"
    have = {r.role for r in user.roles}
    new = [r for r in roles if r not in have and frappe.db.exists("Role", r)]
    if new:
        user.add_roles(*new)
    if frappe.db.exists("DocType", "HD Agent") and not frappe.db.exists("HD Agent", email):
        frappe.get_doc({"doctype": "HD Agent", "user": email, "agent_name": name, "is_active": 1}).insert(
            ignore_permissions=True)
    return made, len(new)


def _employee(email, name):
    """An active Employee linked to the login, so the engineer can be booked on the board."""
    if frappe.db.exists("Employee", {"user_id": email}):
        return "has employee"
    company = frappe.db.get_single_value("Global Defaults", "default_company") or next(
        iter(frappe.get_all("Company", pluck="name", limit=1)), None)
    if not company:
        return "no Company on this site: employee skipped"
    if not frappe.db.exists("Designation", ENGINEER):
        frappe.get_doc({"doctype": "Designation", "designation_name": ENGINEER}).insert(ignore_permissions=True)
    frappe.get_doc({"doctype": "Employee", "first_name": name, "gender": "Male", "date_of_birth": "1990-01-01",
                    "date_of_joining": "2024-01-01", "company": company, "status": "Active",
                    "designation": ENGINEER, "user_id": email}).insert(ignore_permissions=True)
    return "employee created"


def run():
    report = []
    for email, name, fx, engineer in USERS:
        made, added = _user(email, name, BASE_ROLES + fx)
        extra = _employee(email, name) if engineer else ""
        report.append(f"{made:8} {email:40} +{added} roles {extra}")
    frappe.db.commit()
    print("FXDEMO-USERS\n" + "\n".join(report))
