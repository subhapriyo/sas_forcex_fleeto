import frappe, json
frappe.init(site="fleeto-dev.sasforcexerp.com", sites_path="/home/frappe/frappe-bench/sites")
frappe.connect()

with open("/home/frappe/frappe-bench/contact_address_data_final.json") as f:
    data = json.load(f)

contact_errors = []
contact_inserted = 0
for row in data["contacts"]:
    try:
        doc = frappe.get_doc({
            "doctype": "Contact",
            "name": row["id"],
            "first_name": row["first_name"],
            "phone_nos": [{"phone": p["phone"], "is_primary_phone": p["is_primary_phone"]} for p in row["phones"]],
            "email_ids": [{"email_id": e["email_id"], "is_primary": e["is_primary"]} for e in row["emails"]],
            "links": [{"link_doctype": row["link_doctype"], "link_name": row["link_name"]}],
        })
        doc.insert(ignore_permissions=True)
        contact_inserted += 1
    except Exception as e:
        contact_errors.append((row["id"], str(e)))
frappe.db.commit()

address_errors = []
address_inserted = 0
for row in data["addresses"]:
    try:
        doc = frappe.get_doc({
            "doctype": "Address",
            "name": row["ID"],
            "address_title": row["Address Title"],
            "address_type": row["Address Type"],
            "address_line1": row["Address Line 1"],
            "city": row.get("City/Town"),
            "state": row.get("State/Province"),
            "pincode": row.get("Postal Code"),
            "country": row.get("Country") or "India",
            "links": [{"link_doctype": row["Link Document Type (Links)"], "link_name": row["Link Name (Links)"]}],
        })
        doc.insert(ignore_permissions=True)
        address_inserted += 1
    except Exception as e:
        address_errors.append((row.get("ID"), str(e)))
frappe.db.commit()

print("CONTACTS_INSERTED", contact_inserted)
print("CONTACT_ERRORS", len(contact_errors))
for e in contact_errors:
    print("CERR:", e)
print("ADDRESSES_INSERTED", address_inserted)
print("ADDRESS_ERRORS", len(address_errors))
for e in address_errors:
    print("AERR:", e)
