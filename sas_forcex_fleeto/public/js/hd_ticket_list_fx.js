// One screen (review 3-Dec-2026): the ticket list lives in Helpdesk (with an Export button there).
// Add ?desk=1 to the address to stay on the Desk list.
frappe.listview_settings["HD Ticket"] = Object.assign(frappe.listview_settings["HD Ticket"] || {}, {
	onload() {
		if (new URLSearchParams(window.location.search).get("desk") !== "1") window.location.replace("/helpdesk/tickets");
	},
});
