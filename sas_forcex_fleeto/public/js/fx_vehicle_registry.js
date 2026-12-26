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
		fx_populate_components_from_bom(frm);
	},
	product_name(frm) {
		fx_fill_chemistry_then_populate(frm);
	},
	invoice_date(frm) {
		fx_populate_components_from_bom(frm);
	},
	dealer(frm) {
		fx_prefill_bp_chain(frm);
	},
	refresh(frm) {
		fx_sync_whatsapp(frm);
		fx_filter_product_by_model(frm);
	},
});

// Live Components-from-BOM preview, and live Warranty End (client ask, 26-Dec-2026).
//
// On a brand-new, unsaved Vehicle Registry, picking a Model/Product should show the
// Components grid immediately, without requiring a save first - the server only ever
// runs this logic in validate(). preview_components() mirrors that same logic read-only.
// Restricted to new docs: an existing vehicle's merge/stale-part protections (audit F1,
// 15-Dec-2026) only run server-side on save, so re-running this on a saved vehicle could
// show a preview that does not match what save() would actually do.
frappe.ui.form.on("FX Vehicle Component", {
	warranty_start(frm, cdt, cdn) {
		fx_recalc_warranty_end(frm, cdt, cdn);
	},
	warranty_months(frm, cdt, cdn) {
		fx_recalc_warranty_end(frm, cdt, cdn);
	},
});

function fx_populate_components_from_bom(frm) {
	if (!frm.is_new() || !frm.doc.model) return;
	frappe.call({
		method: "sas_forcex_fleeto.forcex_fleeto.doctype.fx_vehicle_registry.fx_vehicle_registry.preview_components",
		args: {
			model: frm.doc.model,
			battery_chemistry: frm.doc.battery_chemistry,
			invoice_date: frm.doc.invoice_date,
		},
	}).then(({ message }) => {
		if (!message) return;
		frm.clear_table("components");
		message.forEach((row) => frm.add_child("components", row));
		frm.refresh_field("components");
	});
}

// Product Description also carries the vehicle's chemistry (Lead Acid / Lithium Ferro
// Phosphate / Nickel Manganese Cobalt); the BOM preview needs that before it can show the
// right battery/charger type, so fetch it from the Product before populating.
function fx_fill_chemistry_then_populate(frm) {
	if (!frm.doc.product_name) {
		fx_populate_components_from_bom(frm);
		return;
	}
	frappe.db.get_value("FX Vehicle Product", frm.doc.product_name,
		["model", "volt", "ah", "colour", "battery_chemistry"]).then(({ message }) => {
		if (message) {
			["model", "volt", "ah", "colour", "battery_chemistry"].forEach((field) => {
				if (!frm.doc[field] && message[field]) frm.set_value(field, message[field]);
			});
		}
		fx_populate_components_from_bom(frm);
	});
}

function fx_recalc_warranty_end(frm, cdt, cdn) {
	const row = locals[cdt][cdn];
	if (!row.warranty_start || !row.warranty_months) return;
	frappe.call({
		method: "sas_forcex_fleeto.forcex_fleeto.doctype.fx_vehicle_registry.fx_vehicle_registry.compute_warranty_end",
		args: { warranty_start: row.warranty_start, warranty_months: row.warranty_months },
	}).then(({ message }) => {
		if (message) frappe.model.set_value(cdt, cdn, "warranty_end", message);
	});
}

// BP-hierarchy prefill (client ask, 26-Dec-2026): picking the Dealer should fill in its
// Distributor and C&F automatically, the same way product_name already fills chemistry/
// volt/ah/colour. The Customer master already carries this chain (fx_distributor, fx_cnf -
// see install.py), set once per Business Partner at import time; this just walks it. The
// matching BP Code fields (invoice_distributor_code, invoice_cnf_code) are plain
// fetch_from fields on those links, so they update on their own once these are set.
function fx_prefill_bp_chain(frm) {
	if (!frm.doc.dealer) return;
	frappe.db.get_value("Customer", frm.doc.dealer, ["fx_distributor", "fx_cnf"]).then(({ message }) => {
		if (!message) return;
		if (message.fx_distributor) frm.set_value("invoice_distributor", message.fx_distributor);
		if (message.fx_cnf) frm.set_value("invoice_cnf", message.fx_cnf);
	});
}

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
