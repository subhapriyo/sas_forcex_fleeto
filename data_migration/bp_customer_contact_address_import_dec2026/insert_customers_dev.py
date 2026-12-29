import frappe, json

frappe.init(site="fleeto-dev.sasforcexerp.com", sites_path="/home/frappe/frappe-bench/sites")
frappe.connect()

with open("/home/frappe/frappe-bench/customer_import_data_final.json") as f:
    data = json.load(f)

results = {"inserted": {}, "errors": []}

for group in ["C&F", "Distributor", "Dealer"]:
    rows = data[group]
    inserted = 0
    for row in rows:
        try:
            doc = frappe.get_doc({
                "doctype": "Customer",
                "customer_name": row["customer_name"],
                "customer_group": row["customer_group"],
                "customer_type": row["customer_type"],
                "territory": row["territory"],
                "fx_konnect_party_code": row.get("fx_konnect_party_code"),
                "fx_distributor": row.get("fx_distributor"),
                "fx_cnf": row.get("fx_cnf"),
                "gstin": row.get("gstin"),
                "pan": row.get("pan"),
            })
            doc.insert(ignore_permissions=True)
            inserted += 1
        except Exception as e:
            results["errors"].append({"group": group, "customer_name": row["customer_name"], "error": str(e)})
    frappe.db.commit()
    results["inserted"][group] = inserted

print("INSERTED", results["inserted"])
print("ERROR_COUNT", len(results["errors"]))
for e in results["errors"]:
    print("ERR:", e["group"], "|", e["customer_name"], "|", e["error"])
