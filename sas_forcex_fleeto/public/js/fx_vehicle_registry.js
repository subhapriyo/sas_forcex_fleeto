// FX Vehicle Registry (Desk form) — client ask, 17-Dec-2026.
//
// Showroom staff often type the same number for Mobile and Whatsapp. "Same as Mobile" keeps
// Whatsapp in step with Mobile automatically (and locks the Whatsapp field so the two cannot
// drift apart by accident); unticking it hands the field back for a different number.

frappe.ui.form.on("FX Vehicle Registry", {
	same_as_mobile(frm) {
		fx_sync_whatsapp(frm);
	},
	mobile(frm) {
		if (frm.doc.same_as_mobile) fx_sync_whatsapp(frm);
	},
	model(frm) {
		fx_clear_mismatched_product(frm);
	},
	refresh(frm) {
		fx_sync_whatsapp(frm);
		fx_filter_product_by_model(frm);
	},
});

function fx_sync_whatsapp(frm) {
	frm.set_df_property("whatsapp", "read_only", frm.doc.same_as_mobile ? 1 : 0);
	if (frm.doc.same_as_mobile && frm.doc.whatsapp !== frm.doc.mobile) {
		frm.set_value("whatsapp", frm.doc.mobile);
	}
}


// Product Description, filtered by Model (client ask, 17-Dec-2026): only the FX Vehicle Product
// records that belong to the selected Model should be offered, instead of every product.
function fx_filter_product_by_model(frm) {
	frm.set_query("product_name", () => ({ filters: { model: frm.doc.model } }));
}

// Changing the Model can leave a previously-picked Product Description that belongs to a
// different model; clear it rather than leave a stale, no-longer-matching value in place.
function fx_clear_mismatched_product(frm) {
	if (!frm.doc.product_name) return;
	frappe.db.get_value("FX Vehicle Product", frm.doc.product_name, "model").then(({ message }) => {
		if (message && message.model !== frm.doc.model) {
			frm.set_value("product_name", "");
		}
	});
}
