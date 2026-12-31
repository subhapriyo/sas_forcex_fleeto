// FX Job Card — capture GPS and the address on arrival from the technician's phone.
// The browser asks for location permission once; Desk must be served over HTTPS.

frappe.ui.form.on("FX Job Card", {
	refresh(frm) {
		fx_set_booking_query(frm);
		fx_show_ticket_once(frm);
		fx_show_when_empty(frm, ["arrival_time", "departure_time", "arrival_address", "arrival_lat", "arrival_lng"]);
		fx_show_when_empty(frm, FX_VISIT_DETAILS);
		locate_own_draft(frm);
		complete_address(frm);
		if (frm.doc.docstatus === 0 && !frm.doc.arrival_time) {
			frm.add_custom_button(__("Mark Arrival (GPS)"), () => capture_location(frm, { arriving: true })).addClass("btn-primary");
		}
		// Arrival was typed in, or captured before addresses existed: fill the place, keep the time
		if (frm.doc.docstatus === 0 && frm.doc.arrival_time && !(frm.doc.arrival_lat && frm.doc.arrival_address)) {
			// A recorded position is proof of visit: look up its address rather than replace it
			frm.add_custom_button(__("Get Location"), () =>
				frm.doc.arrival_lat
					? fill_address(frm, frm.doc.arrival_lat, frm.doc.arrival_lng, fx_loader())
					: capture_location(frm)
			);
		}
		if (frm.doc.docstatus === 0 && frm.doc.arrival_time && !frm.doc.departure_time) {
			frm.add_custom_button(__("Mark Departure"), () => frm.set_value("departure_time", frappe.datetime.now_datetime()));
		}
	},
	technician: (frm) => locate_own_draft(frm),
	booking: (frm) => fill_visit_details(frm),
});

const FX_VISIT_DETAILS = [
	"customer_voice", "hd_customer", "mobile_no", "business_partner", "customer_address",
	"vehicle", "chassis_no", "model_name", "operating_voltage",
];

// Show who and which vehicle as soon as the booking is picked, not only after saving
function fill_visit_details(frm) {
	const { booking } = frm.doc;
	if (!booking) return frm.set_value(Object.fromEntries(FX_VISIT_DETAILS.map((field) => [field, ""])));
	return frappe.fx_busy(
		frappe
			.call({ method: "sas_forcex_fleeto.forcex_fleeto.doctype.fx_job_card.fx_job_card.booking_details", args: { booking } })
			// a slow answer for a booking that has since been changed is dropped
			.then(({ message }) => message && frm.doc.booking === booking && frm.set_value(message))
	);
}

// Booking picker (client ask, 18-Dec-2026): bold line is "Ticket No, Ticket Name" (via the
// Booking doctype's own title_field), grey line below is "Booking No,
// Technician Name" -- preceded by the raw record ID, which Frappe core always adds whenever
// show_title_field_in_link is on (see booking_query()'s docstring); accepted as-is per the
// client's decision (18-Dec-2026).
function fx_set_booking_query(frm) {
	frm.set_query("booking", () => ({
		query: "sas_forcex_fleeto.forcex_fleeto.doctype.fx_technician_booking.fx_technician_booking.booking_query",
	}));
}

// The ticket is held twice, as a link and as its number: show the number only, and link it.
// The hidden link stays for fetching and for the print.
function fx_show_ticket_once(frm) {
	frm.toggle_display?.("ticket", false);
	const df = frappe.meta?.get_docfield(frm.doctype, "ticket_no");
	if (!df) return;
	df.formatter = (value, field, options, doc) => {
		if (!value) return "";
		const text = frappe.utils.escape_html(value);
		if (!doc?.ticket) return text;
		// a new tab, as on the booking form, so an unsaved card is not lost
		const href = `/helpdesk/tickets/${encodeURIComponent(doc.ticket)}`;
		return `<a href="${href}" target="_blank" title="${__("Open ticket")}">${text}</a>`;
	};
	frm.refresh_field("ticket_no");
}

// Only the card's own technician is located without asking: anyone else opening it is somewhere else
function locate_own_draft(frm) {
	const { docstatus, technician, arrival_lat, name } = frm.doc;
	if (docstatus !== 0 || !technician || arrival_lat || frm.fx_located === name) return;
	frm.fx_located = name; // once per card, so a refused permission is not asked again on every refresh
	frappe.db.get_value("Employee", { user_id: frappe.session.user }, "name").then(({ message }) => {
		if (message && message.name === technician) capture_location(frm, { quiet: true });
	});
}

// A recorded position says where the visit was, so anyone who can edit the card may name the place
function complete_address(frm) {
	const { docstatus, arrival_lat, arrival_lng, arrival_address, name } = frm.doc;
	if (docstatus !== 0 || !arrival_lat || arrival_address || frm.fx_addressed === name) return;
	if (!frappe.model.can_write("FX Job Card")) return;
	frm.fx_addressed = name;
	fill_address(frm, arrival_lat, arrival_lng);
}

function fx_show_when_empty(frm, fieldnames) {
	for (const fieldname of fieldnames) {
		const control = (frm.fields_dict || {})[fieldname];
		if (!control || control.fx_shown_when_empty) continue;
		const get_status = control.get_status.bind(control);
		control.get_status = (...args) => {
			const status = get_status(...args);
			return status === "None" && !control.df.hidden ? "Read" : status;
		};
		control.fx_shown_when_empty = true;
		control.refresh();
	}
	// Frappe had already hidden any section made up only of these empty fields
	frm.layout?.refresh_sections();
}

// Covers the form while a pressed button is working, which also stops a second press.
// Returns the function that removes it; the time limit is for a permission prompt that is
// closed without an answer, where the browser may never call back.
function fx_loader() {
	frappe.dom.freeze(
		`<span class="spinner-border" role="status"></span><br>${__("Getting location and address...")}`
	);
	let open = true;
	const done = () => {
		if (!open) return;
		open = false;
		clearTimeout(timer);
		frappe.dom.unfreeze();
	};
	const timer = setTimeout(done, 30000);
	return done;
}

function capture_location(frm, { arriving, quiet } = {}) {
	if (!navigator.geolocation) {
		if (!quiet) frappe.msgprint(__("This device cannot share its location."));
		return;
	}
	// Locating on opening is a background job, so only a button press shows the loader
	const done = quiet ? () => {} : fx_loader();
	navigator.geolocation.getCurrentPosition(
		(pos) => {
			const { latitude, longitude } = pos.coords;
			frm.set_value({
				...(arriving && { arrival_time: frappe.datetime.now_datetime() }),
				arrival_lat: latitude,
				arrival_lng: longitude,
				arrival_address: "", // never leave the address of an earlier position behind
			});
			fill_address(frm, latitude, longitude, done);
		},
		(err) => {
			done();
			if (!quiet) frappe.msgprint(__("Could not read GPS: {0}", [err.message]));
		},
		{ enableHighAccuracy: true, timeout: 15000 }
	);
}

function fill_address(frm, lat, lng, done = () => {}) {
	frappe
		.call({ method: "sas_forcex_fleeto.forcex_fleeto.services.location.reverse_geocode", args: { lat, lng } })
		.then(({ message }) => message && frm.set_value("arrival_address", message))
		.catch(() => {}) // the position is already on the form
		.then(done);
}
