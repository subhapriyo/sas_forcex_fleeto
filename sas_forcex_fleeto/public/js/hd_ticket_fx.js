// HD Ticket (Desk form) — FLEETO service & warranty behaviour.
//
// Loaded via hooks.py doctype_js. Agents work tickets in Helpdesk (review 3-Dec-2026): this
// form forwards there unless ?desk=1 is in the address (administrators fixing data). When it
// does stay open, it offers the same stage buttons and part actions as Helpdesk.
// Business rules stay on the SERVER (integrations/helpdesk.py); this file only adds:
//   1. Konnect lookup: find the vehicle, add the matched serial as a claimed part
//   2. evidence hint while the warranty claim is still Draft
//   3. one button per allowed next stage
//   4. per-part actions: inspect a part, approve or refuse goodwill for an expired part
//   5. Dealer/Distributor/C&F hierarchy filtering (client ask, 29-Dec-2026 - see below)
//
// Client ask, 29-Dec-2026: fx_dealer / fx_distributor / fx_cnf each list only the parties related
// to what is picked in the other two (rule: api/party.py).

const FX_API = "sas_forcex_fleeto.forcex_fleeto.integrations.helpdesk.";
const FX_LANES = ["Service", "Warranty"];
const FX_EVIDENCE_BY_CLAIM = {
	"Customer Claim": "fx_customer_invoice",
	"Instore - Dealer": "fx_distributor_invoice",
	"Instore - Distributor": "fx_tally_invoice",
	"Instore - C&F": "fx_tally_invoice", // kept in step with services/warranty_rules.EVIDENCE_RULES
};
const FX_GOODWILL_ROLE = "FX Operations Head";

const FX_PARTY_QUERY = "sas_forcex_fleeto.forcex_fleeto.api.party.party_query";

// One screen (review 3-Dec-2026, again 9-Dec): tickets are worked in Helpdesk only. The Desk form
// forwards there; a System Manager may add ?desk=1 to the address to stay (fixing data).
function fx_stay_on_desk() {
	return new URLSearchParams(window.location.search).get("desk") === "1" && frappe.user.has_role("System Manager");
}

frappe.ui.form.on("HD Ticket", {
	onload(frm) {
		if (!frm.is_new() && !fx_stay_on_desk()) window.location.replace("/helpdesk/tickets/" + encodeURIComponent(frm.doc.name));
	},
	refresh(frm) {
		if (!FX_LANES.includes(frm.doc.ticket_type)) return;
		frm.add_custom_button(__("Konnect Lookup"), () => fx_lookup(frm), __("FLEETO"));
		fx_set_party_queries(frm);
		if (frm.is_new()) return;
		fx_stage_buttons(frm);
		fx_part_buttons(frm);
		fx_evidence_hint(frm);
	},
	customer: fx_fill_from_customer,
	fx_claim_for: fx_evidence_hint,
	fx_customer_invoice: fx_evidence_hint,
	fx_distributor_invoice: fx_evidence_hint,
	fx_tally_invoice: fx_evidence_hint,
	fx_component_photo: fx_evidence_hint,
	fx_odometer_photo: fx_evidence_hint,
	fx_parts_remove: fx_evidence_hint,
});

// Picking a Customer shows its Mobile No, Dealer, Distributor and C&F at once; the server does the same on save.
function fx_fill_from_customer(frm) {
	if (!frm.doc.customer) return;
	const work = frappe.db.get_value("HD Customer", frm.doc.customer, ["dealer", "distributor", "mobile_no"]).then(({ message }) => {
		if (!message) return;
		if (message.mobile_no && !frm.doc.fx_mobile) frm.set_value("fx_mobile", message.mobile_no);
		const dealer = message.dealer;
		if (!dealer) {
			if (message.distributor) frm.set_value("fx_distributor", message.distributor);
			return;
		}
		return frappe.db.get_value("Customer", dealer, ["fx_distributor", "fx_cnf"]).then(({ message: party }) => {
			frm.set_value({ fx_dealer: dealer, fx_distributor: party.fx_distributor, fx_cnf: party.fx_cnf });
		});
	});
	return frappe.fx_busy ? frappe.fx_busy(work) : work;
}

function fx_set_party_queries(frm) {
	Object.entries({ fx_dealer: "Dealer", fx_distributor: "Distributor", fx_cnf: "C&F" }).forEach(([field, group]) => {
		frm.set_query(field, () => ({
			query: FX_PARTY_QUERY,
			filters: { group, dealer: frm.doc.fx_dealer, distributor: frm.doc.fx_distributor, cnf: frm.doc.fx_cnf },
		}));
	});
}

