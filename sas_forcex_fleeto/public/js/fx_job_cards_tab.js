// Job Cards tab (client ask, 31-Dec-2026): the visits of a vehicle, an HD Customer or a service
// engineer, read-only. get_list applies the user's own permissions.

frappe.ui.form.on("FX Vehicle Registry", {
	refresh: (frm) => fx_show_job_cards(frm, "job_cards_html", "chassis_no",
		[["vehicle", "=", frm.doc.name], ["chassis_no", "=", frm.doc.name]]),
});
frappe.ui.form.on("HD Customer", {
	refresh: (frm) => fx_show_job_cards(frm, "fx_job_cards_html", "hd_customer", [["hd_customer", "=", frm.doc.name]]),
});
frappe.ui.form.on("Employee", {
	refresh: (frm) => fx_show_job_cards(frm, "fx_job_cards_html", "technician_name", [["technician", "=", frm.doc.name]]),
});

// `own` is the column that would only repeat the record being looked at
async function fx_show_job_cards(frm, fieldname, own, or_filters) {
	const field = frm.get_field(fieldname);
	if (!field || frm.is_new() || !frappe.model.can_read("FX Job Card")) return;
	const record = frm.doc.name;
	field.$wrapper.html(""); // the form is reused: never show the previous record's cards
	const cards = await frappe.db.get_list("FX Job Card", {
		fields: ["name", "job_card_no", "ticket_no", "arrival_time", "creation", "chassis_no", "hd_customer",
			"technician_name", "vehicle_status", "docstatus"],
		or_filters,
		order_by: "creation desc",
		limit: 500,
	});
	const expenses = cards.length && frappe.model.can_read("FX Job Expense")
		? await frappe.db.get_list("FX Job Expense", {
			fields: ["job_card", "grand_total"],
			filters: [["job_card", "in", cards.map((c) => c.name)], ["docstatus", "<", 2]],
			limit: 500,
		})
		: [];
	if (frm.doc.name !== record) return;
	field.$wrapper.html(fx_job_cards_table(cards, expenses, own));
}

function fx_job_cards_table(cards, expenses, own) {
	if (!cards.length) return `<p class="text-muted">${__("No job cards yet.")}</p>`;
	const text = (value) => frappe.utils.escape_html(String(value || ""));
	const totals = Object.fromEntries(expenses.map((e) => [e.job_card, e.grand_total]));
	const columns = [
		["job_card_no", __("Job Card No"), (c) =>
			`<a href="${frappe.utils.get_form_link("FX Job Card", c.name)}">${text(c.job_card_no || c.name)}</a>`],
		["date", __("Visit Date"), (c) =>
			text(frappe.datetime.str_to_user(String(c.arrival_time || c.creation || "").slice(0, 10)))],
		["ticket_no", __("Ticket No"), (c) =>
			c.ticket_no ? `<a href="/helpdesk/tickets/${encodeURIComponent(c.ticket_no)}">${text(c.ticket_no)}</a>` : ""],
		["chassis_no", __("Chassis No"), (c) => text(c.chassis_no)],
		["hd_customer", __("Customer"), (c) => text(c.hd_customer)],
		["technician_name", __("Service Engineer"), (c) => text(c.technician_name)],
		["vehicle_status", __("Vehicle Status"), (c) => text(c.vehicle_status)],
		["docstatus", __("Card"), (c) => [__("Draft"), __("Submitted"), __("Cancelled")][c.docstatus] || ""],
		["travel", __("Expense"), (c) => text(totals[c.name])],
	].filter(([key]) => key !== own);
	const head = columns.map(([, label]) => `<th>${label}</th>`).join("");
	const rows = cards.map((c) => `<tr>${columns.map(([, , cell]) => `<td>${cell(c)}</td>`).join("")}</tr>`);
	return `<div class="table-responsive"><table class="table table-bordered table-hover text-nowrap">
		<thead><tr>${head}</tr></thead><tbody>${rows.join("")}</tbody></table></div>`;
}
