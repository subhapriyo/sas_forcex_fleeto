"""Client ask, 31-Dec-2026: a section with two fields uses two columns and a bigger one three, and
Job Expenses sit after Job Cards with a list like theirs. Reads the shipped JSON, so no site is needed."""

import json
import os
import shutil
import subprocess
import unittest

from sas_forcex_fleeto import hooks
from sas_forcex_fleeto.forcex_fleeto import install
from sas_forcex_fleeto.forcex_fleeto.integrations import helpdesk

_MODULE = os.path.dirname(os.path.dirname(__file__))
_APP = os.path.dirname(_MODULE)

# doctype folder -> {section: [column 1, column 2, column 3]}
LAYOUTS = {
    "fx_vehicle_product": {
        "": [["product_no", "product_code", "product_description"], ["model", "battery_chemistry", "colour"], ["volt", "ah"]],
        "sec_2": [["tyre"], ["colour_code"], ["hsn_code"]],
    },
    "fx_vehicle_model": {"": [["model_no"], ["model_name"]]},
    "fx_service_settings": {
        "sec_konnect": [["konnect_enabled", "konnect_inbound_endpoint"], ["konnect_base_url", "konnect_api_key"], ["strict_vin", "battery_type_map"]],
        "sec_technicians": [["technician_designations"], [], []],
        "sec_warranty": [["warranty_start_basis", "credit_note_item"], ["replace_threshold"], ["dealer_credit_policy"]],
        "sec_notifications": [["whatsapp_sender"], ["detractor_alert_role"]],
    },
    "fx_whatsapp_settings": {
        "sec_connection": [["enabled", "last_test_status"], ["provider", "last_test_on"], ["default_country_code"]],
        "sec_meta_whatsapp_cloud_api": [["phone_number_id", "access_token"], ["business_account_id", "graph_api_version"], []],
        "sec_custom_function": [["custom_sender"], [], []],
        "sec_message_templates": [["booking_template", "booking_template_language"], ["feedback_template", "feedback_template_language"], []],
        "sec_send_a_test": [["test_mobile"], [], []],
    },
    "fx_feedback_questionnaire": {
        "": [["code", "version", "call_after_days"], ["questionnaire_name", "effective_from", "max_attempts"], ["status", "effective_to"]],
        "sec_whatsapp": [["whatsapp_template"], [], []],
    },
    "fx_feedback_call": {
        "": [["customer_name", "mobile", "whatsapp"], ["invoice_no", "invoice_date", "vehicle", "questionnaire"], ["status", "attempts", "hold_until", "claimed_by"]],
        "sec_call": [["call_outcome"], ["is_detractor", "whatsapp_sent"], ["completed_on"]],
    },
    "fx_technician_booking": {
        "": [["serial_no"], [], []],
        "sec_ticket": [["ticket", "ticket_no", "booking_title"], ["show_closed_tickets", "show_already_booked_tickets", "ticket_subject"], ["ticket_summary"]],
        "sec_visit": [["technician", "technician_name", "vehicle_tag"], ["booking_date", "status", "notify"], ["from_time", "to_time"]],
    },
    "fx_job_card": {
        "": [["job_card_no"], [], []],
        "sec_booking": [["booking", "booking_no"], ["ticket", "ticket_no"], ["technician", "technician_name"]],
        "sec_customer": [["hd_customer", "mobile_no"], ["business_partner"], ["customer_address"]],
        "sec_vehicle": [["vehicle", "chassis_no"], ["model_name"], ["operating_voltage"]],
        "sec_odometer": [["odometer_km"], ["odometer_photo"], ["vehicle_status"]],
        "sec_location": [["arrival_lat", "arrival_address"], ["arrival_lng", "departure_time"], ["arrival_time"]],
        "sec_work": [["customer_voice", "root_cause"], ["work_done", "note"]],
        "sec_signatures": [["customer_signature"], ["technician_signature"], ["manager_signature"]],
    },
    "fx_job_expense": {
        "": [["job_expense_no", "job_card", "job_card_no", "expense_date"], ["booking", "booking_no", "ticket", "ticket_no", "ticket_subject", "place"], ["technician", "technician_name", "item_changed"]],
        "sec_totals": [["total_km", "total_food"], ["total_travel", "grand_total"], ["note"]],
    },
    "fx_material_receipt": {"": [["receipt_date", "component_type"], ["ticket", "serial_no"], ["received_from", "notes"]]},
    "fx_material_inspection": {
        "": [["naming_series", "ticket", "material_receipt", "serial_no"], ["component_type", "original_invoice", "inspector"], ["finding", "settlement_action", "replacement_serial", "md_approved"]],
        "sec_values": [["invoiced_value", "scrap_tag"], ["credit_note_amount", "recycler_batch"], ["replacement_value"]],
    },
    "fx_supplier_rma": {
        "": [["naming_series", "ticket", "supplier", "component_serial", "status"], ["courier", "awb_no", "returned_serial", "supplier_assessment", "supplier_cn_ref"], ["supplier_credit", "dealer_invoiced_value", "auto_dealer_cn", "dealer_credit", "margin_absorbed"]],
    },
    "fx_konnect_import_log": {"": [["source", "file", "status"], ["total", "importable", "blocked"], ["created", "updated"]]},
}

