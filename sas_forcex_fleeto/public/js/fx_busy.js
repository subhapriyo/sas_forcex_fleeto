// One loader for whatever a picked value sets off, so it is clear the other fields are still coming.
(() => {
	const spinner = () =>
		`<span class="spinner-border" role="status"></span><br>${__("Loading details...")}`;

	// Takes the promise of the work; anything else means nothing was fetched, so nothing is shown
	frappe.fx_busy = (work) => {
		if (!work || !work.then) return work;
		frappe.dom.freeze(spinner());
		return Promise.resolve(work)
			.finally(() => frappe.dom.unfreeze())
			.catch((error) => {
				frappe.msgprint({
					title: __("Could not load details"),
					message: __("The related fields were not filled. Check your connection and pick the value again."),
					indicator: "red",
				});
				throw error;
			});
	};

	// Frappe fetches a Link's "fetch from" fields as it checks the picked value, so covering that
	// one step handles every such field on this app's forms
	const link = frappe.ui.form.ControlLink.prototype;
	const validate = link.validate_link_and_fetch;
	link.validate_link_and_fetch = function (value) {
		const result = validate.call(this, value);
		const ours = this.frm && this.frm.meta.module === "ForceX FLEETO";
		const fills = ours && value && Object.keys(this.fetch_map || {}).length;
		return fills ? frappe.fx_busy(result) : result;
	};
})();
