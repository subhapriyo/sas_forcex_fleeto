// One screen (review 3-Dec-2026, again 9-Dec): the ticket list lives in Helpdesk (with an Export button there).
// A System Manager may add ?desk=1 to the address to stay on the Desk list (fixing data).
frappe.listview_settings["HD Ticket"] = Object.assign(frappe.listview_settings["HD Ticket"] || {}, {
	onload() {
		const stay = new URLSearchParams(window.location.search).get("desk") === "1" && frappe.user.has_role("System Manager");
		if (!stay) window.location.replace("/helpdesk/tickets");
	},
});