# Sections that hold one wide thing across the whole form
FULL_WIDTH = {"Table", "Code"}


def _doctype(folder):
    with open(os.path.join(_MODULE, "doctype", folder, folder + ".json"), encoding="utf-8") as f:
        return json.load(f)


def _sections(doctype):
    """{section fieldname ("" before the first break): [[fields of column 1], ...]}"""
    sections, name = {"": [[]]}, ""
    for f in doctype["fields"]:
        if f["fieldtype"] == "Section Break":
            name = f["fieldname"]
            sections[name] = [[]]
        elif f["fieldtype"] == "Column Break":
            sections[name].append([])
        else:
            sections[name][-1].append(f)
    return sections


class TestThreeColumnsEverywhere(unittest.TestCase):
    def test_every_field_section_has_three_columns_in_this_order(self):
        for folder, expected in LAYOUTS.items():
            sections = _sections(_doctype(folder))
            for section, columns in expected.items():
                with self.subTest(doctype=folder, section=section):
                    self.assertEqual([[f["fieldname"] for f in c] for c in sections.get(section, [])], columns)

    def test_any_other_section_is_one_full_width_table(self):
        for folder, expected in LAYOUTS.items():
            for section, columns in _sections(_doctype(folder)).items():
                if section in expected or not any(columns):
                    continue
                with self.subTest(doctype=folder, section=section):
                    self.assertEqual(len(columns), 1)
                    self.assertEqual(len(columns[0]), 1)
                    self.assertIn(columns[0][0]["fieldtype"], FULL_WIDTH)

    def test_stored_positions_follow_the_order_in_the_file(self):
        # Migrate saves "idx" as written, so a stale one moves a field or column break on the form
        for folder in sorted(os.listdir(os.path.join(_MODULE, "doctype"))):
            if not os.path.exists(os.path.join(_MODULE, "doctype", folder, folder + ".json")):
                continue
            fields = _doctype(folder)["fields"]
            if any("idx" in f for f in fields):
                with self.subTest(doctype=folder):
                    self.assertEqual([f.get("idx") for f in fields], list(range(1, len(fields) + 1)))

    def test_no_field_label_carries_the_hash_marker(self):
        for folder in sorted(os.listdir(os.path.join(_MODULE, "doctype"))):
            if not os.path.exists(os.path.join(_MODULE, "doctype", folder, folder + ".json")):
                continue
            with self.subTest(doctype=folder):
                labels = [f.get("label") or "" for f in _doctype(folder)["fields"]]
                self.assertEqual([label for label in labels if "(#)" in label], [])

    def test_a_section_of_two_fields_uses_two_columns(self):
        for folder in LAYOUTS:
            for section, columns in _sections(_doctype(folder)).items():
                if sum(len(c) for c in columns) == 2:
                    with self.subTest(doctype=folder, section=section):
                        self.assertEqual([len(c) for c in columns], [1, 1])

    def test_field_order_matches_the_fields_and_nothing_is_listed_twice(self):
        for folder in LAYOUTS:
            doctype = _doctype(folder)
            names = [f["fieldname"] for f in doctype["fields"]]
            with self.subTest(doctype=folder):
                self.assertEqual(len(names), len(set(names)))
                self.assertEqual(doctype.get("field_order", names), names)


