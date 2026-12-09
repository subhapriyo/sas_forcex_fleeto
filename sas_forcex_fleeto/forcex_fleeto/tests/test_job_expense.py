"""Annex 2 (Job Expense) and the stage log: the pure parts, no site needed."""

import unittest
from datetime import datetime

from sas_forcex_fleeto.forcex_fleeto.services import expenses as ex
from sas_forcex_fleeto.forcex_fleeto.services.constants import Status as S


class TestExpenseTotals(unittest.TestCase):
    def test_sums_km_travel_and_food(self):
        rows = [{"km": 12, "travel_exp": 150, "food_bev": 60}, {"km": 8.5, "travel_exp": 100, "food_bev": 0}]
        self.assertEqual(ex.totals(rows), {"total_km": 20.5, "total_travel": 250, "total_food": 60, "grand_total": 310})

    def test_blank_cells_count_as_zero(self):
        self.assertEqual(ex.totals([{"km": None, "travel_exp": "", "food_bev": 40}])["grand_total"], 40)

    def test_no_rows(self):
        self.assertEqual(ex.totals([])["grand_total"], 0)

    def test_negative_amounts_are_refused(self):
        with self.assertRaises(ValueError):
            ex.totals([{"km": 5, "travel_exp": -10, "food_bev": 0}])


class TestApprovalStates(unittest.TestCase):
    """The workflow, as data: who acts at each state and where it goes."""

    def test_order_is_service_head_then_crm(self):
        steps = [(t["state"], t["action"], t["next_state"]) for t in ex.WORKFLOW_TRANSITIONS if t["action"] == "Approve"]
        self.assertEqual(steps, [(ex.PENDING_SH, "Approve", ex.PENDING_CRM), (ex.PENDING_CRM, "Approve", ex.APPROVED)])

    def test_each_approver_role(self):
        role = {t["state"]: t["allowed"] for t in ex.WORKFLOW_TRANSITIONS if t["action"] == "Approve"}
        self.assertEqual(role, {ex.PENDING_SH: "FX Warranty Service Head", ex.PENDING_CRM: "FX CRM"})

    def test_rejected_goes_back_to_the_engineer(self):
        back = {(t["state"], t["next_state"]) for t in ex.WORKFLOW_TRANSITIONS if t["action"] == "Reject"}
        self.assertEqual(back, {(ex.PENDING_SH, ex.DRAFT), (ex.PENDING_CRM, ex.DRAFT)})

    def test_only_approved_is_submitted(self):
        docstatus = {s["state"]: s["doc_status"] for s in ex.WORKFLOW_STATES}
        self.assertEqual(docstatus, {ex.DRAFT: "0", ex.PENDING_SH: "0", ex.PENDING_CRM: "0", ex.APPROVED: "1"})

    def test_sending_for_approval_opens_job_expense(self):
        self.assertTrue(ex.opens_job_expense(ex.DRAFT, ex.PENDING_SH))
        self.assertFalse(ex.opens_job_expense(ex.PENDING_SH, ex.PENDING_CRM))


class TestStageLog(unittest.TestCase):
    def test_entry_reads_like_a_sentence(self):
        at = datetime(2026, 12, 8, 10, 42)
        row = ex.stage_log_entry(S.OPEN, S.REPLIED, "Priya Das", at)
        self.assertEqual(row["from_stage"], S.OPEN)
        self.assertEqual(row["to_stage"], S.REPLIED)
        self.assertEqual(row["note"], "Stage: Open → Replied, by Priya Das at Tue, Dec 8, 2026 10:42 AM")

    def test_new_ticket_has_no_from(self):
        row = ex.stage_log_entry(None, S.DRAFT, "Care Desk", datetime(2026, 12, 8, 9, 0))
        self.assertEqual(row["note"], "Stage: Draft, by Care Desk at Tue, Dec 8, 2026 9:00 AM")

    def test_old_notes_are_rewritten_in_the_new_style(self):
        # Both earlier styles: 24-hour (before 9 Dec) and dd-mm-yyyy 12-hour (9 Dec afternoon).
        self.assertEqual(ex.restamp_note("<p>Stage: Draft → Open, by Care Desk at 08-12-2026 20:03</p>"),
                         "<p>Stage: Draft → Open, by Care Desk at Tue, Dec 8, 2026 8:03 PM</p>")
        self.assertEqual(ex.restamp_note("Stage: Draft, by A at 08-12-2026 09:00 AM"),
                         "Stage: Draft, by A at Tue, Dec 8, 2026 9:00 AM")
        self.assertEqual(ex.restamp_note("Stage: Draft, by A at 08-12-2026 00:15"),
                         "Stage: Draft, by A at Tue, Dec 8, 2026 12:15 AM")

    def test_new_style_notes_and_other_text_are_left_alone(self):
        for text in ("Stage: Draft, by A at Tue, Dec 8, 2026 9:00 AM", "Meeting at 20:03", ""):
            self.assertEqual(ex.restamp_note(text), text)


class TestDemoLoginCanRunTheWholeFlow(unittest.TestCase):
    """video.demo runs the demo alone, so it needs every role the expense approval asks for."""

    def test_all_roles_login_can_send_and_approve(self):
        from sas_forcex_fleeto.forcex_fleeto import demo_users

        all_roles = dict((u[0], u[2]) for u in demo_users.USERS)["video.demo@fleeto.local"]
        for role in (ex.ENGINEER_ROLE, ex.SERVICE_HEAD_ROLE, ex.CRM_ROLE):
            self.assertIn(role, all_roles)

