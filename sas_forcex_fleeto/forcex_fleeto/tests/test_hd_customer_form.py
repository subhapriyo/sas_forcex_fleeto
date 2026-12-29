"""HD Customer (core Desk form) client-side behaviour owned by sas_forcex_fleeto.

Bug found 29-Dec-2026: hd_customer.js already implemented "Same as Mobile" (mirror Mobile
into Whatsapp, lock Whatsapp while ticked), but the app's hooks.py never registered it in
doctype_js - so the file sat on disk, unused, and the checkbox silently did nothing on the
live HD Customer form. Fixed by adding the doctype_js entry.

Client follow-up, same day: the checkbox rendered in its own full-width row under Mobile No
(a stale field position left over from an earlier Customize Form reorder); client asked for
it to sit directly under the Whatsapp field instead, in small text rather than a normal
bold field label.

Second client follow-up, same day: "State" offered no autocomplete suggestions at all.

Third client follow-up, same day: Distributor wasn't filtered - first found to ignore the
chosen Dealer entirely, then (after that fix) found to still list every Customer when no
Dealer was chosen yet, because the base customer_group filter had never been set on the
field at all.
"""

import os
import unittest

_APP_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))


def _hooks():
    with open(os.path.join(_APP_ROOT, "hooks.py"), encoding="utf-8") as f:
        return f.read()


def _js():
    path = os.path.join(_APP_ROOT, "public", "js", "hd_customer.js")
    with open(path, encoding="utf-8") as f:
        return f.read()


def _real_doctype_js_line(hooks_text):
    # hooks.py's boilerplate header has a commented-out example "doctype_js = {...}" line;
    # the real assignment is the one with no leading "#".
    for line in hooks_text.splitlines():
        stripped = line.strip()
        if stripped.startswith("doctype_js =") and not stripped.startswith("#"):
            return stripped
    return None


class TestClientScriptIsRegistered(unittest.TestCase):
    """The file existing on disk means nothing unless hooks.py's doctype_js loads it."""

    def test_hd_customer_js_is_wired_in_doctype_js(self):
        line = _real_doctype_js_line(_hooks())
        self.assertIsNotNone(line)
        self.assertIn('"HD Customer"', line)
        self.assertIn("public/js/hd_customer.js", line)


class TestSameAsMobileSync(unittest.TestCase):
    def test_triggers_exist_for_checkbox_and_mobile_and_refresh(self):
        js = _js()
        self.assertIn('frappe.ui.form.on("HD Customer"', js)
        self.assertIn("same_as_mobile(frm)", js)
        self.assertIn("mobile_no(frm)", js)
        self.assertIn("refresh(frm)", js)

    def test_sync_mirrors_mobile_into_whatsapp_and_locks_it(self):
        js = _js()
        helper = js[js.index("function fx_sync_whatsapp"):]
        self.assertIn('set_df_property("whatsapp", "read_only"', helper)
        self.assertIn('set_value("whatsapp", frm.doc.mobile_no)', helper)


class TestSameAsMobileSmallText(unittest.TestCase):
    """Client ask, 29-Dec-2026: the checkbox should read as a small, secondary control,
    not a normal bold field label."""

    def test_checkbox_is_styled_in_small_text(self):
        js = _js()
        self.assertIn("fx_shrink_same_as_mobile_label", js)
        helper = js[js.index("function fx_shrink_same_as_mobile_label"):]
        helper = helper[: helper.index("\n}") + 2]
        self.assertIn("font-size", helper)
        self.assertIn("12px", helper)

    def test_shrink_is_called_on_refresh(self):
        js = _js()
        refresh_block = js[js.index("refresh(frm)"):]
        refresh_block = refresh_block[: refresh_block.index("},")]
        self.assertIn("fx_shrink_same_as_mobile_label", refresh_block)


class TestStateAutocomplete(unittest.TestCase):
    """Client ask, 29-Dec-2026: typing into State offered no suggestions at all. Root
    cause (found, not fixed here - this only locks in the client-side wiring): the "state"
    Custom Field had been left as a plain Data field, with the full Indian-state list stuck
    unused in its "options" property (a Data field ignores that property entirely). Fixed
    at the field-definition level to Autocomplete, matching core Frappe's own Address
    doctype, and wired here to India Compliance's own india_compliance.set_state_options(frm)
    helper - the same function core Address relies on (already shipped site-wide, so no new
    dependency), which supplies a live Indian-state list only when Country is India and
    clears it otherwise."""

    def test_country_and_refresh_trigger_state_options(self):
        js = _js()
        country_block = js[js.index("country(frm)"):]
        country_block = country_block[: country_block.index("},")]
        self.assertIn("fx_set_state_options", country_block)

        refresh_block = js[js.index("refresh(frm)"):]
        refresh_block = refresh_block[: refresh_block.index("},")]
        self.assertIn("fx_set_state_options", refresh_block)

    def test_delegates_to_india_compliance_set_state_options(self):
        js = _js()
        helper = js[js.index("function fx_set_state_options"):]
        helper = helper[: helper.index("\n}") + 2]
        self.assertIn("india_compliance", helper)
        self.assertIn("set_state_options(frm)", helper)


class TestDistributorFiltering(unittest.TestCase):
    """Client ask, 29-Dec-2026: Dealer and Distributor each list only what is related to the other,
    and never every Customer. The rule itself is tested in test_party_filters.py; this checks
    that the form hands both fields to it."""

    def test_refresh_sets_the_party_queries(self):
        js = _js()
        refresh_block = js[js.index("refresh(frm)"):]
        refresh_block = refresh_block[: refresh_block.index("},")]
        self.assertIn("fx_set_party_queries", refresh_block)

    def test_both_fields_use_the_shared_query_with_the_current_picks(self):
        js = _js()
        self.assertIn("api.party.party_query", js)
        helper = js[js.index("function fx_set_party_queries"):]
        for part in ('dealer: "Dealer"', 'distributor: "Distributor"',
                     "dealer: frm.doc.dealer", "distributor: frm.doc.distributor"):
            self.assertIn(part, helper)
