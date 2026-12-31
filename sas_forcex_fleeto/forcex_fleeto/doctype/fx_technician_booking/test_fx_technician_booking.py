"""Integration: calendar conflict prevention on a real database."""

import unittest

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, nowdate

# Frappe auto-builds _Test records for every DocType this one links to and COMMITS
# them before the tests start (frappe/tests/classes/integration_test_case.py). On a
# dev site that clashes with real masters (e.g. Fiscal Year), so we opt out and
# create only the few records each test needs.
IGNORE_TEST_RECORD_DEPENDENCIES = ["Employee", "HD Ticket"]

def day() -> str:
    """Tomorrow: bookings can no longer start in the past, and these tests are about overlaps, not dates."""
    return add_days(nowdate(), 1)


def site_company() -> str | None:
    """Employees need a Company. A fresh site may not have one yet."""
    return frappe.db.get_single_value("Global Defaults", "default_company") or next(
        iter(frappe.get_all("Company", pluck="name", limit=1)), None)


def technician(name="FX Test Tech"):
    emp = frappe.db.get_value("Employee", {"employee_name": name})
    if emp:
        return emp
    company = site_company()
    return frappe.get_doc({"doctype": "Employee", "first_name": name, "gender": "Male", "date_of_birth": "1990-01-01",
                           "date_of_joining": "2020-01-01", "company": company, "status": "Active"}).insert().name


def book(tech, start, end, status="Assigned"):
    return frappe.get_doc({"doctype": "FX Technician Booking", "technician": tech, "booking_date": day(),
                           "from_time": start, "to_time": end, "status": status, "notify": 0})


