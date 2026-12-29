"""
Post-import verification: Customer group counts, the known
"Green Wheels" / "Green Wheels - 1" duplicate-name case, dangling
fx_distributor / fx_cnf links, Contact/Address/Dynamic Link counts,
and a scan for any Contact docname still showing the
"<Name>-<Name>" duplication bug.

Point frappe.init() at the site you want to check.
"""
import frappe

# --- localhost ---
frappe.init(site="fleeto.localhost", sites_path="/workspace/development/frappe-bench/sites")

# --- hosted dev server (use instead) ---
# frappe.init(site="fleeto-dev.sasforcexerp.com", sites_path="/home/frappe/frappe-bench/sites")

frappe.connect()

cf = frappe.db.count("Customer", {"customer_group": "C&F"})
dist = frappe.db.count("Customer", {"customer_group": "Distributor"})
dealer = frappe.db.count("Customer", {"customer_group": "Dealer"})
total = frappe.db.count("Customer")
print("CUSTOMERS", {"C&F": cf, "Distributor": dist, "Dealer": dealer, "total": total})

print("GREEN_WHEELS_EXISTS", frappe.db.exists("Customer", "Green Wheels"))
print("GREEN_WHEELS_1_EXISTS", frappe.db.exists("Customer", "Green Wheels - 1"))

dangling = frappe.db.sql("""
    select name, fx_distributor from tabCustomer
    where fx_distributor is not null and fx_distributor != ''
    and fx_distributor not in (select name from tabCustomer)
""")
dangling2 = frappe.db.sql("""
    select name, fx_cnf from tabCustomer
    where fx_cnf is not null and fx_cnf != ''
    and fx_cnf not in (select name from tabCustomer)
""")
print("DANGLING_COUNT", len(dangling) + len(dangling2))

total_contacts = frappe.db.count("Contact")
total_addresses = frappe.db.count("Address")
dl_count = frappe.db.count("Dynamic Link", {"link_doctype": "Customer"})
print("CONTACTS", total_contacts, "ADDRESSES", total_addresses, "DYNAMIC_LINKS", dl_count)

dup_pattern = [n for (n,) in frappe.db.sql("select name from tabContact") if "-" in n and n.split("-", 1)[0] == n.split("-", 1)[1]]
print("CONTACT_DUP_ID_PATTERN_COUNT", len(dup_pattern))
