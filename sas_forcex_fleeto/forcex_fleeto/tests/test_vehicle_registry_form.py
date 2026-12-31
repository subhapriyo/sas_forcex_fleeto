"""Client ask, 17-Dec-2026: rename the Vehicle Registry's "Invoice" section to "Showroom
Invoice Details", and let the showroom staff mark WhatsApp as the same number as Mobile instead
of retyping it.

Client ask, 29-Dec-2026: reorganise the top of the form into collapsible sections, the same
way "Showroom Invoice Details" and its own sub-sections already collapse - "Vehicle
Information" (2 even columns), the existing "Components" table moved up under its own
section, then "Customer Information" where Customer Name becomes a combo-box (Link to HD
Customer) and Mobile/WhatsApp/Aadhaar/Email/Dealer/Address/GST become read-only fields fed
from that selection instead of typed in directly. Also an "Add Customer" option next to the
new Customer field, matching the Helpdesk Ticket page's own Add Customer popup.

Client follow-up, same day: the old Customer Name box (hidden, not deleted - kept for
existing vehicles' historical data) stays out of the form now that Customer Information
has a real combo-box; the read-only fetched fields go back to a single stacked column
instead of two; and Add Customer moves to sit beside the Customer combo-box's own input
instead of under its description text.
"""

import json
import os
import shutil
import subprocess
import unittest

_DOCTYPE_DIR = os.path.join(
    os.path.dirname(os.path.dirname(__file__)), "doctype", "fx_vehicle_registry"
)


def _doctype():
    with open(os.path.join(_DOCTYPE_DIR, "fx_vehicle_registry.json"), encoding="utf-8") as f:
        return json.load(f)


def _field(doctype, fieldname):
    for f in doctype["fields"]:
        if f["fieldname"] == fieldname:
            return f
    return None


def _names(doctype):
    return [f["fieldname"] for f in doctype["fields"]]


def _section_columns(doctype, section):
    """The field names of each column of one section, top to bottom."""
    columns, inside = [[]], False
    for f in doctype["fields"]:
        if f["fieldtype"] in ("Section Break", "Tab Break"):
            inside = f["fieldname"] == section
        elif inside and f["fieldtype"] == "Column Break":
            columns.append([])
        elif inside:
            columns[-1].append(f["fieldname"])
    return columns


def _js():
    path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
        "public", "js", "fx_vehicle_registry.js",
    )
    with open(path, encoding="utf-8") as f:
        return f.read()


class TestInvoiceSectionRenamed(unittest.TestCase):
    def test_section_is_labelled_showroom_invoice_details(self):
        section = _field(_doctype(), "sec_invoice")
        self.assertIsNotNone(section)
        self.assertEqual(section["label"], "Showroom Invoice Details")


class TestWhatsappSameAsMobile(unittest.TestCase):
    """29-Dec-2026: Mobile/WhatsApp now come straight from the linked Customer (see
    TestCustomerInformationSection), so the old typed-in-sync-via-checkbox behaviour is
    retired - the checkbox itself stays (no data loss) but is hidden rather than deleted."""

    def setUp(self):
        self.doctype = _doctype()

    def test_same_as_mobile_checkbox_exists_but_is_now_hidden(self):
        field = _field(self.doctype, "same_as_mobile")
        self.assertIsNotNone(field)
        self.assertEqual(field["fieldtype"], "Check")
        self.assertEqual(field.get("hidden"), 1)

    def test_checkbox_still_sits_next_to_the_whatsapp_field(self):
        names = _names(self.doctype)
        self.assertEqual(names.index("same_as_mobile"), names.index("whatsapp") + 1)

    def test_client_script_no_longer_toggles_whatsapp_read_only(self):
        # the old fx_sync_whatsapp() used set_df_property to flip whatsapp's read_only on
        # and off - that would now fight the field's own static read_only=1 (fetch_from
        # customer.whatsapp), so it must be gone, not merely unused.
        js = _js()
        self.assertNotIn("fx_sync_whatsapp", js)
        # The Add Customer dialog (29-Dec-2026) legitimately calls set_df_property on its
        # own internal whatsapp field - that is a different, unrelated field. Scope the
        # check to the main form-level trigger block only.
        form_block = js[: js.index("function fx_populate_components_from_bom")]
        self.assertNotIn('set_df_property("whatsapp"', form_block)


