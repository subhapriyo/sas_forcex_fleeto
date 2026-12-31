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

    def test_ticket_type_and_chassis_required_customer_optional(self):
        # review 3-Dec: no customer on an in-store dealer/distributor claim; chassis is typed in full
        out = {r["fieldname"]: r for r in hd.ordered_template_rows([])}
        for fn in ("ticket_type", "fx_chassis_no"):
            self.assertEqual(out[fn]["required"], 1, fn)
        self.assertEqual(out["customer"]["required"], 0)
        for fn in ("ticket_type", "customer", "priority"):
            self.assertEqual(out[fn]["visible_to"], "Agents")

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
    """The Helpdesk form script: stage buttons, Edit parts & evidence, + New vehicle, + Add Customer."""

    def test_buttons_present(self):
        s = hd.FORM_SCRIPT
        self.assertIn('"Parts & evidence"', s)
        self.assertIn("fxClaimPanel", s)  # opens the panel inside Helpdesk

    def test_parts_and_evidence_button_is_warranty_only(self):
        # client flagged, 16-Dec-2026: the button showed on Service tickets too, where the claim
        # panel never draws parts (Warranty-only per the FRD process-flow diagram - the parts/
        # material-inspection/supplier-return chain lives only on the Warranty lane there), so a
        # Service-ticket user saw a button that opened an empty, confusing panel.
        s = hd.FORM_SCRIPT
        push_at = s.index('label: "Parts & evidence"')
        gate_at = s.rindex('doc.ticket_type === "Warranty"', 0, push_at)
        if_at = s.rindex("if (", 0, push_at)
        self.assertGreater(gate_at, -1)
        self.assertLess(if_at, push_at)
        self.assertLess(gate_at, push_at)

    def test_header_quick_create_buttons_are_gone(self):
        # client ask, 16-Dec-2026: replace the two header buttons with an inline "+" beside
        # each field they used to duplicate (Customer, and now also Distributor/Dealer/C&F/
        # Chassis No).
        s = hd.FORM_SCRIPT
        self.assertNotIn('"+ New vehicle"', s)
        self.assertNotIn('"+ Add Customer"', s)
        self.assertNotIn("actions.push(newVehicle, newCustomer)", s)
        self.assertNotIn("return { actions: [newVehicle, newCustomer] }", s)

    def test_one_screen_no_trip_to_the_desk_ticket(self):
        # client ask, 15-Dec-2026: creating a vehicle/customer must not leave the ticket screen -
        # no more /desk/fx-vehicle-registry/new in a new tab, a popup creates it in place.
        self.assertNotIn("/desk/hd-ticket", hd.FORM_SCRIPT)
        self.assertNotIn("#fx_tab", hd.FORM_SCRIPT)
        self.assertNotIn("/desk/fx-vehicle-registry/new", hd.FORM_SCRIPT)
        self.assertNotIn("window.open", hd.FORM_SCRIPT)

    def test_quick_create_popups_ask_for_one_field_only(self):
        # client ask, 15-Dec-2026: "just enough to create the record, rest editable later" -
        # FX Vehicle Registry's only required field is chassis_no, Customer's is customer_name
        # (customer_type/gst_category already default server-side).
        s = hd.FORM_SCRIPT
        self.assertIn('doctype: "FX Vehicle Registry"', s)
        self.assertIn('fieldname: "chassis_no"', s)
        self.assertIn('doctype: "HD Customer"', s)
        self.assertIn('fieldname: "customer_name"', s)
        self.assertIn("frappe.client.insert", s)

    def test_add_customer_creates_an_hd_customer_not_a_plain_customer(self):
        # audit finding, 16-Dec-2026: HD Ticket.customer links to HD Customer (Helpdesk's own
        # customer/org doctype, confirmed via hd_ticket.json's "customer" field options), not to
        # plain ERPNext Customer. HD Customer.after_insert() auto-creates a linked ERPNext
        # Customer one-way, but there is no reverse sync - so a quick-create that inserted into
        # "Customer" directly was invisible to the Customers list and to the ticket's own
        # Customer field dropdown, however long selectInForm's retry window ran. Insert into the
        # doctype the ticket field actually links to.
        # 16-Dec-2026: Distributor/Dealer/C&F now legitimately share doctype "Customer" (each
        # with its own customer_group extraFields), so the check is scoped to the Customer
        # field's own quick-create block, not to FORM_SCRIPT as a whole.
        # 28-Dec-2026: Add Customer moved from a single fieldname/doctype pair to a `fields`
        # array (Mobile No/WhatsApp/Email alongside the name), so doctype and the primary
        # field's fieldname are no longer on one literal line - check each separately instead.
        s = hd.FORM_SCRIPT
        block = s[s.index('title: "Add Customer"'):s.index('title: "Add Distributor"')]
        self.assertNotIn('doctype: "Customer",', block)
        self.assertIn('doctype: "HD Customer",', block)
        self.assertIn('fieldname: "customer_name"', block)
        self.assertIn('primary: true', block)

    def test_inline_buttons_are_added_on_new_and_existing_tickets_alike(self):
        # client ask, 15-Dec-2026 (carried into the 16-Dec inline-button rework): available on
        # the ticket detail page too, not only New Ticket - the fields they sit beside are not
        # gated by ticket_type, so the buttons must be added before that early-return.
        s = hd.FORM_SCRIPT
        add_at = s.index("addInlineQuickCreateButtons()")
        gate_at = s.index('["Service", "Warranty"].includes(doc.ticket_type)')
        self.assertLess(add_at, gate_at)

    def test_quick_create_checks_for_a_duplicate_before_saving(self):
        # client ask, 15-Dec-2026: "also check duplicate entry" - look the value up first and
        # say so plainly, rather than letting a raw DuplicateEntryError reach the toast.
        s = hd.FORM_SCRIPT
        self.assertIn("frappe.client.get_list", s)
        self.assertIn("already exists", s)
        self.assertIn("pick it from the list above instead", s)

    def test_new_customer_is_picked_in_the_customer_field_after_saving(self):
        # client ask, 15-Dec-2026: after "+ Add Customer" saves, the Customer field should be
        # auto-fetched with the latest list and auto-selected to the one just created, on both
        # New Ticket and an existing ticket - not left for the user to find and pick by hand.
        s = hd.FORM_SCRIPT
        self.assertIn('selectInFormField: { name: "customer", label: "Customer" }', s)

    def test_select_in_form_keeps_trying_past_the_old_1_5s_window(self):
        # audit finding, 16-Dec-2026: the live-search combobox does not always refresh in
        # time for the old 10 attempts x 150ms (1.5s) window, so the just-created customer
        # was typed into the field but never got highlighted/selected in the dropdown. Give
        # it more time before giving up silently.
        s = hd.FORM_SCRIPT
        self.assertIn("tryClick(20)", s)
        self.assertIn("tryClick(attemptsLeft - 1), 200)", s)
        self.assertIn("selectInForm", s)

    def test_new_vehicle_chassis_is_filled_into_the_chassis_field_after_saving(self):
        # client ask, 15-Dec-2026: same for "+ New vehicle" - the Chassis No field (a plain
        # textbox, not a dropdown) should be auto-filled with the chassis just registered, on
        # both New Ticket and an existing ticket.
        s = hd.FORM_SCRIPT
        self.assertIn('fillInFormField: { name: "fx_chassis_no", label: "Chassis No" }', s)
        self.assertIn("fillInForm", s)

    def test_form_field_lookup_survives_a_required_fields_asterisk(self):
        # bug found 15-Dec-2026, live-browser check: on New Ticket, a required field's "*"
        # lands in the SAME text node as its label ("Chassis No *"), so matching the label by
        # exact text missed it there and the auto-fill silently did nothing (it still worked on
        # the existing-ticket sidebar panel, whose label carries no asterisk). Fixed by hooking
        # the data-fieldname wrapper New Ticket's field grid carries, with a trailing-"*"-
        # tolerant label match as the fallback for the sidebar panel, which has no
        # data-fieldname but also no asterisk.
        s = hd.FORM_SCRIPT
        self.assertIn("data-fieldname", s)
        self.assertIn('replace(/\\s*\\*$/, "")', s)

    def test_quick_create_popup_removes_its_escape_listener_on_every_close_path(self):
        # bug found 15-Dec-2026, code audit: only the Escape path itself removed the document-
        # level keydown listener: Save, Cancel and a backdrop click all left it attached, so a
        # busy shift opening many popups built up one stray listener per popup not dismissed
        # with Escape. close() must remove it, so every close path is covered by the one place.
        s = hd.FORM_SCRIPT
        self.assertIn("const close = () => { document.removeEventListener", s)

    def test_quick_create_save_ignores_a_second_call_while_one_is_in_flight(self):
        # bug found 15-Dec-2026, code audit: save() is also reachable straight from the input's
        # Enter keydown, bypassing the Save button's disabled state - two fast Enter presses
        # before the first request returned could insert the record twice.
        s = hd.FORM_SCRIPT
        self.assertIn("if (saveBtn.disabled) return;", s)

    def test_every_manual_stage_has_a_plain_button_label(self):
        from sas_forcex_fleeto.forcex_fleeto.services import ticket_flow as tf
        offered = {s for lane in tf.TRANSITIONS for cur in tf.TRANSITIONS[lane]
                   for s in tf.manual_next_statuses(lane, cur)}
        self.assertEqual(offered - set(hd.STAGE_ACTION_LABELS), set())
        self.assertEqual(hd.STAGE_ACTION_LABELS["Replied"], "Mark as Replied")
        self.assertEqual(hd.STAGE_ACTION_LABELS["Closed"], "Close Ticket")
        self.assertIn(hd.json.dumps(hd.STAGE_ACTION_LABELS), hd.FORM_SCRIPT)


