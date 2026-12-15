"""Phase 2: the ticket state machine mirrors the FLEETO process flow (service lane: review of 3-Dec-2026)."""

import unittest
from itertools import pairwise

from sas_forcex_fleeto.forcex_fleeto.services import ticket_flow as tf
from sas_forcex_fleeto.forcex_fleeto.services.constants import Status as S
from sas_forcex_fleeto.forcex_fleeto.services.constants import TicketType as T


class TestServiceTrack(unittest.TestCase):
    """The service lane from the review sheet (Comments_031226): every column is a stage."""

    HEAD = (S.DRAFT, S.OPEN, S.REPLIED, S.ASSIGNED_TECH_CO, S.TECH_CO_REPLIED)

    def walk(self, path):
        for old, new in pairwise(path):
            tf.assert_transition(T.SERVICE, old, new)

    def test_case_1_visit_then_resolved(self):
        self.walk([*self.HEAD, S.VISIT_SCHEDULED, S.VISITED, S.JOB_EXPENSE, S.RESOLVED,
                   S.FEEDBACK_PENDING, S.CLOSED])

    def test_case_2_resolved_without_visit(self):
        self.walk([*self.HEAD, S.RESOLVED, S.FEEDBACK_PENDING, S.CLOSED])

    def test_case_3_second_visit(self):
        self.walk([*self.HEAD, S.VISIT_SCHEDULED, S.VISITED, S.JOB_EXPENSE,
                   S.VISIT_SCHEDULED, S.VISITED, S.JOB_EXPENSE, S.RESOLVED])

    def test_unhappy_feedback_goes_back_to_the_tech_coordinator(self):
        tf.assert_transition(T.SERVICE, S.FEEDBACK_PENDING, S.ASSIGNED_TECH_CO)

    def test_crm_must_reply_before_assigning(self):
        with self.assertRaises(tf.InvalidTransition):
            tf.assert_transition(T.SERVICE, S.OPEN, S.ASSIGNED_TECH_CO)

    def test_expenses_cannot_be_skipped_after_a_visit(self):
        with self.assertRaises(tf.InvalidTransition):
            tf.assert_transition(T.SERVICE, S.VISITED, S.RESOLVED)

    def test_service_track_cannot_use_warranty_statuses(self):
        with self.assertRaises(tf.InvalidTransition):
            tf.assert_transition(T.SERVICE, S.OPEN, S.MATERIAL_RECEIVED)

    def test_old_stages_are_gone(self):
        for name in ("INVOICE_VERIFIED", "TELE_TRIAGE", "TECH_ASSIGNED", "VISIT_DONE_UNRESOLVED"):
            self.assertFalse(hasattr(S, name), name)

    # ---- F2 (audit, 15-Dec-2026): reject reads last among the buttons, not first. ----

    def test_the_first_move_offered_from_open_is_replied_not_rejected(self):
        """Alphabetical order put 'Claim Rejected' before 'Replied' on a fresh service ticket -
        the reject button was the agent's first, most prominent choice. Replied comes first now."""
        self.assertEqual(tf.next_statuses(T.SERVICE, S.OPEN), [S.REPLIED, S.REJECTED])

    def test_closed_reads_after_reopening_the_ticket_not_before(self):
        """Feedback Pending offers Closed and a reopen (back to the Tech Co); Closed ends the
        ticket, so it belongs last even though 'Assigned to Tech Coordinator' sorts after it."""
        self.assertEqual(tf.next_statuses(T.SERVICE, S.FEEDBACK_PENDING), [S.ASSIGNED_TECH_CO, S.CLOSED])


class TestExpenseGate(unittest.TestCase):
    """Annex 2: the ticket leaves Job Expense only after the Service Head and CRM approve."""

    def test_unapproved_expense_holds_the_ticket(self):
        for new in (S.RESOLVED, S.VISIT_SCHEDULED):
            with self.assertRaises(tf.InvalidTransition):
                tf.check_expense_gate(S.JOB_EXPENSE, new, expense_approved=False)

    def test_approved_expense_releases_it(self):
        tf.check_expense_gate(S.JOB_EXPENSE, S.RESOLVED, expense_approved=True)
        tf.check_expense_gate(S.JOB_EXPENSE, S.VISIT_SCHEDULED, expense_approved=True)

    def test_other_moves_are_not_affected(self):
        tf.check_expense_gate(S.VISITED, S.JOB_EXPENSE, expense_approved=False)
        tf.check_expense_gate(S.OPEN, S.REPLIED, expense_approved=False)


