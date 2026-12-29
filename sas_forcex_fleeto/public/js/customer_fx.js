// Business Partner form: Distributor and C&F list only what is related to each other (api/party.py).
frappe.ui.form.on("Customer", {
	refresh(frm) {
		const query = "sas_forcex_fleeto.forcex_fleeto.api.party.party_query";
		Object.entries({ fx_distributor: "Distributor", fx_cnf: "C&F" }).forEach(([field, group]) => {
			frm.set_query(field, () => ({
				query,
				filters: { group, distributor: frm.doc.fx_distributor, cnf: frm.doc.fx_cnf },
			}));
		});
	},
});
