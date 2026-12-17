// FX Technician Booking — #56 (audit follow-up, 15-Dec-2026): once a ticket is picked, show its
// details (type, stage, chassis, customer...) read-only, so the coordinator can see what they are
// booking against without the fields being editable from this form.

frappe.ui.form.on("FX Technician Booking", {
	refresh(frm) {
		render_ticket_summary(frm);
		fx_native_time_picker(frm, "from_time");
		fx_native_time_picker(frm, "to_time");
		fx_set_ticket_query(frm);
	},
	ticket(frm) {
		render_ticket_summary(frm);
	},
	from_time(frm) {
		if (!frm.doc.from_time) return;
		frm.set_value("to_time", fx_add_an_hour(frm.doc.from_time));
	},
});

// Native time picker (client ask, 17-Dec-2026): Frappe\u2019s own picker is a 3-slider popover that
// is fiddly on a phone. A native <input type="time"> is a tap-friendly scroller on mobile and a
// simple spinner on desktop - so we swap the control\u2019s input for a plain native one.
// Frappe rebuilds its own input on every refresh, so this re-applies there too.
function fx_native_time_picker(frm, fieldname) {
	const field = frm.get_field(fieldname);
	if (!field || !field.$input) return;
	if (field.$input.attr("type") === "time") return; // already swapped on this render

	// .clone() (no args) drops Frappe\u2019s own click/focus handlers, which is what opens the
	// slider popover - a plain input is left behind.
	const $native = field.$input.clone();
	$native.attr("type", "time");
	$native.val(fx_to_html_time(frm.doc[fieldname]));
	$native.prop("disabled", field.$input.prop("disabled"));
	$native.on("change", () => {
		frm.set_value(fieldname, fx_from_html_time($native.val()));
	});
	field.$input.replaceWith($native);
	field.$input = $native;
}

function fx_to_html_time(value) {
	// Frappe stores a Time field as "HH:MM:SS"; <input type="time"> wants "HH:MM".
	return value ? value.slice(0, 5) : "";
}

function fx_from_html_time(value) {
	return value ? value + ":00" : "";
}

function fx_add_an_hour(time_str) {
	const [h, m, s] = time_str.split(":").map(Number);
	const total = (h * 3600 + m * 60 + (s || 0) + 3600) % 86400;
	const hh = String(Math.floor(total / 3600)).padStart(2, "0");
	const mm = String(Math.floor((total % 3600) / 60)).padStart(2, "0");
	const ss = String(total % 60).padStart(2, "0");
	return `${hh}:${mm}:${ss}`;
}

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


// Default ticket filter (client ask, 17-Dec-2026): Closed tickets, and tickets that already
// have a booking, are hidden from the Ticket picker unless their own checkbox is ticked.
// Re-set on every refresh so it reads the checkboxes' current values each time the picker opens.
function fx_set_ticket_query(frm) {
    frm.set_query("ticket", () => ({
        query: "sas_forcex_fleeto.forcex_fleeto.doctype.fx_technician_booking.fx_technician_booking.ticket_query",
        filters: {
            show_closed_tickets: frm.doc.show_closed_tickets,
            show_already_booked_tickets: frm.doc.show_already_booked_tickets,
            booking_name: frm.doc.name,
        },
    }));
}
