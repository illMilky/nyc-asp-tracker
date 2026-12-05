import unittest
from datetime import date
from scripts.live import parse_days, reconcile


def record(day, status, details, exception=None):
    return {"today_id": day, "items": [{"type": "Alternate Side Parking",
            "status": status, "details": details, "exceptionName": exception}]}


class LiveTests(unittest.TestCase):
    def test_historical_snow(self):
        start = date(2026, 1, 26)
        rows = parse_days({"days": [record("20260126", "SUSPENDED",
                          "Alternate side parking is suspended due to snow.", "Snow 1/26 - 1/31/2026")]}, start, start)
        events, conflicts = reconcile(rows, {"years": [2026], "events": []})
        self.assertEqual(events[0]["type"], "unscheduled")
        self.assertEqual(conflicts, [])

    def test_sunday_not_alert(self):
        start = date(2026, 12, 6)
        rows = parse_days({"days": [record("20261206", "NOT IN EFFECT",
                          "Alternate side parking and meters are not in effect on Sundays.")]}, start, start)
        self.assertEqual(reconcile(rows, {"years": [2026]})[0], [])

    def test_holiday_and_conflict(self):
        start = date(2026, 12, 8)
        schedule = {"years": [2026], "events": [{"date": start.isoformat(), "reasons": ["Holiday"]}]}
        for status in ("SUSPENDED", "IN EFFECT"):
            rows = parse_days({"days": [record("20261208", status, "Official details")]}, start, start)
            events, conflicts = reconcile(rows, schedule)
            if status == "SUSPENDED":
                self.assertEqual(events[0]["type"], "scheduled")
            else:
                self.assertEqual(events, [])
                self.assertEqual(len(conflicts), 1)

    def test_missing_day(self):
        with self.assertRaises(ValueError):
            parse_days({"days": []}, date(2026, 12, 5), date(2026, 12, 5))

    def test_unknown_status(self):
        with self.assertRaises(KeyError):
            parse_days({"days": [record("20261205", "", "Unknown")]}, date(2026, 12, 5), date(2026, 12, 5))

    def test_unclassified_without_calendar(self):
        rows = [{"date": "2026-01-26", "status": "suspended", "details": "Snow"}]
        self.assertEqual(reconcile(rows, {})[0][0]["type"], "unclassified")