class TestBooking(IntegrationTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Site set-up gap, not a code bug: say so clearly instead of crashing.
        if not site_company():
            raise unittest.SkipTest("No Company on this site; create one (setup wizard) to run booking tests")

    # Frappe rolls back per test CLASS, not per test -> start each test clean.
    def setUp(self):
        frappe.db.delete("FX Technician Booking", {"technician": technician(), "booking_date": day()})

    def test_double_booking_rejected(self):
        tech = technician()
        book(tech, "09:00:00", "11:00:00").insert()
        with self.assertRaises(frappe.ValidationError):
            book(tech, "10:00:00", "12:00:00").insert()

    def test_adjacent_slot_allowed(self):
        tech = technician()
        book(tech, "09:00:00", "11:00:00").insert()
        book(tech, "11:00:00", "13:00:00").insert()

    def test_cancelled_booking_frees_slot(self):
        tech = technician()
        b = book(tech, "14:30:00", "16:30:00").insert()
        b.status = "Cancelled"
        b.save()
        book(tech, "14:30:00", "16:30:00").insert()

    def test_serial_no_is_padded_and_counts_up(self):
        tech = technician()
        first = book(tech, "09:00:00", "10:00:00").insert()
        second = book(tech, "10:00:00", "11:00:00").insert()
        self.assertRegex(first.serial_no, r"^\d{4,}$")
        self.assertEqual(int(second.serial_no), int(first.serial_no) + 1)

    def test_booking_title_is_the_list_title(self):
        """Superseded by the Booking dropdown redesign (client ask, 18-Dec-2026): the list's own
        title is now the same Ticket No + Ticket Name line shown in Link-field dropdowns, not the
        bare running number -- Booking No stays visible as its own column alongside it."""
        self.assertEqual(frappe.get_meta("FX Technician Booking").title_field, "booking_title")

    def test_ticket_no_follows_the_ticket(self):
        ticket = frappe.db.get_value("HD Ticket", {}, "name")
        if not ticket:
            self.skipTest("No HD Ticket on this site")
        b = book(technician(), "12:00:00", "13:00:00", status="Blocked")
        b.ticket = ticket
        b.insert()
        self.assertEqual(b.ticket_no, ticket)

    # ---- P1 (audit, 15-Dec-2026): a booking may only be made against a service ticket
    # waiting for a visit; a warranty claim or a ticket not yet ready must be refused. ----

    def test_warranty_ticket_cannot_be_booked(self):
        t = frappe.get_doc({"doctype": "HD Ticket", "subject": "Warranty claim", "ticket_type": "Warranty",
                            "raised_by": "warranty.test@example.com", "description": "test"}).insert(ignore_permissions=True)
        with self.assertRaises(frappe.ValidationError):
            book(technician(), "09:00:00", "10:00:00", status="Assigned").update({"ticket": t.name}).insert()

    def test_service_ticket_not_yet_tech_co_replied_cannot_be_booked(self):
        t = frappe.get_doc({"doctype": "HD Ticket", "subject": "Fresh ticket", "ticket_type": "Service",
                            "raised_by": "fresh.test@example.com", "description": "test"}).insert(ignore_permissions=True)
        self.assertEqual(t.fx_stage, "Draft")  # still at the start of the flow
        with self.assertRaises(frappe.ValidationError):
            book(technician(), "09:00:00", "10:00:00", status="Assigned").update({"ticket": t.name}).insert()

    def to_tech_co_replied(self, t):
        """Walk a fresh Service ticket through the real stages to Tech Co Replied — the same
        sequence a Care Desk agent and a Tech Coordinator would click through."""
        from sas_forcex_fleeto.forcex_fleeto.integrations import helpdesk
        for s in ("Open", "Replied", "Assigned to Tech Coordinator", "Tech Co Replied"):
            helpdesk.set_stage(t, s)

    def test_booking_on_ready_service_ticket_is_accepted(self):
        t = frappe.get_doc({"doctype": "HD Ticket", "subject": "Ready ticket", "ticket_type": "Service",
                            "raised_by": "ready.test@example.com", "description": "test"}).insert(ignore_permissions=True)
        self.to_tech_co_replied(t.name)
        book(technician(), "09:00:00", "10:00:00", status="Assigned").update({"ticket": t.name}).insert()

    def test_rebooking_after_cancel_is_accepted_even_though_the_ticket_stayed_at_visit_scheduled(self):
        t = frappe.get_doc({"doctype": "HD Ticket", "subject": "Rebook ticket", "ticket_type": "Service",
                            "raised_by": "rebook.test@example.com", "description": "test"}).insert(ignore_permissions=True)
        self.to_tech_co_replied(t.name)
        tech = technician()
        first = book(tech, "09:00:00", "10:00:00", status="Assigned").update({"ticket": t.name}).insert()
        self.assertEqual(frappe.db.get_value("HD Ticket", t.name, "fx_stage"), "Visit Scheduled")
        first.status = "Cancelled"
        first.save()
        self.assertEqual(frappe.db.get_value("HD Ticket", t.name, "fx_stage"), "Visit Scheduled")  # unchanged by the cancel
        book(tech, "11:00:00", "12:00:00", status="Assigned").update({"ticket": t.name}).insert()

    def test_closing_an_old_booking_is_not_blocked_by_the_tickets_later_stage(self):
        """Marking a past booking Done (time untouched) must work even if the ticket has since
        moved past Visit Scheduled — the guard only looks at NEW commitments, not old ones."""
        from frappe.utils import add_to_date, now_datetime
        t = frappe.get_doc({"doctype": "HD Ticket", "subject": "Moved-on ticket", "ticket_type": "Service",
                            "raised_by": "movedon.test@example.com", "description": "test"}).insert(ignore_permissions=True)
        self.to_tech_co_replied(t.name)
        tech = technician()
        b = book(tech, "09:00:00", "10:00:00", status="Assigned").update({"ticket": t.name}).insert()
        # The job card's submit is what really moves a ticket to Visited (see test_service_flow.py).
        PNG = "data:image/png;base64,iVBORw0KGgo="
        arrive = now_datetime()
        frappe.get_doc({"doctype": "FX Job Card", "booking": b.name, "ticket": t.name, "technician": tech,
                        "arrival_time": arrive, "departure_time": add_to_date(arrive, minutes=30),
                        "arrival_lat": 22.57, "arrival_lng": 88.36, "odometer_km": 100,
                        "odometer_photo": "/files/odo.png", "vehicle_status": "READY",
                        "customer_signature": PNG, "technician_signature": PNG}).insert().submit()
        self.assertEqual(frappe.db.get_value("HD Ticket", t.name, "fx_stage"), "Visited")
        b.reload()
        b.status = "Done"
        b.save()  # must not raise, even though the ticket has moved on since this booking was made


class TestBookingTicketSummary(IntegrationTestCase):
    """#56 (audit follow-up): the Desk booking form shows read-only ticket details
    once a ticket is picked, instead of letting the coordinator edit them there."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if not site_company():
            raise unittest.SkipTest("No Company on this site; create one (setup wizard) to run booking tests")

    def test_summary_has_type_stage_subject_and_raised_by(self):
        from sas_forcex_fleeto.forcex_fleeto.integrations.helpdesk import booking_ticket_summary

        t = frappe.get_doc({"doctype": "HD Ticket", "subject": "Summary test", "ticket_type": "Service",
                            "raised_by": "summary.test@example.com", "description": "test"}).insert(ignore_permissions=True)
        s = booking_ticket_summary(t.name)
        self.assertEqual(s["ticket"], t.name)
        self.assertEqual(s["type"], "Service")
        self.assertEqual(s["stage"], "Draft")
        self.assertEqual(s["subject"], "Summary test")
        self.assertEqual(s["raised_by"], "summary.test@example.com")

    def test_summary_resolves_chassis_from_a_registered_vehicle(self):
        from sas_forcex_fleeto.forcex_fleeto.integrations.helpdesk import booking_ticket_summary

        chassis = frappe.db.get_value("FX Vehicle Registry", {}, "name")
        if not chassis:
            self.skipTest("No FX Vehicle Registry record on this site")
        t = frappe.get_doc({"doctype": "HD Ticket", "subject": "Vehicle summary test", "ticket_type": "Service",
                            "raised_by": "vehicle.summary@example.com", "description": "test",
                            "fx_chassis_no": chassis}).insert(ignore_permissions=True)
        s = booking_ticket_summary(t.name)
        self.assertEqual(s["chassis"], chassis)

    def test_summary_refuses_without_read_permission(self):
        from sas_forcex_fleeto.forcex_fleeto.integrations.helpdesk import booking_ticket_summary

        t = frappe.get_doc({"doctype": "HD Ticket", "subject": "Private ticket", "ticket_type": "Service",
                            "raised_by": "private.test@example.com", "description": "test"}).insert(ignore_permissions=True)
        with self.set_user("Guest"):
            with self.assertRaises(frappe.PermissionError):
                booking_ticket_summary(t.name)


class TestTechnicianBoard(IntegrationTestCase):
    """api/technician_board: the board reads bookings; book_slot keeps the conflict guard."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if not site_company():
            raise unittest.SkipTest("No Company on this site; create one (setup wizard) to run booking tests")

    def setUp(self):
        from sas_forcex_fleeto.forcex_fleeto.api import technician_board as tb
        self.tb = tb
        # The test technician has no Designation, so list every active Employee.
        frappe.db.set_single_value("FX Service Settings", "technician_designations", "")
        frappe.clear_document_cache("FX Service Settings", "FX Service Settings")
        self.tech = technician()
        frappe.db.delete("FX Technician Booking", {"technician": self.tech, "booking_date": day()})

    def row(self, board):
        return next(r for r in board["rows"] if r["technician"] == self.tech)

    def test_board_marks_blocked_slot_busy_and_others_free(self):
        self.tb.book_slot(self.tech, day(), "09:00:00", "11:00:00", status="Blocked")
        cells = self.row(self.tb.get_board(day()))["cells"]
        self.assertFalse(cells[0]["free"])
        self.assertEqual(cells[0]["bookings"][0]["status"], "Blocked")
        self.assertTrue(all(c["free"] for c in cells[1:]))

    def test_book_slot_still_refuses_double_booking(self):
        self.tb.book_slot(self.tech, day(), "09:00:00", "11:00:00", status="Blocked")
        with self.assertRaises(frappe.ValidationError):
            self.tb.book_slot(self.tech, day(), "10:00:00", "12:00:00", status="Blocked")

    def test_job_booking_needs_a_ticket(self):
        with self.assertRaises(frappe.ValidationError):
            self.tb.book_slot(self.tech, day(), "14:30:00", "16:30:00", status="Assigned")

    def test_book_slot_refuses_a_warranty_ticket(self):
        """P1 (audit, 15-Dec-2026): book_slot is the API behind the board, called with any ticket
        name; it must be held to the same rule as the Desk form, not just the picker dropdown."""
        t = frappe.get_doc({"doctype": "HD Ticket", "subject": "Warranty via board", "ticket_type": "Warranty",
                            "raised_by": "board.warranty@example.com", "description": "test"}).insert(ignore_permissions=True)
        with self.assertRaises(frappe.ValidationError):
            self.tb.book_slot(self.tech, day(), "14:30:00", "16:30:00", ticket=t.name, notify=0)


class TestTicketQuery(IntegrationTestCase):
    """New ask (17-Dec-2026): the ticket picker on the booking form hides Closed tickets and
    tickets that already have a booking by default, with one checkbox per category to reveal it."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if not site_company():
            raise unittest.SkipTest("No Company on this site; create one (setup wizard) to run booking tests")

    def setUp(self):
        frappe.db.delete("FX Technician Booking", {"technician": technician(), "booking_date": day()})

    def to_tech_co_replied(self, t):
        from sas_forcex_fleeto.forcex_fleeto.integrations import helpdesk
        for s in ("Open", "Replied", "Assigned to Tech Coordinator", "Tech Co Replied"):
            helpdesk.set_stage(t, s)

    def query(self, **filters):
        from sas_forcex_fleeto.forcex_fleeto.doctype.fx_technician_booking.fx_technician_booking import ticket_query
        base = {"show_closed_tickets": 0, "show_already_booked_tickets": 0, "booking_name": ""}
        base.update(filters)
        return [row[0] for row in ticket_query("HD Ticket", "query test", "name", 0, 100, base)]

    def test_closed_ticket_hidden_by_default(self):
        t = frappe.get_doc({"doctype": "HD Ticket", "subject": "Closed query test", "ticket_type": "Service",
                            "raised_by": "closed.query@example.com", "description": "test"}).insert(ignore_permissions=True)
        frappe.db.set_value("HD Ticket", t.name, "status", "Closed")
        self.assertNotIn(t.name, self.query())

    def test_closed_ticket_shown_when_checkbox_ticked(self):
        t = frappe.get_doc({"doctype": "HD Ticket", "subject": "Closed query test", "ticket_type": "Service",
                            "raised_by": "closed.query@example.com", "description": "test"}).insert(ignore_permissions=True)
        frappe.db.set_value("HD Ticket", t.name, "status", "Closed")
        self.assertIn(t.name, self.query(show_closed_tickets=1))

    def test_ticket_status_is_shown_alongside_the_ticket_number(self):
        """Client ask, 18-Dec-2026: the grey line under the ticket's subject should show the
        ticket number and its status, not just the number."""
        from sas_forcex_fleeto.forcex_fleeto.doctype.fx_technician_booking.fx_technician_booking import ticket_query

        t = frappe.get_doc({"doctype": "HD Ticket", "subject": "Status display test", "ticket_type": "Service",
                            "raised_by": "status.display.test@example.com", "description": "test"}).insert(
            ignore_permissions=True)
        rows = ticket_query("HD Ticket", t.name, "name", 0, 20,
                             {"show_closed_tickets": 0, "show_already_booked_tickets": 0, "booking_name": ""})
        matching = [r for r in rows if r[0] == t.name]
        self.assertEqual(len(matching), 1)
        row = matching[0]
        self.assertEqual(row[1], "Status display test")  # subject (bold line)
        self.assertEqual(row[2], frappe.db.get_value("HD Ticket", t.name, "status"))

    def test_open_ticket_always_shown(self):
        t = frappe.get_doc({"doctype": "HD Ticket", "subject": "Open query test", "ticket_type": "Service",
                            "raised_by": "open.query@example.com", "description": "test"}).insert(ignore_permissions=True)
        self.assertIn(t.name, self.query())

    def test_already_booked_ticket_hidden_by_default(self):
        t = frappe.get_doc({"doctype": "HD Ticket", "subject": "Booked query test", "ticket_type": "Service",
                            "raised_by": "booked.query@example.com", "description": "test"}).insert(ignore_permissions=True)
        self.to_tech_co_replied(t.name)
        book(technician(), "09:00:00", "10:00:00", status="Assigned").update({"ticket": t.name}).insert()
        self.assertNotIn(t.name, self.query())

    def test_already_booked_ticket_shown_when_checkbox_ticked(self):
        t = frappe.get_doc({"doctype": "HD Ticket", "subject": "Booked query test", "ticket_type": "Service",
                            "raised_by": "booked.query@example.com", "description": "test"}).insert(ignore_permissions=True)
        self.to_tech_co_replied(t.name)
        book(technician(), "09:00:00", "10:00:00", status="Assigned").update({"ticket": t.name}).insert()
        self.assertIn(t.name, self.query(show_already_booked_tickets=1))

    def test_cancelled_booking_does_not_count_as_already_booked(self):
        t = frappe.get_doc({"doctype": "HD Ticket", "subject": "Cancelled booked query test", "ticket_type": "Service",
                            "raised_by": "cancelled.query@example.com", "description": "test"}).insert(ignore_permissions=True)
        self.to_tech_co_replied(t.name)
        b = book(technician(), "09:00:00", "10:00:00", status="Assigned").update({"ticket": t.name}).insert()
        b.status = "Cancelled"
        b.save()
        self.assertIn(t.name, self.query())

    def test_current_booking_does_not_hide_its_own_ticket(self):
        """Editing an existing Assigned booking must still see its own ticket in the picker,
        even though that ticket now has a (non-cancelled) booking against it: itself."""
        t = frappe.get_doc({"doctype": "HD Ticket", "subject": "Self query test", "ticket_type": "Service",
                            "raised_by": "self.query@example.com", "description": "test"}).insert(ignore_permissions=True)
        self.to_tech_co_replied(t.name)
        b = book(technician(), "09:00:00", "10:00:00", status="Assigned").update({"ticket": t.name}).insert()
        self.assertIn(t.name, self.query(booking_name=b.name))


class TestBookingTitle(IntegrationTestCase):
    """Bold line shown for a Booking in a Link-field dropdown (e.g. FX Job Card's Booking field,
    client ask 18-Dec-2026): the ticket's number and subject, not this booking's own hash ID."""

    def to_tech_co_replied(self, t):
        from sas_forcex_fleeto.forcex_fleeto.integrations import helpdesk
        for s in ("Open", "Replied", "Assigned to Tech Coordinator", "Tech Co Replied"):
            helpdesk.set_stage(t, s)

    def test_booking_title_is_ticket_no_comma_ticket_subject(self):
        t = frappe.get_doc({"doctype": "HD Ticket", "subject": "Battery not charging fully", "ticket_type": "Service",
                            "raised_by": "title.test@example.com", "description": "test"}).insert(ignore_permissions=True)
        self.to_tech_co_replied(t.name)
        b = book(technician(), "09:00:00", "10:00:00", status="Assigned").update({"ticket": t.name}).insert()
        self.assertEqual(b.booking_title, f"{t.name}, Battery not charging fully")

    def test_editing_the_tickets_subject_resyncs_existing_bookings(self):
        """Found during audit (18-Dec-2026): booking_title and ticket_subject are only set when
        the booking itself is saved. If an agent edits the ticket's subject afterwards, an
        existing booking's copies went stale with no visible indication. HD Ticket's on_update
        hook now resyncs any booking still linked to it."""
        t = frappe.get_doc({"doctype": "HD Ticket", "subject": "Original subject", "ticket_type": "Service",
                            "raised_by": "resync.test@example.com", "description": "test"}).insert(
            ignore_permissions=True)
        self.to_tech_co_replied(t.name)
        b = book(technician(), "13:00:00", "14:00:00", status="Assigned").update({"ticket": t.name}).insert()
        self.assertEqual(b.ticket_subject, "Original subject")
        self.assertEqual(b.booking_title, f"{t.name}, Original subject")

        t.reload()  # to_tech_co_replied() saved it several times after this test's own fetch
        t.subject = "Updated subject after agent edit"
        t.save()

        b.reload()
        self.assertEqual(b.ticket_subject, "Updated subject after agent edit")
        self.assertEqual(b.booking_title, f"{t.name}, Updated subject after agent edit")

    def test_booking_title_falls_back_to_serial_no_with_no_ticket(self):
        b = book(technician(), "14:00:00", "15:00:00", status="Blocked").insert()
        self.assertEqual(b.booking_title, b.serial_no)



class TestBookingListColumns(IntegrationTestCase):
    """Booking list columns (client ask, 18-Dec-2026): Booking No, Ticket No, Ticket Subject,
    Technician ID, Technician Name -- all searchable and filterable, in that order."""

    def to_tech_co_replied(self, t):
        from sas_forcex_fleeto.forcex_fleeto.integrations import helpdesk
        for s in ("Open", "Replied", "Assigned to Tech Coordinator", "Tech Co Replied"):
            helpdesk.set_stage(t, s)

    def test_ticket_subject_is_fetched_from_the_tickets_subject(self):
        t = frappe.get_doc({"doctype": "HD Ticket", "subject": "AC not cooling", "ticket_type": "Service",
                            "raised_by": "subject.fetch.test@example.com", "description": "test"}).insert(
            ignore_permissions=True)
        self.to_tech_co_replied(t.name)
        b = book(technician(), "08:00:00", "09:00:00", status="Assigned").update({"ticket": t.name}).insert()
        self.assertEqual(b.ticket_subject, "AC not cooling")

    def test_ticket_subject_is_cleared_when_ticket_is_removed(self):
        t = frappe.get_doc({"doctype": "HD Ticket", "subject": "Clear subject test", "ticket_type": "Service",
                            "raised_by": "subject.clear.test@example.com", "description": "test"}).insert(
            ignore_permissions=True)
        self.to_tech_co_replied(t.name)
        b = book(technician(), "10:00:00", "11:00:00", status="Blocked").update({"ticket": t.name}).insert()
        self.assertEqual(b.ticket_subject, "Clear subject test")
        b.ticket = None
        b.save()
        self.assertIsNone(b.ticket_subject)

    def test_listing_columns_are_searchable_and_filterable(self):
        meta = frappe.get_meta("FX Technician Booking")
        for fieldname in ("serial_no", "ticket_no", "ticket_subject", "technician_name"):
            f = meta.get_field(fieldname)
            self.assertTrue(f.in_list_view, f"{fieldname} should show in the list view")
            self.assertTrue(f.in_standard_filter, f"{fieldname} should be filterable")
            self.assertTrue(f.search_index, f"{fieldname} should be searchable (indexed)")

    def test_the_technician_is_listed_by_name_and_not_by_id(self):
        field = frappe.get_meta("FX Technician Booking").get_field("technician")
        self.assertEqual(field.label, "Technician Name")
        self.assertFalse(field.in_list_view)
        self.assertFalse(field.in_standard_filter)

    def test_raw_ticket_link_no_longer_shown_in_the_list(self):
        meta = frappe.get_meta("FX Technician Booking")
        self.assertFalse(meta.get_field("ticket").in_list_view)


class TestBookingQuery(IntegrationTestCase):
    """booking_query() -- the Booking picker on FX Job Card's `booking` Link field
    (client ask, 18-Dec-2026). Bold line = booking_title (asserted elsewhere via title_field);
    this covers the grey `description` column this function itself controls."""

    def setUp(self):
        frappe.db.delete("FX Technician Booking", {"technician": technician(), "booking_date": day()})

    def test_returns_the_booking_and_its_description_columns(self):
        from sas_forcex_fleeto.forcex_fleeto.doctype.fx_technician_booking.fx_technician_booking import booking_query

        tech = technician()
        b = book(tech, "08:00:00", "09:00:00", status="Assigned").insert()

        rows = booking_query("FX Technician Booking", b.name, "name", 0, 20)
        matching = [r for r in rows if r[0] == b.name]
        self.assertEqual(len(matching), 1)
        row = matching[0]
        self.assertEqual(row[1], b.booking_title)  # bold-line column (framework overrides the
        # grey line's first segment with this value's underlying name, not its text -- covered
        # by the known build_for_autosuggest() limitation, not by this function)
        description = row[2]
        self.assertIn(b.serial_no, description)
        self.assertIn(b.technician_name, description)
        self.assertNotIn(tech, description)  # the person is named; the ID is noise here

    def test_search_text_matches_on_serial_no_technician_or_booking_title(self):
        from sas_forcex_fleeto.forcex_fleeto.doctype.fx_technician_booking.fx_technician_booking import booking_query

        tech = technician()
        b = book(tech, "09:00:00", "10:00:00", status="Assigned").insert()

        rows = booking_query("FX Technician Booking", tech, "name", 0, 20)
        self.assertIn(b.name, [r[0] for r in rows])

