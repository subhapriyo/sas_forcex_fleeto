"""Client ask, 17-Dec-2026: an easier native time picker on Technician Booking (the stock
Frappe slider was fiddly on a phone), and auto-filling "To Time" as an hour after "From Time"."""

import os
import unittest

_JS_PATH = os.path.join(
    os.path.dirname(os.path.dirname(__file__)),
    "doctype", "fx_technician_booking", "fx_technician_booking.js",
)


def _js():
    with open(_JS_PATH, encoding="utf-8") as f:
        return f.read()


class TestNativeTimePicker(unittest.TestCase):
    def setUp(self):
        self.js = _js()

    def test_from_time_and_to_time_get_a_native_time_input(self):
        self.assertIn("from_time", self.js)
        self.assertIn("to_time", self.js)
        self.assertIn('attr("type", "time")', self.js)


class TestToTimeDefaultsAnHourAfterFromTime(unittest.TestCase):
    def test_from_time_handler_adds_an_hour_to_to_time(self):
        js = _js()
        handler = js[js.index("from_time(frm)"):]
        handler = handler[: handler.index("},") + 2]
        self.assertIn("to_time", handler)
        self.assertIn("fx_add_an_hour", handler)

    def test_add_an_hour_helper_wraps_at_midnight(self):
        js = _js()
        self.assertIn("86400", js)


class TestTicketQueryWiring(unittest.TestCase):
    """The Desk form must set a server-side query on the `ticket` field (ticket_query), passing
    the two checkboxes and the booking name through as filters, so the hidden-by-default
    filtering in fx_technician_booking.ticket_query actually takes effect in the picker."""

    def setUp(self):
        self.js = _js()

    def test_refresh_sets_the_ticket_query(self):
        refresh = self.js[self.js.index("refresh(frm)"):]
        refresh = refresh[: refresh.index("},") + 2]
        self.assertIn("fx_set_ticket_query", refresh)

    def test_ticket_query_points_at_the_server_method_with_both_checkboxes_and_booking_name(self):
        self.assertIn(
            "sas_forcex_fleeto.forcex_fleeto.doctype.fx_technician_booking.fx_technician_booking.ticket_query",
            self.js,
        )
        self.assertIn("show_closed_tickets", self.js)
        self.assertIn("show_already_booked_tickets", self.js)
        self.assertIn("booking_name", self.js)