class TestProductDescriptionFilteredByModel(unittest.TestCase):
    """New ask (17-Dec-2026): picking a Model should narrow "Product Description" (product_name)
    to only the FX Vehicle Product records for that Model, instead of showing every product."""

    def test_client_script_filters_product_name_by_the_selected_model(self):
        js = _js()
        self.assertIn('set_query("product_name"', js)
        self.assertIn("doc.model", js)

    def test_model_handler_clears_a_mismatched_product(self):
        js = _js()
        model_handler = js[js.index("model(frm)"):]
        model_handler = model_handler[: model_handler.index("},") + 2]
        self.assertIn("fx_clear_mismatched_product", model_handler)
        helper = js[js.index("function fx_clear_mismatched_product"):]
        self.assertIn("product_name", helper)


class TestProductDescriptionIsTheDropdownTitle(unittest.TestCase):
    """Client ask, 31-Dec-2026: the Product Description dropdown leads with the full description,
    with the product code underneath."""

    def test_product_links_show_the_description_as_their_title(self):
        path = os.path.join(os.path.dirname(_DOCTYPE_DIR), "fx_vehicle_product", "fx_vehicle_product.json")
        with open(path, encoding="utf-8") as f:
            product = json.load(f)
        self.assertEqual(product.get("title_field"), "product_description")
        self.assertEqual(product.get("show_title_field_in_link"), 1)


class TestVehicleInformationSection(unittest.TestCase):
    """Client ask, 29-Dec-2026: Vehicle Information as its own collapsible section, in 2
    even columns of 4 (Chassis No/Model/Product Description/Vehicle No, then Battery
    Chemistry/Volt/Ah/Colour)."""

    def setUp(self):
        self.doctype = _doctype()
        self.names = _names(self.doctype)

    def test_section_exists(self):
        section = _field(self.doctype, "sec_vehicle_info")
        self.assertIsNotNone(section)
        self.assertEqual(section["fieldtype"], "Section Break")
        self.assertEqual(section["label"], "Vehicle Information")

    def test_chassis_no_ends_the_left_column_mandatory_and_bold(self):
        chassis = _field(self.doctype, "chassis_no")
        self.assertEqual(_section_columns(self.doctype, "sec_vehicle_info")[0][-1], "chassis_no")
        self.assertEqual(chassis.get("reqd"), 1)
        self.assertEqual(chassis.get("bold"), 1)

    def test_chassis_no_is_highlighted_on_the_form(self):
        js = _js()
        refresh = js[js.index("refresh(frm)"):]
        self.assertIn("fx_highlight_chassis_no(frm)", refresh[: refresh.index("},")])
        helper = js[js.index("function fx_highlight_chassis_no"):]
        self.assertIn('get_field("chassis_no")', helper[: helper.index("\n}")])

    def test_idx_follows_the_list_order(self):
        # Frappe lays the form out by idx; a stale number silently undoes a re-order.
        self.assertEqual([f["idx"] for f in self.doctype["fields"]], list(range(1, len(self.names) + 1)))


class TestComponentsSectionMovedUp(unittest.TestCase):
    """Client ask, 29-Dec-2026: the existing Components table (Motor/Controller/Chassis/IOT/
    Charger/Battery 1-6 are all component_type values a user already picks there) becomes its
    own collapsible section placed right after Vehicle Information, instead of sitting near
    Import Warnings at the very bottom of the form."""

    def setUp(self):
        self.doctype = _doctype()
        self.names = _names(self.doctype)

    def test_components_table_is_inside_its_section(self):
        self.assertEqual(self.names[self.names.index("sec_components") + 1], "components")


