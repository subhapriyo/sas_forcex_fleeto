"""Horizontal stepper on the ticket: which steps are done, skipped, current or still to come."""

import datetime as dt
import unittest

from sas_forcex_fleeto.forcex_fleeto.services import stepper
from sas_forcex_fleeto.forcex_fleeto.services.constants import Status as S
from sas_forcex_fleeto.forcex_fleeto.services.constants import TicketType as T

AT = dt.datetime(2026, 12, 8, 10, 0)


def log(*stages):
    return [stepper.Move(s, "Demo CRM", AT) for s in stages]


def states(steps):
    return [(s.stage, s.state) for s in steps]


class TestServiceSteps(unittest.TestCase):
    def test_new_ticket_starts_at_draft_with_the_whole_road_ahead(self):
        steps = stepper.steps(T.SERVICE, S.DRAFT, log(S.DRAFT))
        self.assertEqual(steps[0].stage, S.DRAFT)
        self.assertEqual(steps[0].state, stepper.CURRENT)
        self.assertEqual(steps[-1].stage, S.CLOSED)
        self.assertTrue(all(s.state == stepper.TODO for s in steps[1:]))

    def test_done_steps_carry_who_and_when(self):
        steps = stepper.steps(T.SERVICE, S.REPLIED, log(S.DRAFT, S.OPEN, S.REPLIED))
        opened = next(s for s in steps if s.stage == S.OPEN)
        self.assertEqual((opened.state, opened.by, opened.at), (stepper.DONE, "Demo CRM", AT))
        self.assertEqual(next(s for s in steps if s.stage == S.REPLIED).state, stepper.CURRENT)

    def test_resolved_without_a_visit_marks_the_visit_steps_skipped(self):
        steps = stepper.steps(T.SERVICE, S.RESOLVED,
                              log(S.OPEN, S.REPLIED, S.ASSIGNED_TECH_CO, S.TECH_CO_REPLIED, S.RESOLVED))
        got = dict(states(steps))
        self.assertEqual(got[S.VISIT_SCHEDULED], stepper.SKIPPED)
        self.assertEqual(got[S.JOB_EXPENSE], stepper.SKIPPED)
        self.assertEqual(got[S.RESOLVED], stepper.CURRENT)

    def test_closed_ticket_is_all_done(self):
        steps = stepper.steps(T.SERVICE, S.CLOSED, log(S.OPEN, S.CLOSED))
        self.assertEqual(steps[-1].state, stepper.DONE)

    def test_rejected_claim_ends_the_road_there(self):
        steps = stepper.steps(T.SERVICE, S.REJECTED, log(S.OPEN, S.REJECTED))
        self.assertEqual(states(steps)[-1], (S.REJECTED, stepper.REJECTED))
        self.assertNotIn(S.CLOSED, [s.stage for s in steps])


class TestWarrantySteps(unittest.TestCase):
    def test_a_branch_stage_is_shown_where_the_claim_is(self):
        steps = stepper.steps(T.WARRANTY, S.GOODWILL_PENDING, log(S.OPEN, S.MATERIAL_RECEIVED, S.GOODWILL_PENDING))
        names = [s.stage for s in steps]
        self.assertEqual(names.index(S.GOODWILL_PENDING), names.index(S.MATERIAL_RECEIVED) + 1)
        self.assertEqual(steps[names.index(S.GOODWILL_PENDING)].state, stepper.CURRENT)

    def test_unknown_ticket_type_has_no_steps(self):
        self.assertEqual(stepper.steps("Unspecified", S.OPEN, []), [])


class TestLabels(unittest.TestCase):
    def test_long_stage_names_get_short_labels(self):
        self.assertEqual(stepper.label(S.ASSIGNED_TECH_CO), "Tech Coordinator")
        self.assertEqual(stepper.label(S.OPEN), "Open")