class TestInlineQuickCreateButtons(unittest.TestCase):
    """16-Dec-2026 scope: a "+" beside Customer/Distributor/Dealer/C&F/Chassis No instead of
    the two header buttons, hidden entirely (not shown-then-failing) for the wrong role."""

    def test_can_quick_create_is_checked_once_before_any_button_is_added(self):
        s = hd.FORM_SCRIPT
        self.assertIn('call(api + "can_quick_create")', s)
        checked_at = s.index('call(api + "can_quick_create")')
        added_at = s.index("addInlineQuickCreateButtons()")
        self.assertLess(checked_at, added_at)

    def test_a_disallowed_role_gets_no_button_at_all(self):
        # client ask, 15-Dec-2026 (role-gating UX, 16-Dec): hidden, not rendered-then-refused.
        s = hd.FORM_SCRIPT
        self.assertIn("if (!mayQuickCreate) return;", s)

    def test_five_fields_each_get_an_inline_button(self):
        s = hd.FORM_SCRIPT
        for fieldname in ("customer", "fx_distributor", "fx_dealer", "fx_cnf", "fx_chassis_no"):
            self.assertIn(f'name: "{fieldname}"', s)

    def test_distributor_dealer_cnf_stamp_their_own_customer_group(self):
        # these three share Customer as their doctype, so the party group has to be stamped on
        # the way in - otherwise none of the three would show up filtered by their own dropdown.
        s = hd.FORM_SCRIPT
        self.assertIn('extraFields: { customer_group: "Distributor" }', s)
        self.assertIn('extraFields: { customer_group: "Dealer" }', s)
        self.assertIn('extraFields: { customer_group: "C&F" }', s)

    def test_extra_fields_are_merged_into_the_duplicate_check_and_the_insert(self):
        # a customer_group-stamped duplicate check that ignored extraFields could find a
        # same-named Dealer and silently block a legitimately distinct Distributor.
        # 28-Dec-2026: quickCreatePopup moved from a single fieldname/value pair to a `fields`
        # array (one row per field, Dealer's optional Distributor/C&F picker among them), and
        # the duplicate check gained an opt-out (scopeDuplicateByExtraFields, used by Add
        # Customer) - dupExtra defaults to extraFields unless a caller turns it off.
        s = hd.FORM_SCRIPT
        self.assertIn("...extraFields", s)
        self.assertIn(
            "const dupExtra = scopeDuplicateByExtraFields === false ? {} : (extraFields || {});", s)
        self.assertIn('filters: { [r.fieldname]: values[r.fieldname], ...dupExtra }', s)
        self.assertIn('doc: { doctype, ...values, ...extraFields }', s)

    def test_inline_button_is_only_added_once(self):
        # setupForm can run again on the same page (e.g. after a stage change reload) - a
        # second pass must not stack a second "+" beside an already-handled field.
        s = hd.FORM_SCRIPT
        self.assertIn("fxAddQuickCreateButton", s)
        self.assertIn("dataset.fxQuickCreate", s)

    def test_add_customer_can_pick_a_dealer_at_creation(self):
        # client ask, 29-Dec-2026: the Add Customer popup (an HD Customer, see
        # test_add_customer_creates_an_hd_customer_not_a_plain_customer) can set its own
        # Dealer (HD Customer.dealer - see install.py) right away, instead of only ever being
        # filled in later by the first ticket that happens to use both this Customer and a
        # Dealer together (_save_new_party_relations' existing fill-if-empty).
        s = hd.FORM_SCRIPT
        block = s[s.index('title: "Add Customer"'):s.index('title: "Add Distributor"')]
        self.assertIn('fieldname: "dealer"', block)
        self.assertIn('linkDoctype: "Customer"', block)
        self.assertIn('customer_group: "Dealer"', block)

    def test_distributor_dealer_cnf_popups_name_their_own_entity(self):
        # client ask, 29-Dec-2026: "Customer Name" reads oddly on a popup titled "Add
        # Distributor"/"Add Dealer"/"Add C&F", even though each inserts into doctype Customer
        # under the hood (see test_distributor_dealer_cnf_stamp_their_own_customer_group).
        s = hd.FORM_SCRIPT
        dist_block = s[s.index('title: "Add Distributor"'):s.index('title: "Add Dealer"')]
        dealer_block = s[s.index('title: "Add Dealer"'):s.index('title: "Add C&F"')]
        cnf_block = s[s.index('title: "Add C&F"'):s.index('title: "Add Vehicle"')]
        self.assertIn('label: "Distributor Name"', dist_block)
        self.assertIn('label: "Dealer Name"', dealer_block)
        self.assertIn('label: "C&F Name"', cnf_block)

    def test_primary_field_label_shows_a_required_asterisk(self):
        # client ask, 29-Dec-2026: the popup never says the primary field (the only
        # mandatory one - see test_quick_create_popups_ask_for_one_field_only) is required,
        # so it reads like every other optional row until Save silently refuses to do
        # anything until it is filled in.
        s = hd.FORM_SCRIPT
        self.assertIn("fx-qc-required", s)
        self.assertIn("requiredMark(r)", s)

    def test_customer_selection_prefills_its_own_dealer_on_new_and_existing_tickets(self):
        # client ask, 29-Dec-2026: picking a Customer with its own Dealer on file (the field
        # just added above) should preview that Dealer immediately, the same way picking a
        # Dealer already previews Distributor/C&F (prefillBpChain, above). One handler inside
        # the same function covers New Ticket and the existing-ticket sidebar alike, exactly
        # as the Dealer/Distributor handlers already do (no New-Ticket-only guard anywhere in
        # prefillBpChain - see the bug note above it).
        s = hd.FORM_SCRIPT
        self.assertIn('call(api + "customer_dealer"', s)
        self.assertIn('selectInForm({ name: "fx_dealer", label: "Dealer" }, chain.dealer, filled)', s)


