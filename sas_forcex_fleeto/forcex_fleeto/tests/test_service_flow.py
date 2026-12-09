"""Integration: the service lane from the 3-Dec-2026 review, end to end on a real site.

Booking -> Visit Scheduled, job card -> Visited, expense sent -> Job Expense, and the ticket
leaves Job Expense only after the Service Head and CRM approve. Every move is logged.
"""

import unittest

import frappe
from frappe.model.workflow import apply_workflow
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, add_to_date, now_datetime, nowdate

from sas_forcex_fleeto.forcex_fleeto.integrations import helpdesk
from sas_forcex_fleeto.forcex_fleeto.services import expenses as ex
from sas_forcex_fleeto.forcex_fleeto.services.constants import Status as S

PNG = "data:image/png;base64,iVBORw0KGgo="


def company():
    return frappe.db.get_single_value("Global Defaults", "default_company") or next(
        iter(frappe.get_all("Company", pluck="name", limit=1)), None)


def engineer():
    emp = frappe.db.get_value("Employee", {"employee_name": "FX Flow Engineer"})
    return emp or frappe.get_doc({"doctype": "Employee", "first_name": "FX Flow Engineer", "gender": "Male",
                                  "date_of_birth": "1990-01-01", "date_of_joining": "2020-01-01",
                                  "company": company(), "status": "Active"}).insert().name


def service_ticket():
    return frappe.get_doc({"doctype": "HD Ticket", "subject": "Flow test", "raised_by": "flow.test@example.com",
                           "description": "test", "ticket_type": "Service"}).insert(ignore_permissions=True)


def tomorrow():
    return add_days(nowdate(), 1)


def stage(name):
    return frappe.db.get_value("HD Ticket", name, "fx_stage")


