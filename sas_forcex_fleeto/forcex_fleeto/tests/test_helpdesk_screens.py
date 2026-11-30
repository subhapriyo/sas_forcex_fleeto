"""What agents see in ForceX Helpdesk: list columns, New Ticket fields, ticket buttons, page scripts.

Pure functions only (no site needed), so they run fast:
    bench --site <site> run-tests --module sas_forcex_fleeto.forcex_fleeto.tests.test_helpdesk_screens
"""

import unittest

from sas_forcex_fleeto.forcex_fleeto.integrations import helpdesk as hd
from sas_forcex_fleeto.forcex_fleeto.integrations import helpdesk_desk_link as page
from sas_forcex_fleeto.forcex_fleeto.integrations.helpdesk_list import customer_after_id

PAGE = "<html><head><title>x</title></head><body><div id='app'></div></body></html>"


class TestTicketListColumns(unittest.TestCase):
    """Customer sits right after ID, before Subject."""

    def test_customer_moves_next_to_id(self):
        cols = [{"key": "name"}, {"key": "subject"}, {"key": "status"}, {"key": "customer"}]
        self.assertEqual([c["key"] for c in customer_after_id(cols)], ["name", "customer", "subject", "status"])

    def test_no_customer_column_is_left_alone_and_input_untouched(self):
        cols = [{"key": "name"}, {"key": "subject"}]
        out = customer_after_id(cols)
        self.assertEqual(out, cols)
        self.assertIsNot(out, cols)

    def test_no_id_column_puts_customer_first(self):
        cols = [{"key": "subject"}, {"key": "customer"}]
        self.assertEqual([c["key"] for c in customer_after_id(cols)], ["customer", "subject"])


class TestNewTicketTemplate(unittest.TestCase):
    """Order and 'required' of the Default ticket template rows."""

    def test_fleeto_rows_first_in_order_and_others_kept_after(self):
        rows = [{"fieldname": "fx_vehicle"}, {"fieldname": "some_custom"}, {"fieldname": "fx_component_serial"}]
        out = hd.ordered_template_rows(rows)
        names = [r["fieldname"] for r in out]
        self.assertEqual(names[: len(hd.TEMPLATE_FIELDS)], hd.TEMPLATE_FIELDS)
        self.assertEqual(names[-1], "some_custom")
        self.assertNotIn("fx_component_serial", names)  # retired one-part field is dropped

    def test_ticket_type_and_customer_required_and_agents_only(self):
        out = {r["fieldname"]: r for r in hd.ordered_template_rows([])}
        for fn in ("ticket_type", "customer"):
            self.assertEqual(out[fn]["required"], 1)
        for fn in ("ticket_type", "customer", "priority"):
            self.assertEqual(out[fn]["visible_to"], "Agents")
        self.assertEqual(out["fx_vehicle"]["required"], 0)

    def test_ticket_only_fields_hidden_on_new_ticket(self):
        deps = {f["fieldname"]: f.get("depends_on") for f in hd.CUSTOM_FIELDS["HD Ticket"]}
        for fn in ("fx_stage", "fx_parts_summary", "fx_customer_invoice", "fx_component_photo"):
            self.assertEqual(deps[fn], hd.NOT_ON_NEW_TICKET)
        for fn in ("fx_call_channel", "fx_triage_outcome"):
            self.assertEqual(deps[fn], hd.ON_SERVICE_TICKET)

    def test_fleeto_fields_live_on_their_own_desk_tab(self):
        f = {x["fieldname"]: x for x in hd.CUSTOM_FIELDS["HD Ticket"]}
        self.assertEqual(f["fx_tab"]["fieldtype"], "Tab Break")
        self.assertEqual(f["fx_section"]["insert_after"], "fx_tab")


class TestTicketButtons(unittest.TestCase):
    """The Helpdesk form script: stage buttons, Edit parts & evidence, + New vehicle."""

    def test_buttons_present(self):
        s = hd.FORM_SCRIPT
        self.assertIn('"Edit parts & evidence"', s)
        self.assertIn("#fx_tab", s)  # opens the FLEETO tab directly
        self.assertIn('"+ New vehicle"', s)
        self.assertIn("/desk/fx-vehicle-registry/new", s)


class TestHelpdeskPageScripts(unittest.TestCase):
    """randomUUID fallback for everyone; the Desk link only for Desk users."""

    def test_desk_user_gets_both(self):
        out = page.add_page_scripts(PAGE, desk_user=True)
        self.assertIn(page.UUID_MARK, out)
        self.assertIn(page.SCRIPT_URL, out)
        self.assertLess(out.index(page.UUID_MARK), out.index("<title>"))  # before Helpdesk's own scripts

    def test_portal_customer_gets_only_the_fallback(self):
        out = page.add_page_scripts(PAGE, desk_user=False)
        self.assertIn(page.UUID_MARK, out)
        self.assertNotIn(page.SCRIPT_URL, out)

    def test_adding_twice_changes_nothing(self):
        once = page.add_page_scripts(PAGE, desk_user=True)
        self.assertEqual(page.add_page_scripts(once, desk_user=True), once)

    def test_only_helpdesk_pages(self):
        self.assertTrue(page.is_helpdesk_path("/helpdesk"))
        self.assertTrue(page.is_helpdesk_path("/helpdesk/tickets/12"))
        self.assertFalse(page.is_helpdesk_path("/helpdesks"))
        self.assertFalse(page.is_helpdesk_path("/desk"))


class TestFormScriptRecords(unittest.TestCase):
    """Helpdesk v16.2.2 sends a form script to the New Ticket page only when apply_on_new_page=1,
    and to an existing ticket only when it is 0. Our buttons are needed on both, so two records."""

    def test_one_record_per_page(self):
        recs = hd.form_script_records()
        self.assertEqual(sorted(r["apply_on_new_page"] for r in recs), [0, 1])
        self.assertEqual(len({r["name"] for r in recs}), 2)

    def test_both_records_carry_the_same_enabled_ticket_script(self):
        for r in hd.form_script_records():
            self.assertEqual((r["dt"], r["apply_to"], r["enabled"]), ("HD Ticket", "Form", 1))
            self.assertEqual(r["script"], hd.FORM_SCRIPT.strip())

    def test_ticket_page_record_keeps_the_old_name(self):
        # existing sites already have this record: it becomes the ticket-page one
        rec = next(r for r in hd.form_script_records() if r["name"] == hd.FORM_SCRIPT_NAME)
        self.assertEqual(rec["apply_on_new_page"], 0)


class TestSidebarScriptVersion(unittest.TestCase):
    """Browsers keep /assets files for a long time; a version in the address makes them
    fetch the new sidebar script as soon as it changes."""

    HTML = "<html><head><title>x</title></head><body></body></html>"

    def test_script_address_carries_the_version(self):
        out = page.add_page_scripts(self.HTML, desk_user=True, version="ab12")
        self.assertIn(page.SCRIPT_URL + "?v=ab12", out)

    def test_version_follows_the_file_content(self):
        self.assertNotEqual(page.content_version(b"one"), page.content_version(b"two"))
        self.assertEqual(page.content_version(b"one"), page.content_version(b"one"))

    def test_real_file_gives_a_short_version(self):
        v = page.script_version()
        self.assertTrue(v.isalnum() and 6 <= len(v) <= 12, v)
