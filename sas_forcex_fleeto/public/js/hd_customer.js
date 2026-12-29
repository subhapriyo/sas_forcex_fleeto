// HD Customer (Desk form) — client ask, 28-Dec-2026.
//
// Same "Same as Mobile" convenience already used on FX Vehicle Registry: keeps Whatsapp in
// step with Mobile automatically, and locks the Whatsapp field while ticked.
//
// Bug fixed 29-Dec-2026: this file was never wired into hooks.py's doctype_js, so none of
// this ever actually ran on the live form - fixed there, not here.
//
// Client follow-up, same day: the checkbox used to sit in its own row under Mobile No (a
// stale position left over from an earlier Customize Form reorder); it has been moved to
// sit right under Whatsapp instead (fx_vehicle_registry... no, this doctype's own Custom
// Field record - see the HD Customer Custom Field "same_as_mobile", insert_after/idx), and
// is now styled here as a small, secondary control rather than a normal bold field label.
//
// Second client follow-up, same day: "State" offers the Indian states while Country is India
// (or blank) and is free text for any other country.
//
// Third client follow-up, same day: Distributor wasn't filtered at all - it listed every
// Customer (Dealers included), and picking a Dealer didn't narrow it either. Two separate
// gaps, fixed together:
//
//   1. The base-level filter was simply missing from the "distributor" Custom Field itself.
//      Every other Dealer/Distributor/C&F Link field in this app (Customer.fx_distributor,
//      HD Ticket.fx_dealer/fx_distributor/fx_cnf) already carries a link_filters entry like
//      [["Customer", "customer_group", "=", "Distributor"]] - this one field never had it.
//      Fixed directly on the Custom Field record (link_filters set to match), so Distributor
//      now always only lists Customers whose Customer Group is "Distributor", everywhere
//      that field is opened - with no JS needed for that part.
//
//   2. On top of that base filter, once a Dealer is chosen, Distributor is narrowed further
//      here to that one dealer's own assigned distributor - each Dealer (a Customer whose
//      Customer Group is "Dealer") carries its own assigned distributor in a Customer field
//      named "fx_distributor" (label "Distributor" on the Customer form itself).
//
//      NOTE: frm.set_query() below replaces whatever filter the field would otherwise use,
//      Custom Field link_filters included - so the "no dealer chosen yet" case must still
//      apply the customer_group filter explicitly, or it would wipe it out and show every
//      Customer again (the bug the client first saw after the dealer-narrowing was added).
//
// Fourth client follow-up, 29-Dec-2026: Dealer and Distributor each list only what is related to
// the other, whichever is picked first (one rule for every screen: api/party.py).

const FX_INDIA_STATES = [
    "Andaman and Nicobar Islands", "Andhra Pradesh", "Arunachal Pradesh", "Assam",
    "Bihar", "Chandigarh", "Chhattisgarh", "Dadra and Nagar Haveli and Daman and Diu",
    "Delhi", "Goa", "Gujarat", "Haryana",
    "Himachal Pradesh", "Jammu and Kashmir", "Jharkhand", "Karnataka",
    "Kerala", "Ladakh", "Lakshadweep Islands", "Madhya Pradesh",
    "Maharashtra", "Manipur", "Meghalaya", "Mizoram",
    "Nagaland", "Odisha", "Puducherry", "Punjab",
    "Rajasthan", "Sikkim", "Tamil Nadu", "Telangana",
    "Tripura", "Uttar Pradesh", "Uttarakhand", "West Bengal",
];

const FX_PARTY_QUERY = "sas_forcex_fleeto.forcex_fleeto.api.party.party_query";

frappe.ui.form.on("HD Customer", {
    same_as_mobile(frm) {
        fx_sync_whatsapp(frm);
    },
    mobile_no(frm) {
        if (frm.doc.same_as_mobile) fx_sync_whatsapp(frm);
    },
    country(frm) {
        frm.set_value("state", "");
        fx_set_state_options(frm);
    },
    refresh(frm) {
        fx_sync_whatsapp(frm);
        fx_shrink_same_as_mobile_label(frm);
        fx_set_state_options(frm);
        fx_set_party_queries(frm);
    },
});

function fx_sync_whatsapp(frm) {
    frm.set_df_property("whatsapp", "read_only", frm.doc.same_as_mobile ? 1 : 0);
    if (frm.doc.same_as_mobile && frm.doc.whatsapp !== frm.doc.mobile_no) {
        frm.set_value("whatsapp", frm.doc.mobile_no);
    }
}

function fx_shrink_same_as_mobile_label(frm) {
    const field = frm.get_field("same_as_mobile");
    if (!field || !field.$wrapper) return;
    field.$wrapper.css("font-size", "12px");
    field.$wrapper.find(".label-area").css("font-weight", "normal");
}

function fx_set_state_options(frm) {
    const in_india = !frm.doc.country || frm.doc.country === "India";
    let options = "";
    if (in_india) {
        // A state saved before this list existed stays selectable, so it is not shown blank.
        const extra = frm.doc.state && !FX_INDIA_STATES.includes(frm.doc.state) ? [frm.doc.state] : [];
        options = ["", ...FX_INDIA_STATES, ...extra].join("\n");
    }
    frm.set_df_property("state", "fieldtype", in_india ? "Select" : "Data");
    frm.set_df_property("state", "options", options);
    frm.refresh_field("state");
}

function fx_set_party_queries(frm) {
    Object.entries({ dealer: "Dealer", distributor: "Distributor" }).forEach(([field, group]) => {
        frm.set_query(field, () => ({
            query: FX_PARTY_QUERY,
            filters: { group, dealer: frm.doc.dealer, distributor: frm.doc.distributor },
        }));
    });
}