class TestServiceFlow(IntegrationTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if not company():
            raise unittest.SkipTest("No Company on this site")
        helpdesk.setup()

    def to_tech_co_replied(self):
        t = service_ticket()
        for s in (S.OPEN, S.REPLIED, S.ASSIGNED_TECH_CO, S.TECH_CO_REPLIED):
            helpdesk.set_stage(t.name, s)
        return t.name

    def visit(self, ticket, start="09:00:00", end="10:00:00"):
        tech = engineer()
        frappe.db.delete("FX Technician Booking", {"technician": tech, "booking_date": tomorrow(), "from_time": start})
        b = frappe.get_doc({"doctype": "FX Technician Booking", "technician": tech, "ticket": ticket,
                            "booking_date": tomorrow(), "from_time": start, "to_time": end,
                            "status": "Assigned", "notify": 0}).insert()
        self.assertEqual(stage(ticket), S.VISIT_SCHEDULED)
        arrive = now_datetime()
        jc = frappe.get_doc({"doctype": "FX Job Card", "booking": b.name, "ticket": ticket, "technician": tech,
                             "arrival_time": arrive, "departure_time": add_to_date(arrive, minutes=30),
                             "arrival_lat": 22.57, "arrival_lng": 88.36, "odometer_km": 100,
                             "odometer_photo": "/files/odo.png", "vehicle_status": "READY",
                             "customer_signature": PNG, "technician_signature": PNG}).insert()
        jc.submit()
        self.assertEqual(stage(ticket), S.VISITED)
        return jc.name

    def expense(self, job_card):
        e = frappe.get_doc({"doctype": "FX Job Expense", "job_card": job_card, "expenses": [
            {"from_place": "Office", "to_place": "Customer", "mode": "Bike", "km": 12, "travel_exp": 120, "food_bev": 50}]})
        return e.insert()

    def test_case_1_visit_expense_approval_then_resolved(self):
        t = self.to_tech_co_replied()
        e = self.expense(self.visit(t))
        self.assertEqual(e.grand_total, 170)
        apply_workflow(e, "Send for Approval")
        self.assertEqual(stage(t), S.JOB_EXPENSE)
        with self.assertRaises(frappe.ValidationError):          # not approved yet
            helpdesk.set_stage(t, S.RESOLVED)
        self.assertEqual(helpdesk.next_stages(t), [])             # so no button is offered either
        apply_workflow(frappe.get_doc("FX Job Expense", e.name), "Approve")   # Service Head
        with self.assertRaises(frappe.ValidationError):          # CRM still to approve
            helpdesk.set_stage(t, S.RESOLVED)
        apply_workflow(frappe.get_doc("FX Job Expense", e.name), "Approve")   # CRM
        self.assertEqual(frappe.db.get_value("FX Job Expense", e.name, "workflow_state"), ex.APPROVED)
        self.assertEqual(helpdesk.next_stages(t), [S.RESOLVED])  # another visit is booked, never a button
        self.assertEqual(helpdesk.set_stage(t, S.RESOLVED), S.RESOLVED)

    def test_case_2_resolved_without_visit(self):
        t = self.to_tech_co_replied()
        self.assertEqual(helpdesk.set_stage(t, S.RESOLVED), S.RESOLVED)

    def test_document_stages_cannot_be_set_by_hand(self):
        t = self.to_tech_co_replied()
        with self.assertRaises(frappe.ValidationError):
            helpdesk.set_stage(t, S.VISIT_SCHEDULED)
        self.assertNotIn(S.VISIT_SCHEDULED, helpdesk.next_stages(t))

    def test_expense_needs_a_submitted_job_card(self):
        t = self.to_tech_co_replied()
        tech = engineer()
        frappe.db.delete("FX Technician Booking", {"technician": tech, "booking_date": tomorrow(), "from_time": "11:00:00"})
        b = frappe.get_doc({"doctype": "FX Technician Booking", "technician": tech, "ticket": t,
                            "booking_date": tomorrow(), "from_time": "11:00:00", "to_time": "12:00:00",
                            "status": "Assigned", "notify": 0}).insert()
        # A job card still in draft: the visit details don't matter, only that it is not submitted.
        draft = frappe.get_doc({"doctype": "FX Job Card", "booking": b.name, "ticket": t, "technician": tech,
                                "vehicle_status": "READY"}).insert(ignore_mandatory=True)
        with self.assertRaises(frappe.ValidationError):
            self.expense(draft.name)

    def test_every_move_is_logged_with_user_and_time(self):
        t = self.to_tech_co_replied()
        log = frappe.get_doc("HD Ticket", t).fx_stage_log
        self.assertEqual([r.to_stage for r in log], [S.DRAFT, S.OPEN, S.REPLIED, S.ASSIGNED_TECH_CO, S.TECH_CO_REPLIED])
        self.assertTrue(all(r.changed_by and r.changed_on for r in log))
        # Helpdesk 16 shows ticket comments from core Comment, so the stage note must live there.
        notes = frappe.get_all("Comment", filters={"reference_doctype": "HD Ticket", "reference_name": t,
                                                   "comment_type": "Comment"}, pluck="content")
        self.assertTrue(any("Open → Replied" in n for n in notes), notes)

    def test_booking_in_the_past_is_refused(self):
        t = self.to_tech_co_replied()
        with self.assertRaisesRegex(frappe.ValidationError, "already passed"):
            frappe.get_doc({"doctype": "FX Technician Booking", "technician": engineer(), "ticket": t,
                            "booking_date": add_days(nowdate(), -1), "from_time": "09:00:00",
                            "to_time": "10:00:00", "status": "Assigned", "notify": 0}).insert()

    def test_an_old_booking_can_still_be_closed(self):
        # Marking yesterday's visit Done or Cancelled must not trip the "past" rule.
        old = frappe.get_doc({"doctype": "FX Technician Booking", "technician": engineer(),
                              "booking_date": add_days(nowdate(), -2), "from_time": "17:00:00",
                              "to_time": "18:00:00", "status": "Blocked", "notify": 0})
        old.flags.fx_allow_past_booking = True   # how demo/history data is loaded
        old.insert()
        old.status = "Cancelled"
        old.save()
        self.assertEqual(frappe.db.get_value("FX Technician Booking", old.name, "status"), "Cancelled")

    def test_stepper_shows_where_the_ticket_is(self):
        t = self.to_tech_co_replied()
        steps = {st["stage"]: st for st in helpdesk.get_steps(t)}
        self.assertEqual(steps[S.TECH_CO_REPLIED]["state"], "current")
        self.assertEqual(steps[S.OPEN]["state"], "done")
        self.assertTrue(steps[S.OPEN]["by"] and steps[S.OPEN]["at"])   # who and when, for the tooltip
        self.assertEqual(steps[S.CLOSED]["state"], "todo")

    def test_credit_goes_to_the_dealer_typed_on_the_ticket(self):
        # The hidden Dealer / Distributor field feeds credit notes; it follows the new party fields.
        if not frappe.db.exists("Customer Group", "Dealer"):
            self.skipTest("Party customer groups not set up (run migrate)")
        dealer = frappe.db.get_value("Customer", {"customer_name": "FX Flow Dealer"}) or frappe.get_doc({
            "doctype": "Customer", "customer_name": "FX Flow Dealer", "customer_group": "Dealer",
            "territory": frappe.get_all("Territory", filters={"is_group": 0}, pluck="name", limit=1)[0]}).insert().name
        t = frappe.get_doc({"doctype": "HD Ticket", "subject": "Credit party", "raised_by": "flow.test@example.com",
                            "description": "test", "ticket_type": "Warranty", "fx_claim_for": "Customer Claim",
                            "fx_dealer": dealer}).insert(ignore_permissions=True)
        self.assertEqual(t.fx_business_partner, dealer)

    def test_job_card_prints_like_annex_2(self):
        t = self.to_tech_co_replied()
        e = self.expense(self.visit(t, start="13:00:00", end="14:00:00"))
        html = frappe.get_print("FX Job Expense", e.name, print_format="Service Job Card")
        for text in ("Service Job Card", "Ticket No", t, "Service Person", "BP Name", "Model", "Item Changed",
                     "Travel Exp", "Food &amp; Beverages", "Office", "Customer", "Service Person Signature"):
            self.assertIn(text, html)
        # Dates read like the screens (client, 9 Dec): "Thu, Nov 5, 2026"
        from frappe.utils import getdate

        from sas_forcex_fleeto.forcex_fleeto.services import when
        self.assertIn(when.day(getdate(e.expense_date)), html)

    def test_stale_sla_category_is_corrected_on_any_ticket(self):
        # Seen on dev: a ticket with no type stayed "Replied / Paused" after Replied stopped pausing.
        from sas_forcex_fleeto.forcex_fleeto.patches import sync_status_categories

        t = frappe.get_doc({"doctype": "HD Ticket", "subject": "No type", "raised_by": "flow.test@example.com",
                            "description": "test"}).insert(ignore_permissions=True)
        frappe.db.set_value("HD Ticket", t.name, {"status": "Replied", "status_category": "Paused"},
                            update_modified=False)
        sync_status_categories.execute()
        self.assertEqual(frappe.db.get_value("HD Ticket", t.name, "status_category"),
                         frappe.db.get_value("HD Ticket Status", "Replied", "category"))

    def test_helpdesk_status_moves_with_the_stage(self):
        t = self.to_tech_co_replied()
        # A service step of its own, but an Open category: the SLA clock keeps running.
        self.assertEqual(frappe.db.get_value("HD Ticket", t, ["status", "status_category"]),
                         ("Assigned to Tech Coordinator", "Open"))
        helpdesk.set_stage(t, S.RESOLVED)
        # The category moves with the status: Helpdesk's SLA and resolution date read the category.
        self.assertEqual(frappe.db.get_value("HD Ticket", t, ["status", "status_category"]), ("Resolved", "Resolved"))

