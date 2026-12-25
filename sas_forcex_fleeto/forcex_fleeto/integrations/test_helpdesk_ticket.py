"""
Integration tests: FLEETO tickets as ForceX Helpdesk HD Tickets, with Claimed Parts.

    bench --site fleeto.localhost run-tests --module sas_forcex_fleeto.forcex_fleeto.integrations.test_helpdesk_ticket

This module is not inside a DocType folder, so Frappe builds no _Test records
for it (only EXTRA_TEST_RECORD_DEPENDENCIES would be built, and there are none).
"""

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, nowdate

from sas_forcex_fleeto.forcex_fleeto.integrations import helpdesk
from sas_forcex_fleeto.forcex_fleeto.services.constants import ComponentType, PartState, Status

CHASSIS, SERIAL, CHARGER = "MD9TESTHD00000001", "BAT-HD-0001", "CHG-HD-0001"
EXPIRED_CHASSIS, EXPIRED_SERIAL, FRESH_CHARGER = "MD9TESTHD00000002", "BAT-HD-0002", "CHG-HD-0002"
LI_CHASSIS, LI_PACK = "MD9TESTHD00000003", "LI-HD-0001"
EV = {"fx_customer_invoice": "/files/inv.pdf", "fx_component_photo": "/files/p.png"}


def _policies():
    s = frappe.get_single("FX Service Settings")
    have = {p.component_type for p in s.warranty_policies if not p.model}
    for comp in (ComponentType.LEAD_ACID_BATTERY, ComponentType.LEAD_CHARGER, ComponentType.LITHIUM_BATTERY):
        if comp not in have:
            s.append("warranty_policies", {"component_type": comp, "months": 12})
    s.save()


def _vehicle(chassis, invoice, sold_days_ago, components):
    if frappe.db.exists("FX Vehicle Registry", chassis):
        return
    start = add_days(nowdate(), -sold_days_ago)
    frappe.get_doc({"doctype": "FX Vehicle Registry", "chassis_no": chassis, "customer_name": "HD Test Rider",
                    "mobile": "+919830000099", "konnect_invoice_no": invoice, "invoice_date": start,
                    "components": [{"component_type": c, "serial_no": s, "warranty_start": start,
                                    "warranty_end": add_days(nowdate(), end)} for c, s, end in components]}).insert()


def vehicles():
    """A 30-day-old scooter (battery + charger in warranty) and a 400-day-old one whose
    battery expired yesterday but whose replacement charger is still covered."""
    _policies()
    _vehicle(CHASSIS, "TINV-HD-1", 30, [(ComponentType.LEAD_ACID_BATTERY, SERIAL, 334),
                                        (ComponentType.LEAD_CHARGER, CHARGER, 334)])
    _vehicle(EXPIRED_CHASSIS, "TINV-HD-2", 400, [(ComponentType.LEAD_ACID_BATTERY, EXPIRED_SERIAL, -1),
                                                 (ComponentType.LEAD_CHARGER, FRESH_CHARGER, 200)])
    # six months old, 3-year lithium pack: about 30 months of warranty left
    _vehicle(LI_CHASSIS, "TINV-HD-3", 182, [(ComponentType.LITHIUM_BATTERY, LI_PACK, 913)])


def ticket(parts=None, vehicle=CHASSIS, **kw):
    """A warranty claim; `parts` = list of serials or row dicts (default: the battery)."""
    vehicles()
    rows = [p if isinstance(p, dict) else {"serial_no": p, "issue": "test fault"} for p in (parts or [SERIAL])]
    return frappe.get_doc({"doctype": "HD Ticket", "subject": "HD test claim", "raised_by": "hd.test@example.com",
                           "description": "test", "ticket_type": "Warranty", "fx_claim_for": "Customer Claim",
                           "fx_vehicle": vehicle, "fx_parts": rows, **kw}).insert(ignore_permissions=True)


def states(ticket_name):
    return {p.serial_no: p.state for p in frappe.get_doc("HD Ticket", ticket_name).fx_parts}


def inspect(ticket_name, serial, finding, action=None, **kw):
    return frappe.get_doc({"doctype": "FX Material Inspection", "ticket": ticket_name, "serial_no": serial,
                           "finding": finding, "settlement_action": action, **kw}).insert()


