"""utils.as_time: every way a booking time reaches the code."""

import datetime as dt
import unittest

from sas_forcex_fleeto.forcex_fleeto.utils import as_time

NINE = dt.time(9, 0)


class TestAsTime(unittest.TestCase):
    def test_single_digit_hour(self):
        # str(timedelta) and some Desk paths give "9:00:00"; fromisoformat refuses it.
        self.assertEqual(as_time("9:00:00"), NINE)
        self.assertEqual(as_time("9:00"), NINE)

    def test_usual_forms(self):
        self.assertEqual(as_time("09:00:00"), NINE)
        self.assertEqual(as_time("14:30:00.000000"), dt.time(14, 30))
        self.assertEqual(as_time(dt.timedelta(hours=9)), NINE)
        self.assertEqual(as_time(NINE), NINE)

    def test_empty(self):
        self.assertIsNone(as_time(None))
        self.assertIsNone(as_time(""))


if __name__ == "__main__":
    unittest.main()
