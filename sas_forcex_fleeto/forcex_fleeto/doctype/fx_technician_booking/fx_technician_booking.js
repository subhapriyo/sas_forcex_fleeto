// FX Technician Booking — #56 (audit follow-up, 15-Dec-2026): once a ticket is picked, show its
// details (type, stage, chassis, customer...) read-only, so the coordinator can see what they are
// booking against without the fields being editable from this form.

frappe.ui.form.on("FX Technician Booking", {
	refresh(frm) {
		render_ticket_summary(frm);
	},
	ticket(frm) {
		render_ticket_summary(frm);
	},
});

function render_ticket_summary(frm) {
	const field = frm.get_field("ticket_summary");
	if (!field) return;
	const $wrapper = field.$wrapper;

	if (!frm.doc.ticket) {
		$wrapper.empty();
		return;
	}

	$wrapper.html(`<div class="text-muted">${__("Loading ticket details...")}</div>`);
	frappe.call({
		method: "sas_forcex_fleeto.forcex_fleeto.integrations.helpdesk.booking_ticket_summary",
		args: { ticket: frm.doc.ticket },
		callback(r) {
			// The ticket field may have changed again while this call was in flight.
			if (frm.doc.ticket !== r.message?.ticket) return;
			$wrapper.html(summary_html(r.message));
		},
		error() {
			$wrapper.empty();
		},
	});
}

function summary_html(summary) {
	const row = (label, value) =>
		value
			? `<div class="row" style="margin:2px 0;">
				<div class="col-xs-4 text-muted">${frappe.utils.escape_html(label)}</div>
				<div class="col-xs-8">${frappe.utils.escape_html(value)}</div>
			   </div>`
			: "";

	return `<div class="fx-booking-ticket-summary"
		style="border:1px solid var(--border-color); border-radius:6px; padding:10px; background:var(--control-bg);">
		${row(__("Type"), summary.type)}
		${row(__("Stage"), summary.stage)}
		${row(__("Subject"), summary.subject)}
		${row(__("Customer"), summary.customer)}
		${row(__("Chassis"), summary.chassis)}
		${row(__("Raised By"), summary.raised_by)}
	</div>`;
}