class TestCustomerInformationSection(unittest.TestCase):
    """Client ask, 29-Dec-2026: Customer Information as its own collapsible section. Customer
    Name becomes a combo-box (new "customer" Link to HD Customer); Mobile/WhatsApp/Aadhaar/
    Email/Dealer/Address/GST become read-only and auto-fill from that selection, all in a
    single stacked column (client follow-up: no column split). The old customer_name
    free-text field is left exactly as it was data-wise - historical data, not fed from the
    new link - but is now hidden from the form (client follow-up: having both on screen was
    confusing)."""

    def setUp(self):
        self.doctype = _doctype()
        self.names = _names(self.doctype)

    def test_section_exists(self):
        section = _field(self.doctype, "sec_customer_info")
        self.assertIsNotNone(section)
        self.assertEqual(section["fieldtype"], "Section Break")
        self.assertEqual(section["label"], "Customer Information")

    def test_customer_is_a_link_to_hd_customer(self):
        field = _field(self.doctype, "customer")
        self.assertIsNotNone(field)
        self.assertEqual(field["fieldtype"], "Link")
        self.assertEqual(field["options"], "HD Customer")

    def test_customer_has_no_helper_text(self):
        # client ask, 31-Dec-2026: the fields below speak for themselves.
        self.assertNotIn("description", _field(self.doctype, "customer"))

    def test_old_customer_name_field_is_untouched_but_hidden(self):
        field = _field(self.doctype, "customer_name")
        self.assertIsNotNone(field)
        self.assertEqual(field["fieldtype"], "Data")
        self.assertNotIn("fetch_from", field)
        self.assertNotEqual(field.get("read_only"), 1)
        self.assertEqual(field.get("hidden"), 1)

    def test_mobile_whatsapp_aadhaar_email_are_read_only_and_fetched_from_customer(self):
        expectations = {
            "mobile": "customer.mobile_no",
            "whatsapp": "customer.whatsapp",
            "aadhaar_last4": "customer.aadhaar_no",
            "email": "customer.email_id",
        }
        for fieldname, fetch_from in expectations.items():
            field = _field(self.doctype, fieldname)
            self.assertIsNotNone(field, fieldname)
            self.assertEqual(field.get("read_only"), 1, fieldname)
            self.assertEqual(field.get("fetch_from"), fetch_from, fieldname)

    def test_dealer_address_gst_are_new_read_only_fields_fetched_from_customer(self):
        expectations = {
            "customer_dealer": ("Link", "customer.dealer"),
            "customer_gst": ("Data", "customer.gst"),
        }
        for fieldname, (fieldtype, fetch_from) in expectations.items():
            field = _field(self.doctype, fieldname)
            self.assertIsNotNone(field, fieldname)
            self.assertEqual(field["fieldtype"], fieldtype, fieldname)
            self.assertEqual(field.get("read_only"), 1, fieldname)
            self.assertEqual(field.get("fetch_from"), fetch_from, fieldname)

    def test_fetched_fields_are_shown_even_while_empty(self):
        # "Hide Empty Read-Only Fields" (System Settings) would otherwise hide all of them
        # until a Customer is picked.
        js = _js()
        refresh = js[js.index("refresh(frm)"):]
        self.assertIn("fx_show_empty_fields(frm)", refresh[: refresh.index("},")])
        helper = js[js.index("function fx_show_empty_fields"):]
        helper = helper[: helper.index("\n}")]
        for fieldname in ["mobile", "whatsapp", "email", "aadhaar_last4", "customer_dealer",
                          "customer_address", "customer_gst"]:
            self.assertIn(f'"{fieldname}"', js[js.index("FX_ALWAYS_SHOWN_FIELDS"):])
        self.assertIn("get_status", helper)
        self.assertIn("hidden_due_to_dependency", helper)


