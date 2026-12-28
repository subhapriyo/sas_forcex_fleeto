// HD Customer (Desk form) — client ask, 28-Dec-2026.
//
// Same "Same as Mobile" convenience already used on FX Vehicle Registry: keeps Whatsapp in
// step with Mobile automatically, and locks the Whatsapp field while ticked.

frappe.ui.form.on("HD Customer", {
    same_as_mobile(frm) {
        fx_sync_whatsapp(frm);
    },
    mobile_no(frm) {
        if (frm.doc.same_as_mobile) fx_sync_whatsapp(frm);
    },
    refresh(frm) {
        fx_sync_whatsapp(frm);
    },
});

function fx_sync_whatsapp(frm) {
    frm.set_df_property("whatsapp", "read_only", frm.doc.same_as_mobile ? 1 : 0);
    if (frm.doc.same_as_mobile && frm.doc.whatsapp !== frm.doc.mobile_no) {
        frm.set_value("whatsapp", frm.doc.mobile_no);
    }
}
