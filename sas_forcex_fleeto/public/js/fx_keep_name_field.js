// Frappe hides the field a saved record is named after, which leaves a hole in the first column
// (on HD Customer, Customer Type then looked right-aligned). Show it again, read-only: the value
// is changed by renaming the record.
["HD Customer", "FX Vehicle Model", "FX Vehicle Product", "FX Feedback Questionnaire"].forEach((doctype) => {
	frappe.ui.form.on(doctype, {
		refresh(frm) {
			const field = frm.meta.autoname.slice("field:".length);
			if (!frm.is_new()) frm.toggle_display(field, true);
			frm.set_df_property(field, "read_only", frm.is_new() ? 0 : 1);
		},
	});
});
