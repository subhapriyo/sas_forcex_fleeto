// Client ask, 28-Dec-2026: FX Job Expense listing page.
// Service Engineers default to seeing only their own expenses (they can still clear the
// filter to browse everything they have read access to, same as any other Frappe list).
// Service Head / CRM / Operations Head / System Manager see everything by default — their
// "approval queue" view is the standard workflow_state filter in the list sidebar.
frappe.listview_settings["FX Job Expense"] = Object.assign(frappe.listview_settings["FX Job Expense"] || {}, {
	onload(listview) {
		const broad_roles = ["FX Warranty Service Head", "FX CRM", "FX Operations Head", "System Manager"];
		if (broad_roles.some((role) => frappe.user.has_role(role))) return;
		if (!frappe.user.has_role("FX Service Engineer")) return;

		frappe.db.get_value("Employee", { user_id: frappe.session.user }, "name").then(({ message }) => {
			if (message && message.name) {
				listview.filter_area.add([["FX Job Expense", "technician", "=", message.name]]);
			}
		});
	},
});
