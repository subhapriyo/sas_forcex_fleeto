"""One rule for every Dealer / Distributor / C&F dropdown (client ask, 29-Dec-2026): each lists only
the parties related to what is already picked in the other two, whichever was picked first.
The relations are Customer.fx_distributor and Customer.fx_cnf (install.py). Used by the Helpdesk
form script (integrations/helpdesk.py) and the Desk forms (public/js/*.js)."""
import frappe

GROUPS = ("Dealer", "Distributor", "C&F")


def related_party_filters(group, dealer=None, distributor=None, cnf=None, party_of=None):
    """Customer filters for one dropdown. Pure: party_of(name) returns that Customer's
    customer_group / fx_distributor / fx_cnf."""
    if group not in GROUPS:
        raise ValueError(f"Unknown party group: {group}")
    filters = [["customer_group", "=", group], ["disabled", "=", 0]]
    if group == "Dealer":
        if distributor:
            filters.append(["fx_distributor", "=", distributor])
        if cnf:
            filters.append(["fx_cnf", "=", cnf])
    elif group == "Distributor":
        if dealer:
            party = party_of(dealer)
            own = dealer if party.get("customer_group") == "Distributor" else party.get("fx_distributor")
            filters.append(["name", "=", own or ""])
        if cnf:
            filters.append(["fx_cnf", "=", cnf])
    else:
        for picked in (dealer, distributor):
            if picked:
                filters.append(["name", "=", party_of(picked).get("fx_cnf") or ""])
    return filters


def _party_of(name):
    return frappe.db.get_value("Customer", name, ["customer_group", "fx_distributor", "fx_cnf"],
                               as_dict=True) or {}


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def party_query(doctype, txt, searchfield, start, page_len, filters):
    """Link search (the `query` of frappe.desk.search.search_link). get_list keeps the user's
    Customer permissions."""
    picked = frappe._dict(filters or {})
    return frappe.get_list(
        "Customer",
        filters=related_party_filters(picked.group, picked.dealer, picked.distributor, picked.cnf, _party_of),
        or_filters=[["name", "like", f"%{txt}%"], ["customer_name", "like", f"%{txt}%"]] if txt else None,
        fields=["name", "customer_group", "territory"],
        order_by="name asc",
        limit_start=start,
        limit_page_length=page_len,
        as_list=True,
    )