class TestVehicleSummaryDisplay(unittest.TestCase):
    """client ask, 16-Dec-2026: Model/Colour shown next to Chassis No once it resolves to a
    known vehicle (FRD's auto-populated Model/Color on the Warranty Ticket screen)."""

    def test_form_script_calls_vehicle_summary(self):
        s = hd.FORM_SCRIPT
        self.assertIn('call(api + "vehicle_summary"', s)

    def test_only_added_once_per_page(self):
        s = hd.FORM_SCRIPT
        self.assertIn("showVehicleSummary", s)
        self.assertIn("dataset.fxVehicleSummary", s)

    def test_refreshes_when_the_field_loses_focus(self):
        s = hd.FORM_SCRIPT
        self.assertIn('addEventListener("blur"', s)


class TestInvoiceHierarchyDisplay(unittest.TestCase):
    """client ask, 16-Dec-2026: "View Invoice Hierarchy" beside Chassis No, showing the
    Konnect -> Primary invoice chain for that vehicle (FRD's Warranty Ticket screen).
    All 5 levels, skipping any with no invoice number - client confirmed, 16-Dec-2026."""

    def test_form_script_has_the_link_and_calls_invoice_hierarchy(self):
        s = hd.FORM_SCRIPT
        self.assertIn("View Invoice Hierarchy", s)
        self.assertIn('call(api + "invoice_hierarchy"', s)
        self.assertIn("fxShowInvoiceHierarchy", s)

    def test_only_added_once_per_page(self):
        s = hd.FORM_SCRIPT
        self.assertIn("dataset.fxInvoiceHierarchy", s)

    def test_modal_closes_on_escape_and_backdrop_like_the_other_popups(self):
        s = hd.FORM_SCRIPT
        block = s[s.index("function fxShowInvoiceHierarchy"):]
        self.assertIn('e.key === "Escape"', block)
        self.assertIn("e.target === overlay", block)
        self.assertIn("removeEventListener", block)


