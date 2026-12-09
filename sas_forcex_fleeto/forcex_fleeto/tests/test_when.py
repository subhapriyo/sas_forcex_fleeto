"""services/when: how FLEETO writes a date and time for people (client, 9 Dec: "Thu, Nov 5, 2026 4:32 PM")."""

import datetime as dt
import unittest

from sas_forcex_fleeto.forcex_fleeto.services import when


class TestWhen(unittest.TestCase):
    def test_date_and_time_like_helpdesk(self):
        self.assertEqual(when.stamp(dt.datetime(2026, 11, 5, 16, 32)), "Thu, Nov 5, 2026 4:32 PM")
        self.assertEqual(when.stamp(dt.datetime(2026, 12, 8, 9, 5)), "Tue, Dec 8, 2026 9:05 AM")

    def test_midnight_and_noon(self):
        self.assertEqual(when.clock(dt.time(0, 15)), "12:15 AM")
        self.assertEqual(when.clock(dt.time(12, 0)), "12:00 PM")

    def test_date_alone(self):
        self.assertEqual(when.day(dt.date(2026, 12, 13)), "Sun, Dec 13, 2026")

    def test_empty(self):
        self.assertEqual(when.stamp(None), "")
        self.assertEqual(when.day(None), "")
        self.assertEqual(when.clock(None), "")


if __name__ == "__main__":
    unittest.main()