class TestDocumentDrivenServiceStages(unittest.TestCase):
    """Bookings, job cards and expense forms move these; agents get no button."""

    def test_no_buttons_where_a_document_decides(self):
        self.assertEqual(tf.manual_next_statuses(T.SERVICE, S.VISIT_SCHEDULED), [])
        self.assertEqual(tf.manual_next_statuses(T.SERVICE, S.VISITED), [])

    def test_resolve_without_visit_is_a_button(self):
        self.assertIn(S.RESOLVED, tf.manual_next_statuses(T.SERVICE, S.TECH_CO_REPLIED))
        self.assertNotIn(S.VISIT_SCHEDULED, tf.manual_next_statuses(T.SERVICE, S.TECH_CO_REPLIED))


class TestOldStageMigration(unittest.TestCase):
    def test_every_removed_stage_has_a_home(self):
        self.assertEqual(tf.MIGRATE_OLD_STAGES, {
            "Invoice Verified": S.REPLIED, "Tele-Calling Triage": S.TECH_CO_REPLIED,
            "Technician Assigned": S.VISIT_SCHEDULED, "Visit Done - Unresolved": S.VISITED})


class TestWarrantyTrack(unittest.TestCase):
    def test_lithium_supplier_repair_path(self):
        path = [S.DRAFT, S.OPEN, S.MATERIAL_RECEIVED, S.UNDER_INSPECTION, S.AT_SUPPLIER,
                S.RECEIVED_FROM_SUPPLIER, S.READY_TO_DISPATCH, S.DISPATCHED, S.DELIVERED,
                S.FEEDBACK_PENDING, S.CLOSED]
        for old, new in pairwise(path):
            tf.assert_transition(T.WARRANTY, old, new)

    def test_supplier_credit_path(self):
        tf.assert_transition(T.WARRANTY, S.AT_SUPPLIER, S.CREDIT_NOTE_PENDING)
        tf.assert_transition(T.WARRANTY, S.CREDIT_NOTE_PENDING, S.CLOSED)

    def test_out_of_warranty_goes_to_goodwill_or_rejection(self):
        tf.assert_transition(T.WARRANTY, S.MATERIAL_RECEIVED, S.GOODWILL_PENDING)
        tf.assert_transition(T.WARRANTY, S.GOODWILL_PENDING, S.UNDER_INSPECTION)
        tf.assert_transition(T.WARRANTY, S.GOODWILL_PENDING, S.REJECTED)

    def test_closed_is_terminal(self):
        with self.assertRaises(tf.InvalidTransition):
            tf.assert_transition(T.WARRANTY, S.CLOSED, S.OPEN)

    def test_same_status_is_a_noop(self):
        tf.assert_transition(T.WARRANTY, S.UNDER_INSPECTION, S.UNDER_INSPECTION)

    def test_next_statuses_drive_ui_buttons(self):
        self.assertEqual(set(tf.next_statuses(T.WARRANTY, S.DISPATCHED)), {S.DELIVERED})


class TestStatusForWarrantyCheck(unittest.TestCase):
    def test_material_receipt_decision(self):
        self.assertEqual(tf.after_material_receipt(is_in_warranty=True, wants_goodwill=False), S.UNDER_INSPECTION)
        self.assertEqual(tf.after_material_receipt(is_in_warranty=False, wants_goodwill=True), S.GOODWILL_PENDING)
        self.assertEqual(tf.after_material_receipt(is_in_warranty=False, wants_goodwill=False), S.REJECTED)


class TestNewTickets(unittest.TestCase):
    """B2: a new ticket enters the flow at the start, never part-way through."""

    def test_new_ticket_may_start_as_draft_or_open(self):
        tf.assert_transition(T.WARRANTY, None, S.DRAFT)
        tf.assert_transition(T.SERVICE, None, S.OPEN)

    def test_new_ticket_cannot_start_mid_flow(self):
        for stage in (S.CLOSED, S.UNDER_INSPECTION, S.VISIT_SCHEDULED):
            with self.assertRaises(tf.InvalidTransition):
                tf.assert_transition(T.WARRANTY, None, stage)