class TestClaimPanelRules(unittest.TestCase):
    """Parts and evidence edited from Helpdesk: only safe fields, only new parts removed."""

    def test_only_evidence_fields_can_be_set(self):
        self.assertTrue(hd.is_evidence_field("fx_customer_invoice"))
        self.assertFalse(hd.is_evidence_field("fx_stage"))
        self.assertFalse(hd.is_evidence_field("owner"))

    def test_only_a_part_not_yet_received_can_be_removed(self):
        self.assertTrue(hd.can_remove_part("New"))
        self.assertFalse(hd.can_remove_part("To Inspect"))
        self.assertTrue(hd.can_remove_part(None))  # a row not saved yet

    def test_linked_document_shows_its_own_status(self):
        # A booking is never submitted, so "Draft" would hide that it is Assigned or Done.
        self.assertEqual(hd.linked_state({"docstatus": 0, "status": "Assigned"}), "Assigned")
        self.assertEqual(hd.linked_state({"docstatus": 0, "workflow_state": "Pending CRM"}), "Pending CRM")
        self.assertEqual(hd.linked_state({"docstatus": 0}), "Draft")
        self.assertEqual(hd.linked_state({"docstatus": 1}), "Submitted")
        self.assertEqual(hd.linked_state({"docstatus": 2}), "Cancelled")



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