function fx_stage_buttons(frm) {
	frappe.call(FX_API + "next_stages", { ticket: frm.doc.name }).then(({ message: next }) => {
		(next || []).forEach((stage) => {
			frm.add_custom_button(__(stage), () => {
				const method = stage === "Material Received" ? "receive_material" : "set_stage";
				frappe.confirm(__("Move ticket to {0}?", [__(stage)]), () =>
					frappe.call(FX_API + method, { ticket: frm.doc.name, stage }).then(() => frm.reload_doc())
				);
			}, __("Stage: {0}", [__(frm.doc.fx_stage || "Draft")]));
		});
	});
}

// Buttons for the parts that are waiting on someone: an inspector, or the goodwill approver.
function fx_part_buttons(frm) {
	const parts = frm.doc.fx_parts || [];
	parts
		.filter((p) => p.state === "To Inspect" && !p.inspection)
		.forEach((p) =>
			frm.add_custom_button(__("Inspect {0}", [p.serial_no]), () =>
				frappe.new_doc("FX Material Inspection", { ticket: frm.doc.name, serial_no: p.serial_no })
			, __("Parts"))
		);
	if (!frappe.user.has_role(FX_GOODWILL_ROLE)) return;
	parts
		.filter((p) => p.state === "Goodwill Pending")
		.forEach((p) => {
			const decide = (approve) =>
				frappe
					.call(FX_API + "decide_goodwill", { ticket: frm.doc.name, part: p.name, approve: approve ? 1 : 0 })
					.then(() => frm.reload_doc());
			frm.add_custom_button(__("Approve goodwill: {0}", [p.serial_no]), () => decide(true), __("Parts"));
			frm.add_custom_button(__("Refuse goodwill: {0}", [p.serial_no]), () => decide(false), __("Parts"));
		});
}

// Finds the vehicle in the Konnect data; a matched serial is added as a new claimed part.
function fx_lookup(frm) {
	const d = new frappe.ui.Dialog({
		title: __("Konnect Lookup"),
		fields: [
			{ fieldname: "search_by", fieldtype: "Select", label: __("Search By"), default: "Serial Number",
				options: "Serial Number\nInvoice Number\nChassis No\nCustomer Mobile" },
			{ fieldname: "query", fieldtype: "Data", label: __("Lookup Query"), reqd: 1 },
		],
		primary_action_label: __("Search"),
		primary_action: ({ search_by, query }) =>
			frappe.call("sas_forcex_fleeto.forcex_fleeto.api.intake.lookup_vehicle", { search_by, query })
				.then(({ message: hits }) => {
					if (!hits || !hits.length) {
						frappe.show_alert({ message: __("No vehicle found in Konnect data"), indicator: "orange" });
						return;
					}
					const hit = hits[0]; // first match; the alert says when there were more
					frm.set_value("fx_vehicle", hit.name);
					const already = (frm.doc.fx_parts || []).some((p) => p.serial_no === hit.matched_serial);
					if (hit.matched_serial && !already) {
						const row = frm.add_child("fx_parts", {
							serial_no: hit.matched_serial, component_type: hit.matched_component_type,
						});
						frm.refresh_field("fx_parts");
						frappe.show_alert({ message: __("Added part {0}: describe the issue on its row", [row.serial_no]),
							indicator: "green" });
					}
					if (hits.length > 1) frappe.show_alert(__("{0} vehicles matched; using {1}", [hits.length, hit.name]));
					fx_evidence_hint(frm);
					d.hide();
				}),
	});
	d.show();
}

function fx_evidence_hint(frm) {
	if (frm.doc.ticket_type !== "Warranty" || (frm.doc.fx_stage || "Draft") !== "Draft") return;
	const missing = [];
	if (!(frm.doc.fx_parts || []).length) missing.push(__("at least one Claimed Part"));
	const inv = FX_EVIDENCE_BY_CLAIM[frm.doc.fx_claim_for || "Customer Claim"];
	if (!frm.doc[inv]) missing.push(frappe.meta.get_label(frm.doctype, inv));
	if (!frm.doc.fx_component_photo && !frm.doc.fx_odometer_photo) missing.push(__("Component or Odometer Photo"));
	frm.dashboard.set_headline(
		missing.length
			? `<span class="text-danger">${__("Required before submit")}: ${missing.join(", ")}</span>`
			: `<span class="text-success">${__("Evidence complete")}</span>`
	);
}