class TestThreeColumnLayout(unittest.TestCase):
    """Client ask, 31-Dec-2026: every field section of the form uses the same three columns.
    Model and Product Description lead, Chassis No closes the first column, and the invoice
    sections read number, date, then party."""

    layout = {
        "sec_vehicle_info": [["model", "volt", "chassis_no"], ["product_name", "ah", "vehicle_no"], ["battery_chemistry", "colour"]],
        "sec_customer_info": [["customer", "customer_name", "mobile", "whatsapp", "same_as_mobile"], ["email", "aadhaar_last4", "customer_gst"], ["customer_dealer", "customer_address"]],
        "sec_invoice": [["konnect_invoice_no", "konnect_invoice_date"], ["showroom_invoice_no", "invoice_date"], ["dealer", "dealer_code", "grand_total", "sync_key"]],
        "sec_secondary_dealer": [["dist_invoice_no"], ["dist_invoice_date"], ["invoice_distributor", "invoice_distributor_code"]],
        "sec_secondary_cnf": [["cnf_invoice_no"], ["cnf_invoice_date"], ["invoice_cnf", "invoice_cnf_code"]],
        "sec_primary": [["primary_invoice_no", "primary_invoice_date"], ["btp", "btp_code"], ["bd", "bd_code", "import_warnings"]],
    }

    def test_every_field_section_has_three_columns_in_this_order(self):
        doctype = _doctype()
        for section, expected in self.layout.items():
            with self.subTest(section=section):
                self.assertEqual(_section_columns(doctype, section), expected)

    def test_no_field_section_is_left_out(self):
        sections = [f["fieldname"] for f in _doctype()["fields"] if f["fieldtype"] == "Section Break"]
        # Components and Tickets are single full-width tables
        self.assertEqual(sorted(set(sections) - {"sec_components", "sec_tickets"}), sorted(self.layout))

    def test_system_filled_fields_keep_their_place_while_empty(self):
        # an empty read-only field would otherwise vanish and leave a column short
        js = _js()
        shown = js[js.index("const FX_ALWAYS_SHOWN_FIELDS"):]
        shown = shown[: shown.index("];")]
        for f in _doctype()["fields"]:
            if f.get("read_only") and not f.get("hidden") and f["fieldname"] not in ("vehicle_no", "import_warnings"):
                self.assertIn(f'"{f["fieldname"]}"', shown, f["fieldname"])


class TestFormTabs(unittest.TestCase):
    """31-Dec-2026: the form is split into tabs; the client set their order, and the invoices
    follow the sales chain (FLEETO to BP, C&F, Distributor to Dealer, showroom)."""

    def test_tabs_and_their_sections_in_order(self):
        tabs = []
        for f in _doctype()["fields"]:
            if f["fieldtype"] == "Tab Break":
                tabs.append((f["label"], []))
            elif f["fieldtype"] == "Section Break":
                self.assertTrue(tabs, f"{f['fieldname']} is above the first tab")
                tabs[-1][1].append(f["fieldname"])
        self.assertEqual(tabs, [
            ("Vehicle", ["sec_vehicle_info"]),
            ("Components", ["sec_components"]),
            ("Customer", ["sec_customer_info"]),
            ("Invoices", ["sec_primary", "sec_secondary_cnf", "sec_secondary_dealer", "sec_invoice"]),
            ("Tickets", ["sec_tickets"]),
            ("Job Cards", []),  # one HTML grid, asked for 31-Dec-2026
        ])

    def test_tickets_tab_only_shows_for_a_saved_vehicle(self):
        self.assertEqual(_field(_doctype(), "tab_tickets").get("depends_on"), "eval:!doc.__islocal")
        self.assertEqual(_field(_doctype(), "tickets_html")["fieldtype"], "HTML")

    def test_a_section_alone_on_its_tab_cannot_be_collapsed(self):
        doctype = _doctype()
        for name in ["sec_vehicle_info", "sec_components", "sec_customer_info", "sec_tickets"]:
            section = _field(doctype, name)
            self.assertFalse(section.get("collapsible"), name)
            self.assertNotIn("collapsible_depends_on", section, name)

    def test_invoice_sections_still_fold_away(self):
        for name in ["sec_primary", "sec_secondary_cnf", "sec_secondary_dealer"]:
            self.assertEqual(_field(_doctype(), name).get("collapsible"), 1, name)


