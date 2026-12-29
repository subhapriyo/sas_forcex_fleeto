"""
Frappe's Contact.autoname() always recomputes the docname as
"<first_name>-<first_name>" at insert time, overriding any explicit
`name` passed into get_doc(). This script runs AFTER a Customer +
Contact + Address import to rename every Contact back to the clean,
non-duplicated name (matching the corrected "ID" column in
BP_Contact_Address_Import.xlsx's Contact Import tab).

Works on both localhost and the hosted dev server -- just point
`frappe.init()` and the JSON path at the right site.
"""
import frappe, json

# --- localhost ---
frappe.init(site="fleeto.localhost", sites_path="/workspace/development/frappe-bench/sites")
DATA_PATH = "/tmp/contact_address_data_final.json"

# --- hosted dev server (use instead) ---
# frappe.init(site="fleeto-dev.sasforcexerp.com", sites_path="/home/frappe/frappe-bench/sites")
# DATA_PATH = "/home/frappe/frappe-bench/contact_address_data_final.json"

frappe.connect()

with open(DATA_PATH) as f:
    data = json.load(f)

expected = {row["link_name"]: row["id"] for row in data["contacts"]}

renamed = 0
skipped = 0
errors = []
for link_name, desired_id in expected.items():
    dl = frappe.db.sql("""
        select parent from `tabDynamic Link`
        where link_doctype='Customer' and link_name=%s and parenttype='Contact'
    """, (link_name,), as_list=True)
    if not dl:
        errors.append((link_name, None, "no linked contact found"))
        continue
    actual_name = dl[0][0]
    if actual_name == desired_id:
        skipped += 1
        continue
    try:
        if frappe.db.exists("Contact", actual_name):
            frappe.rename_doc("Contact", actual_name, desired_id, force=True)
            renamed += 1
        else:
            errors.append((link_name, actual_name, "old name not found"))
    except Exception as e:
        errors.append((link_name, actual_name, str(e)))

frappe.db.commit()
print("RENAMED", renamed)
print("SKIPPED_ALREADY_CORRECT", skipped)
print("ERRORS", len(errors))
for e in errors:
    print("ERR:", e)