class TestNewTicketFieldsFromReview(unittest.TestCase):
    """PDF comments of 3-Dec-2026 on the New Ticket form."""

    def fields(self):
        return {f["fieldname"]: f for f in hd.CUSTOM_FIELDS["HD Ticket"]}

    def test_new_fields_on_the_new_ticket_form(self):
        names = hd.TEMPLATE_FIELDS
        for fn in ("fx_distributor", "fx_dealer", "fx_cnf", "fx_chassis_no", "fx_mobile"):
            self.assertIn(fn, names)
        self.assertNotIn("fx_vehicle", names)  # tagged by typing the chassis instead (vehicle registry not complete)

    def test_partner_fields_are_dropdowns(self):
        f = self.fields()
        for fn in ("fx_distributor", "fx_dealer", "fx_cnf"):
            self.assertEqual((f[fn]["fieldtype"], f[fn]["options"]), ("Link", "Customer"), fn)

    def test_nature_of_complaint_is_set_by_crm_after_opening(self):
        f = self.fields()["fx_complaint_nature"]
        self.assertEqual(f["options"].split("\n")[1:], ["Service", "Warranty", "PDI", "Transit", "Quality", "Training"])
        self.assertEqual(f["depends_on"], hd.NOT_ON_NEW_TICKET)
        self.assertIn("fx_complaint_nature", hd.TEMPLATE_FIELDS)

    def test_claim_for_has_instore_cnf(self):
        from sas_forcex_fleeto.forcex_fleeto.services.constants import ClaimFor
        self.assertIn("Instore - C&F", ClaimFor.values())
        self.assertIn("Instore - C&F", self.fields()["fx_claim_for"]["options"].split("\n"))

    def test_unspecified_ticket_type_exists(self):
        self.assertIn("Unspecified", hd.TICKET_TYPES)
        self.assertNotIn("Unspecified", hd.LANES)  # no FLEETO flow until CRM picks Service or Warranty

    def test_vehicle_found_from_the_typed_chassis(self):
        self.assertEqual(hd.normalise_chassis("  md9demxx260000008 "), "MD9DEMXX260000008")
        self.assertEqual(hd.normalise_chassis("MD9 DEM-XX 2600"), "MD9DEMXX2600")
        self.assertEqual(hd.normalise_chassis(None), "")


