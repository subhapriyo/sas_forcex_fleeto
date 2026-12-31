// FX Vehicle Registry (Desk form) — client ask, 17-Dec-2026, reworked 29-Dec-2026.
//
// Mobile/WhatsApp/Email/Aadhaar/Dealer/GST are now plain read-only fetch_from
// fields off the new "customer" Link (Customer Information section) - Frappe's own
// fetch_from mechanism re-fills them whenever the Customer changes, so there is no client
// script left to write for that. The old "Same as Mobile" checkbox is hidden (fx_vehicle_
// registry.json) rather than removed, so no code here needs to touch it either. The old
// "Customer Name" field is also hidden there (client ask, 29-Dec-2026) - it's still read
// and written for existing vehicles' historical data, it's just not shown on the form
// anymore, since new entries always go through the "customer" Link instead.

frappe.ui.form.on("FX Vehicle Registry", {
	model(frm) {
		const jobs = [fx_clear_mismatched_product(frm), fx_populate_components_from_bom(frm)].filter(Boolean);
		return jobs.length ? fx_vehicle_busy(Promise.all(jobs)) : undefined;
	},
	product_name(frm) {
		return fx_vehicle_busy(fx_fill_chemistry_then_populate(frm));
	},
	invoice_date(frm) {
		fx_populate_components_from_bom(frm);
	},
	dealer(frm) {
		return fx_vehicle_busy(fx_prefill_bp_chain(frm));
	},
	customer(frm) {
		const work = Promise.all([fx_fill_parties_from_customer(frm), fx_fill_customer_address(frm)]);
		return frm.doc.customer ? fx_vehicle_busy(work) : work; // clearing the field fetches nothing
	},
	refresh(frm) {
		fx_filter_product_by_model(frm);
		fx_add_customer_button(frm);
		fx_set_party_queries(frm);
		fx_show_chassis_no(frm);
		fx_highlight_chassis_no(frm);
		fx_size_customer_address(frm);
		fx_show_empty_fields(frm);
		fx_show_tickets(frm);
	},
});

// The shared loader comes with the Desk scripts; a page cached from before it still works without
function fx_vehicle_busy(work) {
	return frappe.fx_busy ? frappe.fx_busy(work) : work;
}

// System-filled fields that keep their place in the layout while still empty, so that the three
// columns don't change shape as data arrives.
const FX_ALWAYS_SHOWN_FIELDS = ["mobile", "whatsapp", "email", "aadhaar_last4", "customer_dealer",
	"customer_address", "customer_gst", "dealer_code", "invoice_distributor_code",
	"invoice_cnf_code", "btp_code", "bd", "bd_code"];

// Frappe hides an empty read-only field when "Hide Empty Read-Only Fields" is on. These ones
// should be visible from the start, so only that rule is overridden, and only on this form:
// fields hidden on purpose (hidden / depends_on) stay hidden.
function fx_show_empty_fields(frm) {
	FX_ALWAYS_SHOWN_FIELDS.forEach((fieldname) => {
		const field = frm.get_field(fieldname);
		if (!field || field.fx_always_shown) return;
		const get_status = field.get_status.bind(field);
		field.get_status = (explain) => {
			const status = get_status(explain);
			const on_purpose = field.df.hidden || field.df.hidden_due_to_dependency;
			return status === "None" && !on_purpose && !frm.doc[fieldname] ? "Read" : status;
		};
		field.fx_always_shown = true;
		field.refresh();
	});
}

// Chassis No is how a vehicle is identified everywhere else, so it is tinted to stand out.
// Frappe hides the field a saved record is named after. It is shown again (read-only):
// the number is corrected by renaming the vehicle.
function fx_show_chassis_no(frm) {
	frm.toggle_display("chassis_no", true);
}