class TestAddCustomerFromVehicleRegistry(unittest.TestCase):
    """Client ask, 29-Dec-2026: an "Add Customer" option next to the new Customer field,
    the same way the Helpdesk Ticket page already offers one - but built as a real
    frappe.ui.Dialog (this is an ordinary Desk form, unlike that portal's standalone Vue
    app with no frappe.ui.Dialog available), and creating the same HD Customer (never a
    plain Customer) with the same lean field set.

    Client follow-up, same day: the button must sit beside the Customer combo-box's own
    input box, not below its description text.

    Second client follow-up, same day: flexing the field's whole .control-input-wrapper
    also dragged its description paragraph into the same row, in the wrong place - the
    button now lifts out only the combo-box's own .control-input into a fresh row with
    the button, leaving the description exactly where Frappe put it."""

    def test_button_is_added_next_to_the_customer_field(self):
        js = _js()
        self.assertIn("fx_add_customer_button", js)
        self.assertIn('frm.get_field("customer")', js)
        self.assertIn("fx-add-customer-btn", js)

    def test_button_sits_inside_a_new_row_beside_the_combo_box_only(self):
        js = _js()
        helper = js[js.index("function fx_add_customer_button"):]
        helper = helper[: helper.index("\n}") + 2]
        self.assertIn("control-input", helper)
        self.assertIn("fx-add-customer-row", helper)
        self.assertIn("display:flex", helper)

    def test_button_is_short_enough_for_a_third_width_column(self):
        # the long label cut off the picked Customer's name; the full wording stays as a tooltip
        js = _js()
        helper = js[js.index("function fx_add_customer_button"):]
        helper = helper[: helper.index("\n}") + 2]
        self.assertIn('>+ \' + __("Add") + "</button>"', helper)
        self.assertIn('title="\' + __("Add Customer")', helper)

    def test_button_is_idempotent_across_refreshes(self):
        js = _js()
        helper = js[js.index("function fx_add_customer_button"):]
        helper = helper[: helper.index("\n}") + 2]
        self.assertIn("fx-add-customer-btn", helper)
        self.assertIn("return", helper)

    def test_dialog_creates_an_hd_customer_not_a_plain_customer(self):
        js = _js()
        dialog = js[js.index("function fx_open_add_customer_dialog"):]
        self.assertIn('doctype: "HD Customer"', dialog)
        self.assertNotIn('doctype: "Customer"', dialog)
        self.assertIn('customer_type: "End Customer"', dialog)

    def test_dialog_asks_for_the_same_lean_fields_as_the_ticket_page(self):
        js = _js()
        dialog = js[js.index("function fx_open_add_customer_dialog"):]
        dialog = dialog[: dialog.index("primary_action_label")]
        for fieldname in ["customer_name", "mobile_no", "same_as_mobile", "whatsapp", "email_id"]:
            self.assertIn(f'fieldname: "{fieldname}"', dialog)
        name_field = dialog[dialog.index('fieldname: "customer_name"'): dialog.index('fieldname: "mobile_no"')]
        self.assertIn("reqd: 1", name_field)

    def test_same_as_mobile_mirrors_into_whatsapp_before_insert(self):
        js = _js()
        dialog = js[js.index("function fx_open_add_customer_dialog"):]
        self.assertIn("values.same_as_mobile", dialog)
        self.assertIn("values.whatsapp = values.mobile_no", dialog)

    def test_new_customer_is_set_into_the_form_after_saving(self):
        js = _js()
        dialog = js[js.index("function fx_open_add_customer_dialog"):]
        self.assertIn('frm.set_value("customer", message.name)', dialog)

    def test_dialog_offers_an_optional_dealer_like_the_ticket_page(self):
        js = _js()
        dialog = js[js.index("function fx_open_add_customer_dialog"):]
        dialog = dialog[: dialog.index("primary_action_label")]
        dealer = dialog[dialog.index('fieldname: "dealer"'):]
        self.assertIn('fieldtype: "Link"', dealer)
        self.assertIn('options: "Customer"', dealer)
        self.assertIn('group: "Dealer"', dealer)
        self.assertNotIn("reqd", dealer)


