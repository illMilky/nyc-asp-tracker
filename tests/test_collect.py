import unittest
from datetime import date, timedelta
from scripts.collect import parse_schedule


def fixture(year, count=25):
    rows = []
    for i in range(count):
        day = date(year, 1, 1) + timedelta(days=i)
        label = day.strftime("%A, %B ") + str(day.day)
        rows.append(f"<tr><td>{label}</td><td>Test holiday</td></tr>")
        if i == 0:
            rows.append(f"<tr><td>{label}</td><td>Second holiday</td></tr>")
    return (f"<h2>{year} Alternate Side Parking Suspension Calendar</h2>"
            "<table><tr><th>Date</th><th>Holiday</th></tr>" +
            "".join(rows) + "</table>")


class CalendarTests(unittest.TestCase):
    def test_group_duplicate_dates(self):
        years, events = parse_schedule(fixture(2026) + fixture(2027), 2026)
        self.assertEqual(years, [2026, 2027])
        self.assertEqual(len(events), 50)
        self.assertEqual(events[0]["reasons"], ["Second holiday", "Test holiday"])

    def test_missing_current_year(self):
        with self.assertRaises(ValueError):
            parse_schedule(fixture(2027), 2026)

    def test_partial_calendar_rejected(self):
        with self.assertRaises(ValueError):
            parse_schedule(fixture(2026, 2), 2026)

    def test_wrong_weekday_rejected(self):
        with self.assertRaises(ValueError):
            parse_schedule(fixture(2026).replace("Thursday, January 1", "Friday, January 1"), 2026)

    def test_next_year_optional(self):
        years, events = parse_schedule(fixture(2026), 2026)
        self.assertEqual(years, [2026])
        self.assertEqual(len(events), 25)
