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


class TestVehicleInformationSection(unittest.TestCase):
    """Client ask, 29-Dec-2026: Vehicle Information as its own collapsible section, in 2
    even columns of 4 (Chassis No/Model/Product Description/Vehicle No, then Battery
    Chemistry/Volt/Ah/Colour)."""

    def setUp(self):
        self.doctype = _doctype()
        self.names = _names(self.doctype)

    def test_section_exists_and_is_collapsible(self):
        section = _field(self.doctype, "sec_vehicle_info")
        self.assertIsNotNone(section)
        self.assertEqual(section["fieldtype"], "Section Break")
        self.assertEqual(section["label"], "Vehicle Information")
        self.assertEqual(section.get("collapsible"), 1)

    def test_two_even_columns_of_four(self):
        i_section = self.names.index("sec_vehicle_info")
        i_break = self.names.index("col_1")
        i_components = self.names.index("sec_components")
        first_column = self.names[i_section + 1 : i_break]
        second_column = self.names[i_break + 1 : i_components]
        self.assertEqual(first_column, ["vehicle_no", "chassis_no", "model", "product_name"])
        self.assertEqual(second_column, ["battery_chemistry", "volt", "ah", "colour"])


class TestComponentsSectionMovedUp(unittest.TestCase):
    """Client ask, 29-Dec-2026: the existing Components table (Motor/Controller/Chassis/IOT/
    Charger/Battery 1-6 are all component_type values a user already picks there) becomes its
    own collapsible section placed right after Vehicle Information, instead of sitting near
    Import Warnings at the very bottom of the form."""

    def setUp(self):
        self.doctype = _doctype()
        self.names = _names(self.doctype)

    def test_components_section_is_collapsible(self):
        section = _field(self.doctype, "sec_components")
        self.assertIsNotNone(section)
        self.assertEqual(section.get("collapsible"), 1)

    def test_components_section_sits_between_vehicle_and_customer_info(self):
        i_vehicle = self.names.index("sec_vehicle_info")
        i_components = self.names.index("sec_components")
        i_customer = self.names.index("sec_customer_info")
        self.assertLess(i_vehicle, i_components)
        self.assertLess(i_components, i_customer)
        self.assertEqual(self.names[i_components + 1], "components")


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

    def test_section_exists_and_is_collapsible(self):
        section = _field(self.doctype, "sec_customer_info")
        self.assertIsNotNone(section)
        self.assertEqual(section["fieldtype"], "Section Break")
        self.assertEqual(section["label"], "Customer Information")
        self.assertEqual(section.get("collapsible"), 1)

    def test_customer_is_a_link_to_hd_customer(self):
        field = _field(self.doctype, "customer")
        self.assertIsNotNone(field)
        self.assertEqual(field["fieldtype"], "Link")
        self.assertEqual(field["options"], "HD Customer")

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
            "customer_address": ("Small Text", "customer.address"),
            "customer_gst": ("Data", "customer.gst"),
        }
        for fieldname, (fieldtype, fetch_from) in expectations.items():
            field = _field(self.doctype, fieldname)
            self.assertIsNotNone(field, fieldname)
            self.assertEqual(field["fieldtype"], fieldtype, fieldname)
            self.assertEqual(field.get("read_only"), 1, fieldname)
            self.assertEqual(field.get("fetch_from"), fetch_from, fieldname)

    def test_all_fields_are_a_single_stacked_column_not_split(self):
        # client follow-up, 29-Dec-2026: no Column Break inside this section anymore.
        i_section = self.names.index("sec_customer_info")
        i_next_section = self.names.index("sec_invoice")
        section_fields = self.names[i_section + 1 : i_next_section]
        self.assertNotIn("col_customer_info", section_fields)
        self.assertEqual(
            section_fields,
            [
                "customer", "customer_name", "mobile", "whatsapp", "same_as_mobile",
                "aadhaar_last4", "email", "customer_dealer", "customer_address", "customer_gst",
            ],
        )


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
