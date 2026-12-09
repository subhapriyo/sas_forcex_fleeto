"""Horizontal stepper on the ticket: which steps are done, skipped, current or still to come."""

import datetime as dt
import unittest

from sas_forcex_fleeto.forcex_fleeto.services import stepper
from sas_forcex_fleeto.forcex_fleeto.services.constants import Status as S
from sas_forcex_fleeto.forcex_fleeto.services.constants import TicketType as T

AT = dt.datetime(2026, 12, 8, 10, 0)
BEFORE = dt.datetime(2026, 12, 8, 9, 0)
CREATED = stepper.Move(stepper.CREATED, "Agent", BEFORE)


def log(*stages):
    return [stepper.Move(s, "Demo CRM", AT) for s in stages]


def states(steps):
    return [(s.stage, s.state) for s in steps]


class TestServiceSteps(unittest.TestCase):
    def test_new_ticket_starts_at_created_with_the_whole_road_ahead(self):
        steps = stepper.steps(T.SERVICE, S.DRAFT, log(S.DRAFT), created=CREATED)
        self.assertEqual(steps[0].stage, stepper.CREATED)
        self.assertEqual(steps[0].state, stepper.CURRENT)
        self.assertNotIn(S.DRAFT, [s.stage for s in steps])   # Created stands in for Draft
        self.assertEqual(steps[-1].stage, S.CLOSED)
        self.assertTrue(all(s.state == stepper.TODO for s in steps[1:]))

    def test_created_step_carries_who_and_when(self):
        first = stepper.steps(T.SERVICE, S.OPEN, log(S.OPEN), created=CREATED)[0]
        self.assertEqual((first.stage, first.state, first.by, first.at), (stepper.CREATED, stepper.DONE, "Agent", BEFORE))

    def test_done_steps_carry_who_and_when(self):
        steps = stepper.steps(T.SERVICE, S.REPLIED, log(S.DRAFT, S.OPEN, S.REPLIED))
        opened = next(s for s in steps if s.stage == S.OPEN)
        self.assertEqual((opened.state, opened.by, opened.at), (stepper.DONE, "Demo CRM", AT))
        self.assertEqual(next(s for s in steps if s.stage == S.REPLIED).state, stepper.CURRENT)

    def test_case_ii_resolved_without_a_visit_is_one_step(self):
        steps = stepper.steps(T.SERVICE, S.RESOLVED,
                              log(S.OPEN, S.REPLIED, S.ASSIGNED_TECH_CO, S.TECH_CO_REPLIED, S.RESOLVED))
        names = [s.stage for s in steps]
        self.assertNotIn(S.VISIT_SCHEDULED, names)
        self.assertNotIn(S.JOB_EXPENSE, names)
        no_visit = steps[names.index(S.TECH_CO_REPLIED) + 1]
        self.assertEqual((no_visit.stage, no_visit.state, no_visit.by, no_visit.at),
                         (stepper.NO_VISIT, stepper.DONE, "Demo CRM", AT))
        self.assertEqual(steps[names.index(stepper.NO_VISIT) + 1].stage, S.RESOLVED)
        self.assertEqual(dict(states(steps))[S.RESOLVED], stepper.CURRENT)

    def test_waiting_at_tech_co_replied_still_shows_the_visit_ahead(self):
        got = dict(states(stepper.steps(T.SERVICE, S.TECH_CO_REPLIED,
                                        log(S.OPEN, S.REPLIED, S.ASSIGNED_TECH_CO, S.TECH_CO_REPLIED))))
        self.assertEqual(got[S.VISIT_SCHEDULED], stepper.TODO)
        self.assertNotIn(stepper.NO_VISIT, got)

    def test_case_iii_each_visit_keeps_its_own_who_and_when(self):
        first, second = dt.datetime(2026, 12, 1, 9), dt.datetime(2026, 12, 3, 9)
        moves = [
            *log(S.OPEN, S.REPLIED, S.ASSIGNED_TECH_CO, S.TECH_CO_REPLIED),
            stepper.Move(S.VISIT_SCHEDULED, "Coordinator", first), stepper.Move(S.VISITED, "Tech", first),
            stepper.Move(S.JOB_EXPENSE, "Tech", first),
            stepper.Move(S.VISIT_SCHEDULED, "Coordinator", second), stepper.Move(S.VISITED, "Tech", second)]
        steps = stepper.steps(T.SERVICE, S.VISITED, moves)
        visits = [s for s in steps if s.stage == S.VISIT_SCHEDULED]
        self.assertEqual([(v.label, v.at) for v in visits], [("Visit Scheduled", first), ("Visit Scheduled (2)", second)])
        names = [s.label for s in steps]
        self.assertLess(names.index("Visited"), names.index("Visit Scheduled (2)"))
        self.assertEqual(next(s for s in steps if s.label == "Visited (2)").state, stepper.CURRENT)

    def test_client_step_names_from_sheet_f(self):
        # Client's list, 9 Dec: Created, Open, First Response, Tech Co Assign, First Response (Tech Co),
        # Visit Scheduled, Visited, Resolved, Feedback, Close. No Job Expense step.
        steps = stepper.steps(T.SERVICE, S.DRAFT, log(S.DRAFT))
        self.assertEqual([s.label for s in steps], [
            "Created", "Open", "First Response", "Tech Co Assign", "First Response (Tech Co)",
            "Visit Scheduled", "Visited", "Resolved", "Feedback", "Close"])

    def test_case_ii_step_reads_resolve_without_visit(self):
        steps = stepper.steps(T.SERVICE, S.RESOLVED,
                              log(S.OPEN, S.REPLIED, S.ASSIGNED_TECH_CO, S.TECH_CO_REPLIED, S.RESOLVED))
        self.assertIn("Resolve without visit", [s.label for s in steps])

    def test_waiting_on_the_expense_shows_under_visited(self):
        moves = log(S.OPEN, S.REPLIED, S.ASSIGNED_TECH_CO, S.TECH_CO_REPLIED, S.VISIT_SCHEDULED, S.VISITED, S.JOB_EXPENSE)
        steps = stepper.steps(T.SERVICE, S.JOB_EXPENSE, moves)
        self.assertNotIn(S.JOB_EXPENSE, [s.stage for s in steps])
        visited = next(s for s in steps if s.stage == S.VISITED)
        self.assertEqual(visited.state, stepper.CURRENT)
        self.assertEqual(visited.at, AT)   # keeps the visit's own who and when

    def test_unhappy_customer_goes_back_to_the_tech_co(self):
        moves = log(S.OPEN, S.REPLIED, S.ASSIGNED_TECH_CO, S.TECH_CO_REPLIED, S.RESOLVED, S.FEEDBACK_PENDING,
                    S.ASSIGNED_TECH_CO)
        got = dict(states(stepper.steps(T.SERVICE, S.ASSIGNED_TECH_CO, moves)))
        self.assertEqual(got[S.ASSIGNED_TECH_CO], stepper.CURRENT)
        self.assertEqual(got[S.RESOLVED], stepper.TODO)
        self.assertEqual(got[S.VISIT_SCHEDULED], stepper.TODO)   # no visit yet: the road ahead still has one

    def test_older_ticket_with_missing_history_shows_steps_done_not_skipped(self):
        # Tickets moved before the stage log was kept have only their last move on record.
        steps = stepper.steps(T.SERVICE, S.CLOSED, log(S.CLOSED), visits_on_record=1)
        names = [s.stage for s in steps]
        self.assertNotIn(stepper.NO_VISIT, names)          # it had a booking: a visit, not case II
        self.assertTrue(all(s.state == stepper.DONE for s in steps), states(steps))
        replied = steps[names.index(S.REPLIED)]
        self.assertEqual((replied.by, replied.at), ("", None))   # done, but who and when are unknown

    def test_visits_from_bookings_count_finished_ones_and_one_upcoming(self):
        self.assertEqual(stepper.visits_from_bookings([]), 0)
        self.assertEqual(stepper.visits_from_bookings(["Assigned", "Assigned"]), 1)   # rebooked, still one visit
        self.assertEqual(stepper.visits_from_bookings(["Done", "Assigned"]), 2)       # case III
        self.assertEqual(stepper.visits_from_bookings(["Done", "Cancelled", "Blocked"]), 1)

    def test_older_ticket_without_a_booking_was_resolved_without_visit(self):
        names = [s.stage for s in stepper.steps(T.SERVICE, S.CLOSED, log(S.CLOSED))]
        self.assertIn(stepper.NO_VISIT, names)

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
        self.assertEqual(stepper.label(S.ASSIGNED_TECH_CO), "Tech Co Assign")
        self.assertEqual(stepper.label(S.OPEN), "Open")