class TestHdCustomerThreeColumns(unittest.TestCase):
    def test_dealer_and_distributor_use_two_columns_and_the_rest_three(self):
        breaks = {f["fieldname"]: f["fieldtype"] for f in helpdesk.CUSTOM_FIELDS["HD Customer"]}
        breaks["column_break_fead"] = "Column Break"  # Helpdesk's own
        columns, section = {}, None
        for name in install.HD_CUSTOMER_FIELD_ORDER:
            if name == "references_tab":
                break
            if breaks.get(name) == "Section Break" or name == "section_break_fxor":
                section = name
                columns[section] = 1
            elif breaks.get(name) == "Column Break":
                columns[section] += 1
        columns.pop("section_break_fxor")  # the Contacts table
        self.assertEqual(columns.pop("sb_dealer"), 2)
        self.assertEqual(columns, dict.fromkeys(columns, 3))


class TestJobExpensesInTheSidebar(unittest.TestCase):
    def test_link_comes_right_after_job_cards(self):
        with open(os.path.join(_MODULE, "sidebar", "forcex_fleeto", "forcex_fleeto.json"), encoding="utf-8") as f:
            items = json.load(f)["items"]
        labels = [i["label"] for i in items]
        item = items[labels.index("Job Cards") + 1]
        self.assertEqual((item["label"], item["link_type"], item["link_to"], item["child"]),
                         ("Job Expenses", "DocType", "FX Job Expense", 1))

    def test_job_expense_no_is_the_title_and_can_be_filtered_like_job_card_no(self):
        doctype = _doctype("fx_job_expense")
        fields = {f["fieldname"]: f for f in doctype["fields"]}
        self.assertEqual(doctype["title_field"], "job_expense_no")
        for name in ("job_expense_no", "ticket_no"):
            self.assertEqual((fields[name]["in_list_view"], fields[name]["in_standard_filter"], fields[name]["read_only"]), (1, 1, 1))
        self.assertEqual(fields["ticket_no"]["fetch_from"], "job_card.ticket_no")


_SHOW_HARNESS = r"""
const fs = require("fs"), vm = require("vm");
const seen = [], handlers = {};
const frappe = { ui: { form: { on: (doctype, h) => { handlers[doctype] = h; } } } };
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), vm.createContext({ frappe }));
const run = (doctype, is_new) => handlers[doctype].refresh({
	meta: { autoname: "field:the_name" },
	is_new: () => is_new,
	toggle_display: (field, show) => seen.push([doctype, field, "show", show]),
	set_df_property: (field, prop, value) => seen.push([doctype, field, prop, value]),
});
run("HD Customer", false);
run("HD Customer", true);
console.log(JSON.stringify({ doctypes: Object.keys(handlers).sort(), seen }));
"""


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class TestNameFieldStaysVisible(unittest.TestCase):
    """Frappe hides the field a saved record is named after, which left a hole in column one
    (HD Customer: Customer Type appeared to sit on the right)."""

    DOCTYPES = ["FX Feedback Questionnaire", "FX Vehicle Model", "FX Vehicle Product", "HD Customer"]

    def test_it_is_shown_read_only_on_saved_records_only(self):
        path = os.path.join(_APP, "public", "js", "fx_keep_name_field.js")
        out = subprocess.run(["node", "-e", _SHOW_HARNESS, path], capture_output=True, text=True, timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        result = json.loads(out.stdout)
        self.assertEqual(result["doctypes"], self.DOCTYPES)
        self.assertEqual(result["seen"], [["HD Customer", "the_name", "show", True],
                                          ["HD Customer", "the_name", "read_only", 1],
                                          ["HD Customer", "the_name", "read_only", 0]])

    def test_the_script_is_loaded_on_every_desk_page(self):
        self.assertIn("/assets/sas_forcex_fleeto/js/fx_keep_name_field.js", hooks.app_include_js)
