// FX Job Expense form (client ask, 31-Dec-2026): one linked box each for Job Card No, Booking No,
// Ticket No and Service Engineer Name, and a Job Card picker that says what each card is about.

frappe.ui.form.on("FX Job Expense", {
	refresh(frm) {
		// Each of these is held twice, as a link and as its number; one box each is enough here.
		// The hidden ones stay for the list view and for fetching.
		["job_card_no", "booking", "ticket"].forEach((field) => frm.toggle_display(field, false));
		fx_show_as_link(frm, "booking_no", (doc) =>
			doc.booking && frappe.utils.get_form_link("FX Technician Booking", doc.booking));
		fx_show_as_link(frm, "ticket_no", (doc) =>
			doc.ticket && `/helpdesk/tickets/${encodeURIComponent(doc.ticket)}`);
		fx_show_as_link(frm, "technician_name", (doc) =>
			doc.technician && frappe.utils.get_form_link("Employee", doc.technician));
		fx_job_card_picker(frm);
	},
	// the job card may hand over the ticket without its number, so fill it from the link
	ticket: fx_fill_ticket_no,
	ticket_no: fx_fill_ticket_no,
});

function fx_fill_ticket_no(frm) {
	if (frm.doc.ticket && !frm.doc.ticket_no) frm.set_value("ticket_no", frm.doc.ticket);
}

// The Link field itself is hidden, so the readable value carries the link to its record
function fx_show_as_link(frm, fieldname, href) {
	const df = frappe.meta.get_docfield(frm.doctype, fieldname);
	if (!df) return;
	df.formatter = (value, field, options, doc) => {
		if (!value) return "";
		const text = frappe.utils.escape_html(value);
		const url = doc && href(doc);
		return url ? `<a href="${url}">${text}</a>` : text;
	};
	frm.refresh_field(fieldname);
}

function fx_job_card_picker(frm) {
	frm.set_query("job_card", () => ({
		query: "sas_forcex_fleeto.forcex_fleeto.doctype.fx_job_expense.fx_job_expense.job_card_query",
	}));
	const control = frm.get_field("job_card");
	if (!control || !control.merge_duplicates || control.fx_named_rows) return;
	control.fx_named_rows = true;
	const merge = control.merge_duplicates.bind(control);
	control.merge_duplicates = (results) => merge(results).map(fx_job_card_row);
}

// Frappe puts the record's internal ID at the start of the grey line, so the row is redrawn
// without it: number and subject on top, the rest beneath. The stored value is unchanged.
function fx_job_card_row(row) {
	const prefix = `${row.value}, `;
	if (!(row.description || "").startsWith(prefix)) return row; // "Create new" and the like
	const [subject, details] = row.description.slice(prefix.length).split("\n");
	const escape = frappe.utils.escape_html;
	const first = [row.label, subject].filter(Boolean).map(escape).join(", ");
	const second = details ? `<br><span class="small">${escape(details)}</span>` : "";
	return { ...row, description: "", html: `<strong>${first}</strong>${second}` };
}
