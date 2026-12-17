"""Client ask, 17-Dec-2026: rename the Vehicle Registry's "Invoice" section to "Showroom
Invoice Details", and let the showroom staff mark Whatsapp as the same number as Mobile instead
of retyping it."""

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
    def setUp(self):
        self.doctype = _doctype()

    def test_same_as_mobile_checkbox_exists(self):
        field = _field(self.doctype, "same_as_mobile")
        self.assertIsNotNone(field)
        self.assertEqual(field["fieldtype"], "Check")

    def test_checkbox_sits_next_to_the_whatsapp_field(self):
        fields = self.doctype["fields"]
        names = [f["fieldname"] for f in fields]
        self.assertEqual(names.index("same_as_mobile"), names.index("whatsapp") + 1)

    def test_client_script_copies_mobile_into_whatsapp(self):
        js = _js()
        self.assertIn("same_as_mobile", js)
        self.assertIn("whatsapp", js)
        self.assertIn("mobile", js)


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