function fx_highlight_chassis_no(frm) {
	const field = frm.get_field("chassis_no");
	if (!field || !field.$wrapper) return;
	field.$wrapper.find("input, .like-disabled-input").css({ background: "#fff8e1", "border": "1px solid #f0b429", "font-weight": "bold" });
	field.$wrapper.find(".control-label").css("font-weight", "bold");
}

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
	return frappe.call({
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
	if (!frm.doc.product_name) return fx_populate_components_from_bom(frm);
	return frappe.db.get_value("FX Vehicle Product", frm.doc.product_name,
		["model", "volt", "ah", "colour", "battery_chemistry"]).then(({ message }) => {
		if (message) {
			["model", "volt", "ah", "colour", "battery_chemistry"].forEach((field) => {
				if (!frm.doc[field] && message[field]) frm.set_value(field, message[field]);
			});
		}
		return fx_populate_components_from_bom(frm);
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
	return frappe.db.get_value("Customer", frm.doc.dealer, ["fx_distributor", "fx_cnf"]).then(({ message }) => {
		if (!message) return;
		if (message.fx_distributor) frm.set_value("invoice_distributor", message.fx_distributor);
		if (message.fx_cnf) frm.set_value("invoice_cnf", message.fx_cnf);
	});
}

// The picked Customer's Dealer, Distributor and C&F go into the invoice party fields (client ask,
// 31-Dec-2026). Only empty fields, or ones an earlier pick filled, are touched: what was typed or
// imported from an invoice stays.
async function fx_fill_parties_from_customer(frm) {
	const customer = frm.doc.customer;
	const parties = await fx_customer_parties(customer);
	if (frm.doc.customer !== customer) return; // another Customer was picked while loading

	// frm is reused from one document to the next, so remember which one was filled
	const last = (frm.fx_filled && frm.fx_filled.name === frm.doc.name && frm.fx_filled.values) || {};
	// Decide what may be written before writing: setting the Dealer makes its own handler fill
	// Distributor and C&F, which would then look like values someone had typed.
	const writable = ["dealer", "invoice_distributor", "invoice_cnf"]
		.filter((field) => !frm.doc[field] || frm.doc[field] === last[field]);
	const filled = {};
	for (const field of writable) {
		filled[field] = parties[field] || "";
		if ((frm.doc[field] || "") !== filled[field]) await frm.set_value(field, filled[field]);
	}
	frm.fx_filled = { name: frm.doc.name, values: filled };
}

// The whole postal address, built on the server from the Customer's address fields.
async function fx_fill_customer_address(frm) {
	const customer = frm.doc.customer;
	const method = "sas_forcex_fleeto.forcex_fleeto.doctype.fx_vehicle_registry.fx_vehicle_registry.customer_full_address";
	const address = customer ? (await frappe.call({ method, args: { customer } })).message || "" : "";
	if (frm.doc.customer !== customer) return; // another Customer was picked while loading
	if ((frm.doc.customer_address || "") !== address) await frm.set_value("customer_address", address);
}

// A read-only Text field is only as tall as its content; give it the height of a text area.
function fx_size_customer_address(frm) {
	frm.get_field("customer_address").$wrapper.find(".control-value").css("min-height", "6em");
}

async function fx_customer_parties(customer) {
	if (!customer) return {};
	const api = "sas_forcex_fleeto.forcex_fleeto.integrations.helpdesk.";
	const ask = async (method, name) =>
		(await frappe.call({ method: api + method, args: { customer: name } })).message || {};
	const own = await ask("customer_dealer", customer);
	const chain = own.dealer ? await ask("bp_chain", own.dealer) : {};
	const distributor = chain.fx_distributor || own.distributor;
	// a Dealer without its own C&F still gets the Distributor's
	const cnf = chain.fx_cnf || (distributor ? (await ask("bp_chain", distributor)).fx_cnf : "");
	return { dealer: own.dealer, invoice_distributor: distributor, invoice_cnf: cnf };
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
	return frappe.db.get_value("FX Vehicle Product", frm.doc.product_name, "model").then(({ message }) => {
		if (message && message.model !== frm.doc.model) {
			frm.set_value("product_name", "");
		}
	});
}

// Add Customer, beside the "customer" Link field's own input box (client ask, 29-Dec-2026:
// the first try flexed the field's whole .control-input-wrapper, which also squeezed the
// field's description paragraph into the same row, in the wrong place (see 29-Dec-2026
// follow-up screenshot). Fix: lift out only the .control-input element (the actual combo-
// box, nothing else) into a brand-new flex row alongside the button, and leave the rest of
// the field - including its description text below - exactly where Frappe put it. Mirrors
// the Helpdesk Ticket page's own "Add Customer" popup (Customer Name, Mobile No, Same as
// Mobile, WhatsApp, Email - creates an HD Customer, never a plain Customer: see
// sas_forcex_fleeto...integrations.helpdesk.py's QUICK_CREATE_POPUP). Unlike that portal (a
// standalone Vue app with no frappe.ui.Dialog available), this is an ordinary Desk form, so
// a real frappe.ui.Dialog is the natural fit here instead of the portal's hand-rolled
// vanilla-JS popup renderer.
function fx_add_customer_button(frm) {
	const field = frm.get_field("customer");
	if (!field || !field.$wrapper) return;
	if (field.$wrapper.find(".fx-add-customer-btn").length) return; // idempotent across refreshes
	const $controlInput = field.$wrapper.find(".control-input").first();
	if (!$controlInput.length) return;
	// A dedicated row holding just the combo-box and the button - nothing else from the
	// field (label, description, etc.) is touched or moved.
	const $row = $('<div class="fx-add-customer-row" style="display:flex;align-items:center;gap:6px;"></div>');
	$controlInput.before($row);
	$row.append($controlInput);
	$controlInput.css({ flex: "1", "min-width": "0" });
	const $btn = $(
		'<button type="button" class="btn btn-xs btn-default fx-add-customer-btn" '
		+ 'style="flex:none;white-space:nowrap;" title="' + __("Add Customer") + '">+ ' + __("Add") + "</button>"
	);
	$btn.on("click", () => fx_open_add_customer_dialog(frm));
	$row.append($btn);
}

function fx_open_add_customer_dialog(frm) {
	const dialog = new frappe.ui.Dialog({
		title: __("Add Customer"),
		fields: [
			{ fieldname: "customer_name", fieldtype: "Data", label: __("Customer Name"), reqd: 1 },
			{ fieldname: "mobile_no", fieldtype: "Data", label: __("Mobile No") },
			{ fieldname: "same_as_mobile", fieldtype: "Check", label: __("Same as Mobile (for WhatsApp)") },
			{ fieldname: "whatsapp", fieldtype: "Data", label: __("WhatsApp No") },
			{ fieldname: "email_id", fieldtype: "Data", label: __("Email ID") },
			// same optional Dealer as the Ticket page's popup; only existing Dealers can be picked
			{ fieldname: "dealer", fieldtype: "Link", options: "Customer", label: __("Dealer (optional)"),
				only_select: 1,
				get_query: () => ({
					query: "sas_forcex_fleeto.forcex_fleeto.api.party.party_query",
					filters: { group: "Dealer" },
				}) },
		],
		primary_action_label: __("Save"),
		primary_action(values) {
			if (values.same_as_mobile) values.whatsapp = values.mobile_no;
			frappe.call({
				method: "frappe.client.insert",
				args: { doc: { doctype: "HD Customer", customer_type: "End Customer", ...values } },
			}).then(({ message }) => {
				if (message && message.name) {
					frm.set_value("customer", message.name);
					dialog.hide();
				}
			});
		},
	});
	dialog.fields_dict.same_as_mobile.df.onchange = () => {
		const checked = dialog.get_value("same_as_mobile");
		dialog.set_df_property("whatsapp", "read_only", checked ? 1 : 0);
		if (checked) dialog.set_value("whatsapp", dialog.get_value("mobile_no"));
	};
	dialog.fields_dict.mobile_no.df.onchange = () => {
		if (dialog.get_value("same_as_mobile")) dialog.set_value("whatsapp", dialog.get_value("mobile_no"));
	};
	dialog.show();
}

// Dealer / Distributor / C&F list only what is related to each other (api/party.py). "dealer" here
// is "Distributor / Dealer Name" and may hold either, so it stays unfiltered until a Distributor
// or C&F is picked.
function fx_set_party_queries(frm) {
	const query = "sas_forcex_fleeto.forcex_fleeto.api.party.party_query";
	const picked = () => ({ dealer: frm.doc.dealer, distributor: frm.doc.invoice_distributor, cnf: frm.doc.invoice_cnf });
	frm.set_query("dealer", () => (frm.doc.invoice_distributor || frm.doc.invoice_cnf
		? { query, filters: { group: "Dealer", ...picked() } } : {}));
	frm.set_query("invoice_distributor", () => ({ query, filters: { group: "Distributor", ...picked() } }));
	frm.set_query("invoice_cnf", () => ({ query, filters: { group: "C&F", ...picked() } }));
}

// Tickets tab: a read-only list of this vehicle's tickets, linked by the Vehicle field or by the
// typed chassis. get_list applies the user's own permissions on HD Ticket.
async function fx_show_tickets(frm) {
	const field = frm.get_field("tickets_html");
	if (!field || frm.is_new()) return;
	const vehicle = frm.doc.name;
	field.$wrapper.html(""); // the form is reused: never show the previous vehicle's tickets
	const tickets = await frappe.db.get_list("HD Ticket", {
		fields: ["name", "subject", "status", "ticket_type", "creation"],
		or_filters: [["fx_vehicle", "=", vehicle], ["fx_chassis_no", "=", vehicle]],
		order_by: "creation desc",
		limit: 500,
	});
	if (frm.doc.name !== vehicle) return;
	field.$wrapper.html(fx_tickets_table(tickets));
}

function fx_tickets_table(tickets) {
	if (!tickets.length) return `<p class="text-muted">${__("No tickets for this vehicle yet.")}</p>`;
	const text = (value) => frappe.utils.escape_html(String(value || ""));
	const head = ["ID", "Subject", "Status", "Type", "Created on"].map((label) => `<th>${__(label)}</th>`);
	const rows = tickets.map((t) => `<tr>
		<td><a href="/helpdesk/tickets/${encodeURIComponent(t.name)}" target="_blank">${text(t.name)}</a></td>
		<td>${text(t.subject)}</td><td>${text(t.status)}</td><td>${text(t.ticket_type)}</td>
		<td>${text(frappe.datetime.str_to_user(t.creation))}</td></tr>`);
	return `<div class="table-responsive"><table class="table table-bordered table-hover">
		<thead><tr>${head.join("")}</tr></thead><tbody>${rows.join("")}</tbody></table></div>`;
}
