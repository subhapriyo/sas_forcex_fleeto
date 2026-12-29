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
// Client ask, 29-Dec-2026: same BP-hierarchy cascading just added on HD Customer (dealer <->
// distributor) applies here too - fx_dealer/fx_distributor/fx_cnf already each carry their
// own static customer_group link_filters (Dealer/Distributor/C&F respectively), but none of
// them narrowed each other. Added below, same pattern as HD Customer's:
//   - fx_dealer chosen      -> fx_distributor narrows to that dealer's own fx_distributor
//   - fx_distributor chosen -> fx_dealer narrows to Customers (group Dealer) whose own
//                               fx_distributor equals the chosen Distributor
//                           -> fx_cnf narrows to that distributor's own fx_cnf
//   - fx_cnf chosen         -> fx_distributor narrows to Customers (group Distributor)
//                               whose own fx_cnf equals the chosen C&F
// fx_dealer is the most specific of the three, so when both it and fx_cnf could narrow
// fx_distributor, fx_dealer wins. As on HD Customer, the "nothing chosen yet" case still
// applies the base customer_group filter explicitly, or frm.set_query() would wipe out the
// Custom Field's own link_filters and show every Customer again.

const FX_API = "sas_forcex_fleeto.forcex_fleeto.integrations.helpdesk.";
const FX_LANES = ["Service", "Warranty"];
const FX_EVIDENCE_BY_CLAIM = {
	"Customer Claim": "fx_customer_invoice",
	"Instore - Dealer": "fx_distributor_invoice",
	"Instore - Distributor": "fx_tally_invoice",
	"Instore - C&F": "fx_tally_invoice", // kept in step with services/warranty_rules.EVIDENCE_RULES
};
const FX_GOODWILL_ROLE = "FX Operations Head";

const FX_DEALER_GROUP_FILTER = { customer_group: "Dealer" };
const FX_DISTRIBUTOR_GROUP_FILTER = { customer_group: "Distributor" };
const FX_CNF_GROUP_FILTER = { customer_group: "C&F" };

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
		fx_refresh_bp_hierarchy_filters(frm);
		if (frm.is_new()) return;
		fx_stage_buttons(frm);
		fx_part_buttons(frm);
		fx_evidence_hint(frm);
	},
	fx_dealer(frm) {
		fx_refresh_bp_hierarchy_filters(frm);
	},
	fx_distributor(frm) {
		fx_refresh_bp_hierarchy_filters(frm);
	},
	fx_cnf(frm) {
		fx_refresh_bp_hierarchy_filters(frm);
	},
	fx_claim_for: fx_evidence_hint,
	fx_customer_invoice: fx_evidence_hint,
	fx_distributor_invoice: fx_evidence_hint,
	fx_tally_invoice: fx_evidence_hint,
	fx_component_photo: fx_evidence_hint,
	fx_odometer_photo: fx_evidence_hint,
	fx_parts_remove: fx_evidence_hint,
});

function fx_refresh_bp_hierarchy_filters(frm) {
	// Dealer: narrowed to this ticket's chosen Distributor, if any.
	if (frm.doc.fx_distributor) {
		frm.set_query("fx_dealer", () => ({
			filters: { ...FX_DEALER_GROUP_FILTER, fx_distributor: frm.doc.fx_distributor },
		}));
	} else {
		frm.set_query("fx_dealer", () => ({ filters: FX_DEALER_GROUP_FILTER }));
	}

	// C&F: narrowed to the chosen Distributor's own fx_cnf, if any.
	if (frm.doc.fx_distributor) {
		frappe.db.get_value("Customer", frm.doc.fx_distributor, "fx_cnf").then((r) => {
			const linked_cnf = (r.message && r.message.fx_cnf) || null;
			frm.set_query("fx_cnf", () => ({ filters: { ...FX_CNF_GROUP_FILTER, name: linked_cnf || "" } }));
		});
	} else {
		frm.set_query("fx_cnf", () => ({ filters: FX_CNF_GROUP_FILTER }));
	}

	// Distributor: narrowed by Dealer first (most specific); else by C&F; else just the base filter.
	if (frm.doc.fx_dealer) {
		frappe.db.get_value("Customer", frm.doc.fx_dealer, "fx_distributor").then((r) => {
			const linked_distributor = (r.message && r.message.fx_distributor) || null;
			frm.set_query("fx_distributor", () => ({
				filters: { ...FX_DISTRIBUTOR_GROUP_FILTER, name: linked_distributor || "" },
			}));
		});
	} else if (frm.doc.fx_cnf) {
		frm.set_query("fx_distributor", () => ({
			filters: { ...FX_DISTRIBUTOR_GROUP_FILTER, fx_cnf: frm.doc.fx_cnf },
		}));
	} else {
		frm.set_query("fx_distributor", () => ({ filters: FX_DISTRIBUTOR_GROUP_FILTER }));
	}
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