class TestReview3DecCleanups(unittest.TestCase):
    """Old fields hidden, party dropdowns filtered by customer group (decided 9-Dec)."""

    def field(self, name):
        return next(f for f in hd.CUSTOM_FIELDS["HD Ticket"] if f["fieldname"] == name)

    def test_old_vehicle_and_dealer_distributor_fields_are_hidden(self):
        for name in hd.HIDDEN_OLD_FIELDS:
            self.assertEqual(self.field(name).get("hidden"), 1, name)

    def test_hidden_fields_leave_the_ticket_template(self):
        rows = [{"fieldname": "fx_vehicle"}, {"fieldname": "fx_business_partner"}, {"fieldname": "site_field"}]
        names = [r["fieldname"] for r in hd.ordered_template_rows(rows)]
        self.assertNotIn("fx_vehicle", names)
        self.assertNotIn("fx_business_partner", names)
        self.assertIn("site_field", names)   # rows the site added are kept

    def test_each_party_dropdown_lists_only_its_customer_group(self):
        import json

        for fieldname, group in hd.PARTY_GROUPS.items():
            self.assertEqual(json.loads(self.field(fieldname)["link_filters"]),
                             [["Customer", "customer_group", "=", group]])
        self.assertEqual(set(hd.PARTY_GROUPS.values()), {"Distributor", "Dealer", "C&F"})



class TestOneTicketScreen(unittest.TestCase):
    """Helpdesk is the only ticket screen (9 Dec): what the Desk form offered moves into its panel."""

    def test_vehicle_parts_not_yet_claimed_are_offered(self):
        comps = [{"serial_no": "M1", "component_type": "Motor"}, {"serial_no": "B1", "component_type": "Battery"},
                 {"serial_no": "", "component_type": "Charger"}]
        self.assertEqual(hd.vehicle_parts_to_offer(comps, {"B1"}), [{"serial_no": "M1", "component_type": "Motor"}])

    def test_offer_ignores_case_and_spaces_of_claimed_serials(self):
        self.assertEqual(hd.vehicle_parts_to_offer([{"serial_no": "m1 ", "component_type": "Motor"}], {"M1"}), [])

    def test_part_waits_for_inspection_until_one_is_made(self):
        self.assertTrue(hd.needs_inspection("To Inspect", None))
        self.assertFalse(hd.needs_inspection("To Inspect", "MI-0001"))
        self.assertFalse(hd.needs_inspection("New", None))

    def test_inspection_already_started_is_continued_not_doubled(self):
        started = {"DEMO-BAT-0201": "MIR-2026-0001"}
        self.assertEqual(hd.inspect_action("To Inspect", None, "DEMO-BAT-0201", started), ("continue", "MIR-2026-0001"))
        self.assertEqual(hd.inspect_action("To Inspect", None, "OTHER-1", started), ("new", None))
        self.assertEqual(hd.inspect_action("Inspected", "MIR-2026-0001", "DEMO-BAT-0201", started), (None, None))


class TestActivityTimes(unittest.TestCase):
    """Ticket activity: the full date and time beside Helpdesk's "x hours ago" (client, 9 Dec)."""

    def test_keys_match_the_activity_item_ids_and_read_like_helpdesk(self):
        import datetime as dt

        got = hd.activity_times([("kvufre5ana", dt.datetime(2026, 12, 8, 20, 3))],
                                [("l0dhm4ce7h", dt.datetime(2026, 12, 8, 9, 5))])
        self.assertEqual(got, {"email:kvufre5ana": "Tue, Dec 8, 2026 8:03 PM",
                               "comment:l0dhm4ce7h": "Tue, Dec 8, 2026 9:05 AM"})

    def test_rows_without_a_time_are_left_out(self):
        self.assertEqual(hd.activity_times([("x", None)], []), {})
