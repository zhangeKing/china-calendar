import json
import unittest
from datetime import date
from pathlib import Path
from app.calendar_builder import (
    ROOT, validate_official_data, fixed_events, easter_sunday, nth_weekday,
    Event, make_ics
)

class CalendarTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((ROOT / "config/official_holidays.json").read_text(encoding="utf-8"))

    def test_2026_makeup_days_are_weekends(self):
        block = self.data["2026"]
        for item in block["workdays"]:
            d = date.fromisoformat(item["date"])
            self.assertGreaterEqual(d.weekday(), 5)

    def test_official_holiday_ranges_have_no_overlap(self):
        errors = validate_official_data(self.data, check_urls=False)
        self.assertEqual(errors, [])

    def test_2026_weekend_workdays_expected(self):
        expected = {"2026-01-04", "2026-02-14", "2026-02-28",
                    "2026-05-09", "2026-09-20", "2026-10-10"}
        actual = {x["date"] for x in self.data["2026"]["workdays"]}
        self.assertEqual(actual, expected)

    def test_easter(self):
        self.assertEqual(easter_sunday(2026), date(2026, 4, 5))

    def test_mothers_day(self):
        self.assertEqual(nth_weekday(2026, 5, 6, 2), date(2026, 5, 10))

    def test_ics_all_day_exclusive_end(self):
        text = make_ics("holidays", [Event(date(2026, 1, 1), "元旦")])
        self.assertIn("DTSTART;VALUE=DATE:20260101", text)
        self.assertIn("DTEND;VALUE=DATE:20260102", text)
        self.assertIn("SUMMARY:元旦", text)

if __name__ == "__main__":
    unittest.main()
