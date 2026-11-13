"""Multi-part claims: each claimed part has its own state; the ticket's stage follows from all of them."""

import unittest

from sas_forcex_fleeto.forcex_fleeto.services import claim_parts as cp
from sas_forcex_fleeto.forcex_fleeto.services.constants import PartState as P
from sas_forcex_fleeto.forcex_fleeto.services.constants import SettlementAction as A
from sas_forcex_fleeto.forcex_fleeto.services.constants import Status as S


class TestReceipt(unittest.TestCase):
    """Material Received decides each part on its own."""

    def test_in_warranty_part_is_inspected(self):
        self.assertEqual(cp.on_receipt(in_warranty=True, wants_goodwill=False), P.TO_INSPECT)
        self.assertEqual(cp.on_receipt(in_warranty=True, wants_goodwill=True), P.TO_INSPECT)

    def test_expired_part_waits_for_goodwill_or_is_rejected(self):
        self.assertEqual(cp.on_receipt(in_warranty=False, wants_goodwill=True), P.GOODWILL)
        self.assertEqual(cp.on_receipt(in_warranty=False, wants_goodwill=False), P.REJECTED)


class TestGoodwill(unittest.TestCase):
    def test_approved_part_is_inspected_refused_part_is_rejected(self):
        self.assertEqual(cp.on_goodwill(P.GOODWILL, approve=True), P.TO_INSPECT)
        self.assertEqual(cp.on_goodwill(P.GOODWILL, approve=False), P.REJECTED)

    def test_only_a_part_waiting_for_goodwill_can_be_decided(self):
        with self.assertRaises(cp.PartRuleError):
            cp.on_goodwill(P.TO_INSPECT, approve=True)


class TestInspectionAndSupplier(unittest.TestCase):
    def test_each_settlement_sets_the_part_state(self):
        self.assertEqual(cp.on_inspection(A.SAME_RETURN), P.TO_RETURN)
        self.assertEqual(cp.on_inspection(A.REPAIR_RETURN), P.TO_RETURN)
        self.assertEqual(cp.on_inspection(A.REPLACE), P.TO_RETURN)
        self.assertEqual(cp.on_inspection(A.CREDIT_NOTE), P.CREDITED)
        self.assertEqual(cp.on_inspection(A.REJECT), P.REJECTED)
        # The part waits for the RMA to be sent before it counts as "at supplier".
        self.assertEqual(cp.on_inspection(A.SUPPLIER_RMA), P.TO_SUPPLIER)

    def test_supplier_rma_status_moves_the_part(self):
        self.assertEqual(cp.on_rma("Sent to Supplier"), P.AT_SUPPLIER)
        self.assertEqual(cp.on_rma("Supplier Acknowledged"), P.AT_SUPPLIER)
        self.assertEqual(cp.on_rma("Repaired Pack Returned"), P.FROM_SUPPLIER)
        self.assertEqual(cp.on_rma("Supplier Credited"), P.CREDITED)
        self.assertIsNone(cp.on_rma("Draft"))  # no change yet


class TestTicketStage(unittest.TestCase):
    """The ticket waits for its slowest part, then goes where the parts lead."""

    def stage(self, *states):
        return cp.ticket_stage(list(states))

    def test_any_goodwill_decision_open_holds_the_ticket(self):
        self.assertEqual(self.stage(P.TO_INSPECT, P.GOODWILL), S.GOODWILL_PENDING)

    def test_any_part_still_to_inspect_keeps_it_under_inspection(self):
        self.assertEqual(self.stage(P.CREDITED, P.TO_INSPECT), S.UNDER_INSPECTION)
        self.assertEqual(self.stage(P.TO_SUPPLIER, P.TO_RETURN), S.UNDER_INSPECTION)

    def test_supplier_parts_come_before_dispatch(self):
        self.assertEqual(self.stage(P.AT_SUPPLIER, P.TO_RETURN), S.AT_SUPPLIER)
        self.assertEqual(self.stage(P.FROM_SUPPLIER, P.CREDITED), S.RECEIVED_FROM_SUPPLIER)

    def test_anything_to_send_back_means_ready_to_dispatch(self):
        self.assertEqual(self.stage(P.TO_RETURN, P.CREDITED, P.REJECTED), S.READY_TO_DISPATCH)

    def test_only_credit_notes_left(self):
        self.assertEqual(self.stage(P.CREDITED, P.REJECTED), S.CREDIT_NOTE_PENDING)

    def test_every_part_rejected_rejects_the_claim(self):
        self.assertEqual(self.stage(P.REJECTED, P.REJECTED), S.REJECTED)

    def test_a_claim_needs_at_least_one_part(self):
        with self.assertRaises(cp.PartRuleError):
            self.stage()


class TestSummary(unittest.TestCase):
    def test_one_line_summary_for_the_helpdesk_screen(self):
        parts = [("Lead-Acid Battery", "BAT-01", "Active", P.TO_INSPECT),
                 ("Lead Charger", "CHG-01", "Expired", P.GOODWILL)]
        self.assertEqual(cp.summary(parts),
                         "2 parts: Lead-Acid Battery BAT-01 (Active, To Inspect); "
                         "Lead Charger CHG-01 (Expired, Goodwill Pending)")
        self.assertEqual(cp.summary([]), "")


class TestLegacyTickets(unittest.TestCase):
    """Existing one-part tickets become one row; the row's state follows the ticket's stage."""

    def test_stage_maps_to_part_state(self):
        cases = {
            S.DRAFT: P.NEW, S.OPEN: P.NEW, S.MATERIAL_RECEIVED: P.NEW,
            S.GOODWILL_PENDING: P.GOODWILL, S.UNDER_INSPECTION: P.TO_INSPECT,
            S.AT_SUPPLIER: P.AT_SUPPLIER, S.RECEIVED_FROM_SUPPLIER: P.FROM_SUPPLIER,
            S.READY_TO_DISPATCH: P.TO_RETURN, S.DISPATCHED: P.TO_RETURN, S.DELIVERED: P.TO_RETURN,
            S.CREDIT_NOTE_PENDING: P.CREDITED, S.REJECTED: P.REJECTED,
        }
        for stage, state in cases.items():
            self.assertEqual(cp.legacy_state(stage, has_credit_note=False, has_rma=False), state, stage)

    def test_inspected_part_waiting_for_its_rma(self):
        self.assertEqual(cp.legacy_state(S.UNDER_INSPECTION, has_credit_note=False, has_rma=True), P.TO_SUPPLIER)

    def test_finished_tickets_keep_how_they_were_settled(self):
        for stage in (S.FEEDBACK_PENDING, S.CLOSED):
            self.assertEqual(cp.legacy_state(stage, has_credit_note=True, has_rma=False), P.CREDITED)
            self.assertEqual(cp.legacy_state(stage, has_credit_note=False, has_rma=False), P.TO_RETURN)


if __name__ == "__main__":
    unittest.main()
