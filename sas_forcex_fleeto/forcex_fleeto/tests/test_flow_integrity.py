"""Whole-flow checks on the stage map (services/ticket_flow.TRANSITIONS).

test_ticket_flow.py checks single moves. These check the map as a whole, so a typo
or a forgotten stage in TRANSITIONS fails here instead of stranding a real ticket:
  * every stage can be reached from Draft
  * every live stage can still reach Closed or Rejected (no dead ends)
  * terminal stages have no way out; every target stage is itself on the map
  * the lanes do not borrow each other's stages
  * buttons never offer a move the rules would refuse
"""

import unittest

from sas_forcex_fleeto.forcex_fleeto.services import ticket_flow as tf
from sas_forcex_fleeto.forcex_fleeto.services.constants import Status as S
from sas_forcex_fleeto.forcex_fleeto.services.constants import TicketType as T

LANES = (T.SERVICE, T.WARRANTY)
SERVICE_ONLY = {S.REPLIED, S.ASSIGNED_TECH_CO, S.TECH_CO_REPLIED, S.VISIT_SCHEDULED, S.VISITED,
                S.JOB_EXPENSE, S.RESOLVED}
WARRANTY_ONLY = {S.MATERIAL_RECEIVED, S.GOODWILL_PENDING, S.UNDER_INSPECTION, S.AT_SUPPLIER,
                 S.RECEIVED_FROM_SUPPLIER, S.READY_TO_DISPATCH, S.DISPATCHED, S.DELIVERED,
                 S.CREDIT_NOTE_PENDING}


def reachable(lane: dict, start: str) -> set[str]:
    """Every stage you can get to from `start` (start included)."""
    seen, todo = set(), [start]
    while todo:
        stage = todo.pop()
        if stage not in seen:
            seen.add(stage)
            todo.extend(lane.get(stage, ()))
    return seen


class TestFlowIntegrity(unittest.TestCase):
    def test_every_stage_reachable_from_draft(self):
        for t in LANES:
            lane = tf.TRANSITIONS[t]
            self.assertEqual(set(lane) - reachable(lane, S.DRAFT), set(), t)

    def test_no_dead_ends(self):
        for t in LANES:
            lane = tf.TRANSITIONS[t]
            for stage in set(lane) - tf.TERMINAL:
                self.assertTrue(reachable(lane, stage) & tf.TERMINAL, f"{t}: '{stage}' can never finish")

    def test_every_service_and_warranty_ticket_can_close(self):
        for t in LANES:
            self.assertIn(S.CLOSED, reachable(tf.TRANSITIONS[t], S.DRAFT), t)

    def test_terminal_stages_have_no_exit(self):
        for t in LANES:
            for stage in tf.TERMINAL:
                self.assertEqual(tf.next_statuses(t, stage), [], f"{t}: {stage}")

    def test_every_target_is_a_known_stage(self):
        for t in LANES:
            lane = tf.TRANSITIONS[t]
            targets = set().union(*lane.values())
            self.assertEqual(targets - set(lane), set(), t)

    def test_lanes_do_not_borrow_stages(self):
        self.assertEqual(set(tf.TRANSITIONS[T.SERVICE]) & WARRANTY_ONLY, set())
        self.assertEqual(set(tf.TRANSITIONS[T.WARRANTY]) & SERVICE_ONLY, set())

    def test_buttons_only_offer_allowed_moves(self):
        for t in LANES:
            for stage in tf.TRANSITIONS[t]:
                for nxt in tf.manual_next_statuses(t, stage):
                    tf.assert_transition(t, stage, nxt)  # raises if a button would be refused

    def test_document_driven_stages_are_warranty_stages(self):
        self.assertLessEqual(tf.DOCUMENT_DRIVEN, set(tf.TRANSITIONS[T.WARRANTY]))

    def test_unknown_ticket_type_is_refused(self):
        with self.assertRaises(tf.InvalidTransition):
            tf.assert_transition("Sales", S.DRAFT, S.OPEN)
        self.assertEqual(tf.next_statuses("Sales", S.DRAFT), [])


if __name__ == "__main__":
    unittest.main()