# Runs the real form script in Node with frappe stubbed out: the user picks each Customer in
# turn, and the party fields left on the form are printed after every pick.
_HARNESS = r"""
const fs = require("fs"), vm = require("vm");
const scenario = JSON.parse(process.argv[2]);
const handlers = {};
const frappe = {
	db: { get_value: (doctype, name) => Promise.resolve({ message: scenario.chain[name] || {} }) },
	ui: { form: { on: (doctype, map) => { handlers[doctype] = map; } } },
	call: ({ method, args }) => {
		const table = method.endsWith("customer_dealer") ? scenario.customers : scenario.chain;
		return Promise.resolve({ message: table[args.customer] || {} });
	},
};
const context = vm.createContext({ frappe, __: (text) => text });
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), context);
const frm = {
	doc: Object.assign({ name: "new-1" }, scenario.doc),
	set_value: async (field, value) => {
		frm.doc[field] = value;
		if (field !== "dealer") return;
		handlers["FX Vehicle Registry"].dealer(frm);
		await new Promise((done) => setTimeout(done, 0));
	},
};
(async () => {
	const seen = [];
	for (const customer of scenario.picks) {
		frm.doc.customer = customer;
		await context.fx_fill_parties_from_customer(frm);
		seen.push([frm.doc.dealer || "", frm.doc.invoice_distributor || "", frm.doc.invoice_cnf || ""]);
	}
	console.log(JSON.stringify(seen));
})();
"""


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class TestPartiesFollowThePickedCustomer(unittest.TestCase):
    """Client ask, 31-Dec-2026: a picked (or just added) Customer fills Dealer, Distributor, C&F."""

    customers = {
        "With Dealer": {"dealer": "D1"},
        "Only Distributor": {"distributor": "S2"},
        "Bare": {},
    }
    chain = {"D1": {"fx_distributor": "S1", "fx_cnf": "C1"}, "S2": {"fx_cnf": "C2"}}

    def pick(self, *picks, doc=None):
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
                            "public", "js", "fx_vehicle_registry.js")
        scenario = {"customers": self.customers, "chain": self.chain, "picks": picks, "doc": doc or {}}
        out = subprocess.run(["node", "-e", _HARNESS, path, json.dumps(scenario)],
                             capture_output=True, text=True, timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)

    def test_dealer_brings_its_distributor_and_cnf(self):
        self.assertEqual(self.pick("With Dealer"), [["D1", "S1", "C1"]])

    def test_customer_with_only_a_distributor(self):
        self.assertEqual(self.pick("Only Distributor"), [["", "S2", "C2"]])

    def test_changing_the_customer_does_not_leave_the_previous_parties_behind(self):
        self.assertEqual(self.pick("With Dealer", "Only Distributor", "Bare", "")[1:],
                         [["", "S2", "C2"], ["", "", ""], ["", "", ""]])

    def test_values_already_on_the_invoice_are_not_overwritten(self):
        doc = {"dealer": "TYPED", "invoice_distributor": "TYPED-S", "invoice_cnf": "TYPED-C"}
        self.assertEqual(self.pick("With Dealer", "Bare", doc=doc),
                         [["TYPED", "TYPED-S", "TYPED-C"]] * 2)


class TestCustomerFullAddress(unittest.TestCase):
    """Client ask, 31-Dec-2026: Address is a read-only text area holding the whole postal
    address: address, city, state, district, PIN and country, comma separated."""

    def full(self, *parts):
        from sas_forcex_fleeto.forcex_fleeto.services import vehicle_catalog

        return vehicle_catalog.full_address(*parts)

    def test_parts_are_joined_in_the_asked_order(self):
        self.assertEqual(self.full("4/1, Lane", "Kolkata", "West Bengal", "North 24 Parganas", "700002", "India"),
                         "4/1, Lane, Kolkata, West Bengal, North 24 Parganas, 700002, India")

    def test_empty_parts_leave_no_stray_commas(self):
        self.assertEqual(self.full("4/1, Lane", "Kolkata", None, "", "  ", "India"), "4/1, Lane, Kolkata, India")
        self.assertEqual(self.full(None, None, None, None, None, None), "")

    def test_a_multi_line_address_becomes_one_comma_separated_line(self):
        self.assertEqual(self.full("4/1,\nChandranath Lane,\r\n\nPaikpara,", "Kolkata"),
                         "4/1, Chandranath Lane, Paikpara, Kolkata")

    def test_field_is_a_read_only_text_area_filled_by_the_app(self):
        field = _field(_doctype(), "customer_address")
        self.assertEqual((field["fieldtype"], field.get("read_only")), ("Text", 1))
        # fetch_from can only copy one field, and would overwrite the full address
        self.assertNotIn("fetch_from", field)