class TestWarrantyGate(unittest.TestCase):
    """B1: inspection is only reached by a claim in warranty, or with goodwill approved."""

    def test_in_warranty_claim_goes_to_inspection(self):
        tf.check_warranty_gate(S.MATERIAL_RECEIVED, S.UNDER_INSPECTION, in_warranty=True, may_approve_goodwill=False)

    def test_out_of_warranty_claim_cannot_skip_goodwill(self):
        with self.assertRaises(tf.InvalidTransition):
            tf.check_warranty_gate(S.MATERIAL_RECEIVED, S.UNDER_INSPECTION, in_warranty=False, may_approve_goodwill=True)

    def test_only_an_approver_can_release_goodwill(self):
        with self.assertRaises(tf.InvalidTransition):
            tf.check_warranty_gate(S.GOODWILL_PENDING, S.UNDER_INSPECTION, in_warranty=False, may_approve_goodwill=False)
        tf.check_warranty_gate(S.GOODWILL_PENDING, S.UNDER_INSPECTION, in_warranty=False, may_approve_goodwill=True)

    def test_other_moves_are_not_affected(self):
        tf.check_warranty_gate(S.MATERIAL_RECEIVED, S.REJECTED, in_warranty=False, may_approve_goodwill=False)
        tf.check_warranty_gate(S.OPEN, S.MATERIAL_RECEIVED, in_warranty=False, may_approve_goodwill=False)


class TestPartDrivenStages(unittest.TestCase):
    """Multi-part claims: every stage the parts can lead to is a legal move, and agents
    cannot push the document-driven stages by hand."""

    def test_every_stage_the_parts_can_produce_is_reachable(self):
        from itertools import product

        from sas_forcex_fleeto.forcex_fleeto.services import claim_parts as cp
        from sas_forcex_fleeto.forcex_fleeto.services.constants import PartState as P

        states = list(P)
        stages = {cp.ticket_stage(list(combo)) for n in (1, 2) for combo in product(states, repeat=n)}
        for old in (S.GOODWILL_PENDING, S.UNDER_INSPECTION, S.AT_SUPPLIER):
            for new in stages - {old, S.GOODWILL_PENDING}:
                if old == S.AT_SUPPLIER and new == S.UNDER_INSPECTION:
                    continue  # a part never goes back to inspection once at the supplier
                tf.assert_transition(T.WARRANTY, old, new)

    def test_document_driven_stages_offer_no_manual_buttons(self):
        for stage in (S.MATERIAL_RECEIVED, S.GOODWILL_PENDING, S.UNDER_INSPECTION, S.AT_SUPPLIER):
            self.assertEqual(tf.manual_next_statuses(T.WARRANTY, stage), [])
        self.assertEqual(tf.manual_next_statuses(T.WARRANTY, S.READY_TO_DISPATCH), [S.DISPATCHED])
        self.assertEqual(tf.manual_next_statuses(T.SERVICE, S.REPLIED), tf.next_statuses(T.SERVICE, S.REPLIED))


if __name__ == "__main__":
    unittest.main()


class TestHelpdeskStatusFollowsStage(unittest.TestCase):
    """Helpdesk's status dropdown shows the service steps (client list, 9 Dec) and never disagrees with the stage."""

    def test_each_service_step_has_its_own_status(self):
        cases = {
            S.DRAFT: "Open", S.OPEN: "Open",
            S.REPLIED: "Replied",
            S.ASSIGNED_TECH_CO: "Assigned to Tech Coordinator", S.TECH_CO_REPLIED: "Assigned to Tech Coordinator",
            S.VISIT_SCHEDULED: "Visit Scheduled",
            S.VISITED: "Visited", S.JOB_EXPENSE: "Visited",
            S.RESOLVED: "Resolved", S.FEEDBACK_PENDING: "Resolved",
            S.CLOSED: "Closed", S.REJECTED: "Closed",
        }
        for stage, status in cases.items():
            self.assertEqual(tf.helpdesk_status(stage), status, stage)

    def test_warranty_steps_in_progress_stay_open(self):
        for stage in (S.MATERIAL_RECEIVED, S.UNDER_INSPECTION, S.AT_SUPPLIER, S.DISPATCHED, S.CREDIT_NOTE_PENDING):
            self.assertEqual(tf.helpdesk_status(stage), "Open", stage)

    def test_every_stage_maps_to_a_configured_status(self):
        from sas_forcex_fleeto.forcex_fleeto import install

        configured = {s[0] for s in install.HELPDESK_STATUSES}
        for stage in S.values():
            self.assertIn(tf.helpdesk_status(stage), configured, stage)
