// Ticket No opens the ticket in the Helpdesk screen (the list row click is skipped for links).
frappe.listview_settings["FX Technician Booking"] = {
	formatters: {
		ticket_no(value) {
			if (!value) return "";
			const no = frappe.utils.escape_html(value);
			return `<a href="/helpdesk/tickets/${encodeURIComponent(value)}" title="${__("Open ticket")}">${no}</a>`;
		},
	},
};