class TestHelpdeskTicket(IntegrationTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        helpdesk.setup()  # fields / ticket types exist on any site with helpdesk installed

    def test_konnect_match_and_warranty_per_part(self):
        t = ticket()
        p = t.fx_parts[0]
        self.assertEqual((t.fx_stage, p.component_type, p.warranty_status, p.state),
                         (Status.DRAFT, ComponentType.LEAD_ACID_BATTERY, "Active", PartState.NEW))
        self.assertIn(SERIAL, t.fx_parts_summary)

    def test_evidence_gate(self):
        t = ticket()
        with self.assertRaises(frappe.ValidationError):
            helpdesk.set_stage(t.name, Status.OPEN)
        t2 = ticket(**EV)
        self.assertEqual(helpdesk.set_stage(t2.name, Status.OPEN), Status.OPEN)

    def test_a_claim_needs_at_least_one_part(self):
        vehicles()
        t = frappe.get_doc({"doctype": "HD Ticket", "subject": "No parts", "raised_by": "hd.test@example.com",
                            "description": "x", "ticket_type": "Warranty", "fx_claim_for": "Customer Claim",
                            "fx_vehicle": CHASSIS, **EV}).insert(ignore_permissions=True)
        with self.assertRaises(frappe.ValidationError):
            helpdesk.set_stage(t.name, Status.OPEN)

    def test_skipping_stages_blocked(self):
        t = ticket(**EV)
        helpdesk.set_stage(t.name, Status.OPEN)
        with self.assertRaises(frappe.ValidationError):
            helpdesk.set_stage(t.name, Status.DISPATCHED)

    def test_stage_change_does_not_post_a_comment(self):
        """Client ask, 25-Dec-2026: the Comments tab was cluttered with an automatic
        "Stage: X -> Y" note on every transition. The transition is already recorded in
        fx_stage_log (shown in the stage bar); it should not also appear as a Comment."""
        t = ticket(**EV)
        before = frappe.get_all("Comment", filters={"reference_doctype": "HD Ticket", "reference_name": t.name})
        helpdesk.set_stage(t.name, Status.OPEN)
        after = frappe.get_all("Comment", filters={"reference_doctype": "HD Ticket", "reference_name": t.name})
        self.assertEqual(len(after), len(before))
        t.reload()
        self.assertTrue(any(row.to_stage == Status.OPEN for row in t.fx_stage_log))

    def test_helpdesk_status_changes_do_not_touch_stage(self):
        t = ticket(**EV)
        helpdesk.set_stage(t.name, Status.OPEN)
        for st in ("Replied", "Paused", "Open"):
            if frappe.db.exists("HD Ticket Status", st):
                t.reload()
                t.status = st  # what Helpdesk does on its own (agent reply, waiting, customer reply)
                t.save(ignore_permissions=True)
        self.assertEqual(frappe.db.get_value("HD Ticket", t.name, "fx_stage"), Status.OPEN)

    def test_override_reason_required_per_part(self):
        t = ticket(parts=[{"serial_no": "NOT-ON-VEHICLE", "component_type": ComponentType.MOTOR}], **EV)
        with self.assertRaises(frappe.ValidationError):
            helpdesk.set_stage(t.name, Status.OPEN)
        t.reload()
        t.fx_parts[0].override_reason = "Physical tag differs"
        t.save(ignore_permissions=True)
        self.assertEqual(helpdesk.set_stage(t.name, Status.OPEN), Status.OPEN)

    def test_unmatched_serial_leaves_component_type_blank(self):
        """Draft stage, no override: a serial with no Konnect row must not pick up a
        confident-looking component type or warranty status from Frappe's own
        Select-field default (first listed option) - it should stay unset/unknown."""
        t = ticket(parts=[{"serial_no": "NOT-ON-VEHICLE", "issue": "test fault"}], **EV)
        p = t.fx_parts[0]
        self.assertFalse(p.component_type)
        self.assertFalse(p.warranty_status)

    def test_override_with_explicit_component_type_is_kept(self):
        """An agent who already knows the component (serial tag differs from Konnect)
        can type it in manually alongside an override reason; that explicit choice must
        survive save, not be cleared by the unmatched-serial handling above."""
        t = ticket(parts=[{"serial_no": "NOT-ON-VEHICLE", "component_type": ComponentType.MOTOR,
                           "override_reason": "Physical tag differs", "issue": "test fault"}], **EV)
        p = t.fx_parts[0]
        self.assertEqual(p.component_type, ComponentType.MOTOR)

    def test_receive_material_routes_in_warranty_to_inspection(self):
        t = ticket(**EV)
        helpdesk.set_stage(t.name, Status.OPEN)
        self.assertEqual(helpdesk.receive_material(t.name), Status.UNDER_INSPECTION)
        self.assertEqual(states(t.name), {SERIAL: PartState.TO_INSPECT})

    def test_non_fleeto_ticket_is_stock_helpdesk(self):
        t = frappe.get_doc({"doctype": "HD Ticket", "subject": "General question", "raised_by": "hd.test@example.com",
                            "description": "x"}).insert(ignore_permissions=True)
        self.assertFalse(helpdesk.next_stages(t.name))

    def test_mir_cannot_replace_lead_acid(self):
        t = ticket(**EV)
        helpdesk.set_stage(t.name, Status.OPEN)
        helpdesk.receive_material(t.name)
        with self.assertRaises(frappe.ValidationError):
            inspect(t.name, SERIAL, "Irreparable", "Replace Unit", replacement_serial="X", md_approved=1,
                    scrap_tag="PCB-HAZ-1")

    def test_irreparable_lead_acid_needs_scrap_tag_and_defaults_to_credit(self):
        t = ticket(**EV)
        helpdesk.set_stage(t.name, Status.OPEN)
        helpdesk.receive_material(t.name)
        with self.assertRaises(frappe.ValidationError):
            inspect(t.name, SERIAL, "Irreparable", invoiced_value=6500)
        mir = inspect(t.name, SERIAL, "Irreparable", invoiced_value=6500, scrap_tag="PCB-HAZ-2026-8819")
        self.assertEqual((mir.component_type, mir.settlement_action, mir.credit_note_amount, mir.original_invoice),
                         (ComponentType.LEAD_ACID_BATTERY, "Issue Credit Note", 6500, "TINV-HD-1"))

    def test_only_a_part_waiting_for_inspection_can_be_inspected(self):
        t = ticket(**EV)
        with self.assertRaises(frappe.ValidationError):  # still New: not received yet
            inspect(t.name, SERIAL, "Found OK")
        with self.assertRaises(frappe.ValidationError):  # not a part of this claim
            inspect(t.name, "SOME-OTHER-SERIAL", "Found OK")


class TestWarrantyGate(IntegrationTestCase):
    """Review fixes B1 + B2, now per part: the rules hold on every save path."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        helpdesk.setup()

    def test_new_ticket_cannot_start_mid_flow(self):
        with self.assertRaises(frappe.ValidationError):
            ticket(fx_stage=Status.CLOSED, **EV)

    def test_material_received_button_takes_the_warranty_decision(self):
        t = ticket(parts=[EXPIRED_SERIAL], vehicle=EXPIRED_CHASSIS, **EV)
        helpdesk.set_stage(t.name, Status.OPEN)
        # The agent presses "Material Received"; an expired part without goodwill is rejected.
        self.assertEqual(helpdesk.set_stage(t.name, Status.MATERIAL_RECEIVED), Status.REJECTED)

    def test_document_driven_stage_cannot_be_moved_by_hand(self):
        t = ticket(**EV)
        helpdesk.set_stage(t.name, Status.OPEN)
        helpdesk.receive_material(t.name)  # -> Under Inspection
        t.reload()
        t.fx_stage = Status.READY_TO_DISPATCH  # e.g. edited in Desk or sent by another API client
        with self.assertRaises(frappe.ValidationError):
            t.save(ignore_permissions=True)
        t.reload()  # the refused stage must not linger in memory either
        self.assertEqual(helpdesk.next_stages_for(t), [])

    def test_goodwill_is_decided_per_part_by_the_approver(self):
        t = ticket(parts=[{"serial_no": EXPIRED_SERIAL, "goodwill_requested": 1}], vehicle=EXPIRED_CHASSIS, **EV)
        helpdesk.set_stage(t.name, Status.OPEN)
        self.assertEqual(helpdesk.receive_material(t.name), Status.GOODWILL_PENDING)
        part = frappe.get_doc("HD Ticket", t.name).fx_parts[0].name
        frappe.set_user("hd.test@example.com")  # an ordinary user, not FX Operations Head
        try:
            with self.assertRaises(frappe.PermissionError):
                helpdesk.decide_goodwill(t.name, part, 1)
        finally:
            frappe.set_user("Administrator")
        self.assertEqual(helpdesk.decide_goodwill(t.name, part, 1), Status.UNDER_INSPECTION)
        self.assertEqual(frappe.db.get_value(helpdesk.PART_DOCTYPE, part, "goodwill_decided_by"), "Administrator")


class TestMultiPartClaim(IntegrationTestCase):
    """One ticket, several faulty parts: each part settles on its own, the ticket follows them."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        helpdesk.setup()

    def test_ticket_waits_for_its_last_part(self):
        t = ticket(parts=[SERIAL, CHARGER], **EV)
        helpdesk.set_stage(t.name, Status.OPEN)
        self.assertEqual(helpdesk.receive_material(t.name), Status.UNDER_INSPECTION)
        self.assertEqual(states(t.name), {SERIAL: PartState.TO_INSPECT, CHARGER: PartState.TO_INSPECT})

        inspect(t.name, SERIAL, "Irreparable", "Reject Claim", scrap_tag="PCB-HAZ-3").submit()
        self.assertEqual(frappe.db.get_value("HD Ticket", t.name, "fx_stage"), Status.UNDER_INSPECTION)  # charger left
        self.assertIn("Rejected", frappe.db.get_value("HD Ticket", t.name, "fx_parts_summary"))

        mir = inspect(t.name, CHARGER, "Found OK")
        mir.submit()
        self.assertEqual(frappe.db.get_value("HD Ticket", t.name, "fx_stage"), Status.READY_TO_DISPATCH)
        self.assertEqual(states(t.name), {SERIAL: PartState.REJECTED, CHARGER: PartState.TO_RETURN})
        charger = next(p for p in frappe.get_doc("HD Ticket", t.name).fx_parts if p.serial_no == CHARGER)
        self.assertEqual((charger.inspection, charger.settlement_action), (mir.name, "Same Return"))

    def test_mixed_claim_goodwill_part_holds_then_releases(self):
        t = ticket(parts=[{"serial_no": EXPIRED_SERIAL, "goodwill_requested": 1}, FRESH_CHARGER],
                   vehicle=EXPIRED_CHASSIS, **EV)
        helpdesk.set_stage(t.name, Status.OPEN)
        self.assertEqual(helpdesk.receive_material(t.name), Status.GOODWILL_PENDING)
        self.assertEqual(states(t.name), {EXPIRED_SERIAL: PartState.GOODWILL, FRESH_CHARGER: PartState.TO_INSPECT})

        inspect(t.name, FRESH_CHARGER, "Repairable").submit()  # inspected while the battery waits
        self.assertEqual(frappe.db.get_value("HD Ticket", t.name, "fx_stage"), Status.GOODWILL_PENDING)

        battery = next(p for p in frappe.get_doc("HD Ticket", t.name).fx_parts if p.serial_no == EXPIRED_SERIAL)
        self.assertEqual(helpdesk.decide_goodwill(t.name, battery.name, 0), Status.READY_TO_DISPATCH)

    def test_system_fields_cannot_be_rewound_from_a_form(self):
        t = ticket(**EV)
        helpdesk.set_stage(t.name, Status.OPEN)
        helpdesk.receive_material(t.name)
        t.reload()
        t.fx_parts[0].state = PartState.CREDITED  # tampered or stale form
        t.fx_parts[0].warranty_status = "Expired"
        t.save(ignore_permissions=True)
        self.assertEqual(states(t.name), {SERIAL: PartState.TO_INSPECT})

    def test_a_part_that_moved_on_cannot_be_removed(self):
        t = ticket(parts=[SERIAL, CHARGER], **EV)
        helpdesk.set_stage(t.name, Status.OPEN)
        helpdesk.receive_material(t.name)
        t.reload()
        t.fx_parts = [p for p in t.fx_parts if p.serial_no != CHARGER]
        with self.assertRaises(frappe.ValidationError):
            t.save(ignore_permissions=True)


def _component(chassis, serial):
    return next((c for c in frappe.get_doc("FX Vehicle Registry", chassis).components if c.serial_no == serial), None)


def _received(parts, vehicle=CHASSIS):
    t = ticket(parts=parts, vehicle=vehicle, **EV)
    helpdesk.set_stage(t.name, Status.OPEN)
    helpdesk.receive_material(t.name)
    return t


def _supplier():
    if not frappe.db.exists("Supplier", "HD Test Supplier"):
        group = frappe.get_all("Supplier Group", filters={"is_group": 0}, pluck="name", limit=1)
        frappe.get_doc({"doctype": "Supplier", "supplier_name": "HD Test Supplier",
                        "supplier_group": group[0] if group else None}).insert()
    return "HD Test Supplier"


def _dealer_customer():
    if not frappe.db.exists("Customer", "HD Test Dealer"):
        frappe.get_doc({"doctype": "Customer", "customer_name": "HD Test Dealer",
                        "customer_group": "Dealer"}).insert()
    return "HD Test Dealer"


class TestReplacementKeepsEndDate(IntegrationTestCase):
    """A replaced part's new serial keeps the old end date: total warranty minus the time used."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        helpdesk.setup()

    # Each test gets its own scooter: a replacement changes the registry for good, so a shared
    # vehicle would leave the next test (or the next run) without an active part to replace.
    def _fresh(self, component, prefix, sold_days_ago, end_days):
        tag = frappe.generate_hash(length=6).upper()
        chassis, serial = f"MD9RP{tag}", f"{prefix}-{tag}"
        vehicles()  # warranty policies
        _vehicle(chassis, f"TINV-RP-{tag}", sold_days_ago, [(component, serial, end_days)])
        return chassis, serial, tag

    def test_replace_from_stock(self):
        chassis, charger, tag = self._fresh(ComponentType.LEAD_CHARGER, "CHG", 30, 334)
        t = _received([charger], vehicle=chassis)
        end = _component(chassis, charger).warranty_end
        new_serial = f"CHG-NEW-{tag}"
        inspect(t.name, charger, "Irreparable", "Replace Unit", replacement_serial=new_serial).submit()
        old, new = _component(chassis, charger), _component(chassis, new_serial)
        self.assertEqual((old.status, old.replaced_by_serial), ("Replaced", new_serial))
        self.assertEqual(new.warranty_end, end)
        self.assertEqual(frappe.get_doc("HD Ticket", t.name).fx_parts[0].replaced_by, new_serial)

    def test_lithium_pack_swapped_from_stock(self):
        # six months old, 3-year pack: about 30 months left, and the new pack keeps exactly that
        chassis, pack, tag = self._fresh(ComponentType.LITHIUM_BATTERY, "LI", 182, 913)
        t = _received([pack], vehicle=chassis)
        end = _component(chassis, pack).warranty_end
        inspect(t.name, pack, "Irreparable", "Replace Unit", replacement_serial=f"LI-STOCK-{tag}").submit()
        self.assertEqual(_component(chassis, f"LI-STOCK-{tag}").warranty_end, end)

    def test_supplier_returns_a_different_pack(self):
        chassis, pack, tag = self._fresh(ComponentType.LITHIUM_BATTERY, "LI", 182, 913)
        t = _received([pack], vehicle=chassis)
        end = _component(chassis, pack).warranty_end
        inspect(t.name, pack, "Irreparable").submit()  # lithium default: Send to Supplier
        rma = frappe.get_doc("FX Supplier RMA", {"ticket": t.name, "component_serial": pack})
        rma.supplier = _supplier()
        rma.status = "Sent to Supplier"
        rma.save()
        self.assertEqual(frappe.db.get_value("HD Ticket", t.name, "fx_stage"), Status.AT_SUPPLIER)
        rma.status, rma.returned_serial = "Repaired Pack Returned", f"LI-SUPP-{tag}"
        rma.save()
        self.assertEqual(frappe.db.get_value("HD Ticket", t.name, "fx_stage"), Status.RECEIVED_FROM_SUPPLIER)
        self.assertEqual(_component(chassis, f"LI-SUPP-{tag}").warranty_end, end)
        self.assertEqual(_component(chassis, pack).status, "Replaced")


class TestStatusCategoryResync(IntegrationTestCase):
    """F3 (audit, 15-Dec-2026): editing a status's category on HD Ticket Status must not leave
    the tickets already sitting in it behind - patches/sync_status_categories.py only fixed the
    drift once; a hook (integrations/helpdesk.resync_status_category) has to catch it from here."""

    STATUS = "FX Test Resync Status"

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if not frappe.db.exists("HD Ticket Status", cls.STATUS):
            frappe.get_doc({"doctype": "HD Ticket Status", "label_agent": cls.STATUS,
                            "category": "Open"}).insert(ignore_permissions=True)

    def setUp(self):
        # Every test starts the status back at Open, and a ticket parked on it at the same category.
        frappe.db.set_value("HD Ticket Status", self.STATUS, "category", "Open")
        self.ticket = ticket()
        frappe.db.set_value("HD Ticket", self.ticket.name, {"status": self.STATUS, "status_category": "Open"},
                            update_modified=False)

    def test_changing_the_category_resyncs_tickets_already_in_that_status(self):
        status_doc = frappe.get_doc("HD Ticket Status", self.STATUS)
        status_doc.category = "Paused"
        status_doc.save(ignore_permissions=True)
        self.assertEqual(frappe.db.get_value("HD Ticket", self.ticket.name, "status_category"), "Paused")

    def test_saving_the_status_without_changing_the_category_touches_nothing(self):
        status_doc = frappe.get_doc("HD Ticket Status", self.STATUS)
        status_doc.save(ignore_permissions=True)  # no category change: the hook should no-op
        self.assertEqual(frappe.db.get_value("HD Ticket", self.ticket.name, "status_category"), "Open")


class TestHiddenFieldResolvers(IntegrationTestCase):
    """F4 (audit, 15-Dec-2026): fx_vehicle and fx_business_partner are only kept in step with
    the visible fields by a normal save (_link_vehicle, _fill_credit_party in validate()). A
    ticket written straight to the database, or brought in by an import, can leave them blank
    while Chassis No / Dealer / Distributor / C&F are filled - resolve_ticket_vehicle and
    resolve_ticket_party are the one place credit notes, WhatsApp, inspection and the registry
    should read these from, so they still see the right vehicle and party in that case."""

    def test_vehicle_resolver_uses_fx_vehicle_when_it_is_set(self):
        t = ticket()
        self.assertEqual(helpdesk.resolve_ticket_vehicle(t.name), CHASSIS)

    def test_vehicle_resolver_falls_back_to_chassis_no_when_fx_vehicle_is_blank(self):
        t = ticket()
        frappe.db.set_value("HD Ticket", t.name, "fx_vehicle", None, update_modified=False)
        self.assertEqual(helpdesk.resolve_ticket_vehicle(t.name), CHASSIS)

    def test_vehicle_resolver_ignores_a_chassis_no_that_is_not_a_real_vehicle(self):
        t = ticket()
        frappe.db.set_value("HD Ticket", t.name, {"fx_vehicle": None, "fx_chassis_no": "NOSUCHVEHICLEXX"},
                            update_modified=False)
        self.assertIsNone(helpdesk.resolve_ticket_vehicle(t.name))

    def test_party_resolver_uses_fx_business_partner_when_it_is_set(self):
        dealer = _dealer_customer()
        t = ticket(fx_claim_for="Instore - Dealer", fx_dealer=dealer)
        self.assertEqual(helpdesk.resolve_ticket_party(t.name), dealer)

    def test_party_resolver_falls_back_to_the_dealer_field_when_fx_business_partner_is_blank(self):
        dealer = _dealer_customer()
        t = ticket(fx_claim_for="Instore - Dealer", fx_dealer=dealer)
        frappe.db.set_value("HD Ticket", t.name, "fx_business_partner", None, update_modified=False)
        self.assertEqual(helpdesk.resolve_ticket_party(t.name), dealer)

    def test_party_resolver_returns_none_when_nothing_is_filled(self):
        t = ticket()  # Customer Claim, no dealer/distributor/cnf
        frappe.db.set_value("HD Ticket", t.name, "fx_business_partner", None, update_modified=False)
        self.assertIsNone(helpdesk.resolve_ticket_party(t.name))
