"""Engineer links show the EMP ID, with the name in its own field beside it (client note, 9 Dec)."""

import json
import os
import unittest

from sas_forcex_fleeto.forcex_fleeto import install

DOCTYPES = os.path.join(os.path.dirname(os.path.dirname(__file__)), "doctype")


def fields(slug):
    """(field order, fields by name) from the DocType's JSON file."""
    with open(os.path.join(DOCTYPES, slug, f"{slug}.json"), encoding="utf-8") as fh:
        rows = json.load(fh)["fields"]
    return [f["fieldname"] for f in rows], {f["fieldname"]: f for f in rows}


class TestEngineerNames(unittest.TestCase):
    def test_employee_links_keep_showing_the_id(self):
        # A site-wide "show title in link" would hide HR-EMP-00001 on every Employee link.
        self.assertNotIn("Employee", [p[0] for p in install.PROPERTY_SETTERS])

    def test_name_sits_right_after_the_technician_link(self):
        for slug in ("fx_technician_booking", "fx_job_card", "fx_job_expense"):
            with self.subTest(slug):
                order, by_name = fields(slug)
                self.assertEqual(order[order.index("technician") + 1], "technician_name")
                name = by_name["technician_name"]
                self.assertEqual(name["fetch_from"], "technician.employee_name")
                self.assertEqual(name.get("read_only"), 1)

    def test_booking_list_shows_id_and_name(self):
        _, by_name = fields("fx_technician_booking")
        self.assertEqual(by_name["technician_name"].get("in_list_view"), 1)

    def test_booking_has_no_zone_or_skillset(self):
        order, _ = fields("fx_technician_booking")
        self.assertNotIn("zone", order)
        self.assertNotIn("skillset", order)


if __name__ == "__main__":
    unittest.main()
