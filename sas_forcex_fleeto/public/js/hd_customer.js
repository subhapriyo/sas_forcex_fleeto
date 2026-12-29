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
// Second client follow-up, same day: "State" wasn't offering any suggestions while typing.
// Root cause: the "state" Custom Field had actually been created/edited as a plain Data
// field at some point - its fieldtype said "Data" in the live meta, even though it still
// carried the full newline list of Indian state names left over in its "options" property
// from whenever it was last a Select (a Data field's options property is inert, so that
// list never did anything). Fixed at the field-definition level (fieldtype -> Autocomplete,
// stale options cleared), to match how core Frappe's own Address doctype defines "state".
// The live suggestion list itself is supplied the same way Address gets it: India
// Compliance's own india_compliance.set_state_options(frm) helper (already shipped and
// loaded site-wide - see india_compliance.bundle.js), which only has data for India and
// clears the list for any other Country. Wired here exactly the way core Address relies on
// India Compliance's own hooks.py doctype_js registration to do it for itself.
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
// Fourth client follow-up, 29-Dec-2026: the dealer-narrows-distributor direction above only
// ever went one way. Picking the Distributor first did nothing to Dealer - it kept listing
// every Dealer in the system, not just the ones under that Distributor. Added the mirror
// handler below (fx_filter_dealer_by_distributor) so either field can be picked first:
//   - Dealer chosen first -> Distributor narrows to that dealer's own fx_distributor
//   - Distributor chosen first -> Dealer narrows to Customers whose Customer Group is
//     "Dealer" and whose own fx_distributor equals the chosen Distributor
// Same "still apply the base customer_group filter when nothing is chosen yet" rule as
// above applies on this side too, for the same reason.
//
// Checked app-wide (via every DocField/Custom Field named "dealer"/"distributor"/"cnf"):
// HD Ticket carries the same three-level Dealer/Distributor/C&F hierarchy and had the exact
// same gap (fx_dealer/fx_distributor/fx_cnf only ever had their static base filters, no
// cascading at all) - fixed there too, in public/js/hd_ticket_fx.js. FX Vehicle Registry's
// "dealer" field already auto-fills Distributor/C&F on selection (a different, already-
// working pattern from the 26-Dec-2026 client ask) rather than narrowing a dropdown, so it
// was left as-is. No other doctype in sas_forcex_fleeto carries two or more of these fields
// together.

const FX_DISTRIBUTOR_GROUP_FILTER = { customer_group: "Distributor" };
const FX_DEALER_GROUP_FILTER = { customer_group: "Dealer" };

frappe.ui.form.on("HD Customer", {
    same_as_mobile(frm) {
        fx_sync_whatsapp(frm);
    },
    mobile_no(frm) {
        if (frm.doc.same_as_mobile) fx_sync_whatsapp(frm);
    },
    country(frm) {
        fx_set_state_options(frm);
    },
    dealer(frm) {
        fx_filter_distributor_by_dealer(frm);
    },
    distributor(frm) {
        fx_filter_dealer_by_distributor(frm);
    },
    refresh(frm) {
        fx_sync_whatsapp(frm);
        fx_shrink_same_as_mobile_label(frm);
        fx_set_state_options(frm);
        fx_filter_distributor_by_dealer(frm);
        fx_filter_dealer_by_distributor(frm);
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
    if (typeof india_compliance === "undefined" || !india_compliance.set_state_options) return;
    india_compliance.set_state_options(frm);
}

function fx_filter_distributor_by_dealer(frm) {
    if (!frm.doc.dealer) {
        // No dealer chosen yet - still only Distributors, never every Customer.
        frm.set_query("distributor", () => ({ filters: FX_DISTRIBUTOR_GROUP_FILTER }));
        return;
    }
    frappe.db.get_value("Customer", frm.doc.dealer, "fx_distributor").then((r) => {
        const linked_distributor = (r.message && r.message.fx_distributor) || null;
        frm.set_query("distributor", () => ({
            filters: { ...FX_DISTRIBUTOR_GROUP_FILTER, name: linked_distributor || "" },
        }));
    });
}

function fx_filter_dealer_by_distributor(frm) {
    if (!frm.doc.distributor) {
        // No distributor chosen yet - still only Dealers, never every Customer.
        frm.set_query("dealer", () => ({ filters: FX_DEALER_GROUP_FILTER }));
        return;
    }
    frm.set_query("dealer", () => ({
        filters: { ...FX_DEALER_GROUP_FILTER, fx_distributor: frm.doc.distributor },
    }));
}