_ADDRESS_HARNESS = r"""
const fs = require("fs"), vm = require("vm");
const addresses = { A: "1 Road, Kolkata, India" };
const frappe = {
	ui: { form: { on: () => {} } },
	call: ({ args }) => Promise.resolve({ message: addresses[args.customer] }),
};
const context = vm.createContext({ frappe, __: (text) => text });
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), context);
const frm = { doc: {}, set_value: async (field, value) => { frm.doc[field] = value; } };
(async () => {
	const seen = [];
	for (const customer of ["A", "No address", ""]) {
		frm.doc.customer = customer;
		await context.fx_fill_customer_address(frm);
		seen.push(frm.doc.customer_address || "");
	}
	console.log(JSON.stringify(seen));
})();
"""


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class TestAddressFollowsThePickedCustomer(unittest.TestCase):
    def test_picking_changing_and_clearing_the_customer(self):
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
                            "public", "js", "fx_vehicle_registry.js")
        out = subprocess.run(["node", "-e", _ADDRESS_HARNESS, path], capture_output=True, text=True, timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(json.loads(out.stdout), ["1 Road, Kolkata, India", "", ""])


_TICKETS_HARNESS = r"""
const fs = require("fs"), vm = require("vm");
const rows = JSON.parse(process.argv[2]);
let asked = null, html = "";
const frappe = {
	ui: { form: { on: () => {} } },
	db: { get_list: (doctype, args) => { asked = { doctype, args }; return Promise.resolve(rows); } },
	utils: { escape_html: (s) => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;") },
	datetime: { str_to_user: (s) => "USER " + s },
};
const context = vm.createContext({ frappe, __: (text) => text });
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), context);
const frm = {
	doc: { name: "CH123" },
	is_new: () => false,
	get_field: () => ({ $wrapper: { html: (s) => { html = s; } } }),
};
context.fx_show_tickets(frm).then(() => console.log(JSON.stringify({ asked, html })));
"""


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class TestTicketsTab(unittest.TestCase):
    """Client ask, 31-Dec-2026: a read-only list of this vehicle's tickets, with links."""

    def show(self, rows):
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
                            "public", "js", "fx_vehicle_registry.js")
        out = subprocess.run(["node", "-e", _TICKETS_HARNESS, path, json.dumps(rows)],
                             capture_output=True, text=True, timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)

    def test_asks_for_tickets_linked_to_or_typed_with_this_chassis(self):
        asked = self.show([])["asked"]
        self.assertEqual(asked["doctype"], "HD Ticket")
        self.assertEqual(asked["args"]["or_filters"], [["fx_vehicle", "=", "CH123"], ["fx_chassis_no", "=", "CH123"]])

    def test_columns_and_link_and_nothing_editable(self):
        html = self.show([{"name": 7, "subject": "<b>Battery</b>", "status": "Open",
                           "ticket_type": "Warranty", "creation": "2026-12-30 10:00:00"}])["html"]
        for head in ["ID", "Subject", "Status", "Type", "Created on"]:
            self.assertIn(f"<th>{head}</th>", html)
        self.assertIn('href="/helpdesk/tickets/7"', html)
        self.assertIn("&lt;b&gt;Battery&lt;/b&gt;", html)
        self.assertIn("USER 2026-12-30 10:00:00", html)
        self.assertNotIn("<input", html)

    def test_says_so_when_there_are_none(self):
        self.assertIn("No tickets for this vehicle", self.show([])["html"])


class TestRenamingIsTheWayToChangeChassisNo(unittest.TestCase):
    def test_renaming_is_allowed_and_the_field_is_locked_after_save(self):
        doctype = _doctype()
        self.assertEqual(doctype.get("allow_rename"), 1)
        # typing over it would be silently reverted by Frappe: the field is the record's name
        self.assertEqual(_field(doctype, "chassis_no").get("read_only_depends_on"), "eval:!doc.__islocal")


_CHASSIS_HARNESS = r"""
const fs = require("fs"), vm = require("vm");
const shown = [];
let handlers = {};
const frappe = { ui: { form: { on: (doctype, h) => { if (doctype === "FX Vehicle Registry") handlers = h; } } } };
const context = vm.createContext({ frappe, __: (text) => text });
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), context);
context.fx_show_chassis_no({ toggle_display: (field, show) => shown.push([field, show]) });
console.log(JSON.stringify({ shown, on_refresh: String(handlers.refresh).includes("fx_show_chassis_no") }));
"""


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class TestChassisNoStaysVisible(unittest.TestCase):
    """Frappe hides the field a record is named after once it is saved. The client asked for
    Chassis No under Vehicle Information, saved vehicles included."""

    def test_it_is_shown_again_on_refresh(self):
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
                            "public", "js", "fx_vehicle_registry.js")
        out = subprocess.run(["node", "-e", _CHASSIS_HARNESS, path], capture_output=True, text=True, timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(json.loads(out.stdout), {"shown": [["chassis_no", True]], "on_refresh": True})
