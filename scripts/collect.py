"""Collect official NYC DOT scheduled ASP suspensions; probe NYC311 separately."""
import json
import re
from collections import defaultdict
from datetime import date, datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

DOT = "https://www.nyc.gov/html/dot/html/motorist/alternate-side-parking.shtml"
NYC311 = "https://portal.311.nyc.gov/home-cal/"
ROOT = Path(__file__).resolve().parents[1]
NY = ZoneInfo("America/New_York")
MONTHS = {name: i for i, name in enumerate(
    "January February March April May June July August September October November December".split(), 1)}
WEEKDAYS = "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()


class CalendarParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.year = None
        self.heading = None
        self.row = None
        self.cell = None
        self.rows = defaultdict(list)

    def handle_starttag(self, tag, attrs):
        if tag in ("h1", "h2", "h3", "h4"):
            self.heading = []
        elif tag == "tr":
            self.row = []
        elif tag in ("td", "th") and self.row is not None:
            self.cell = []

    def handle_data(self, text):
        if self.heading is not None:
            self.heading.append(text)
        if self.cell is not None:
            self.cell.append(text)

    def handle_endtag(self, tag):
        if tag in ("h1", "h2", "h3", "h4") and self.heading is not None:
            heading = " ".join("".join(self.heading).split())
            match = re.fullmatch(r"(20\d{2}) Alternate Side Parking Suspension Calendar", heading, re.I)
            if match:
                self.year = int(match.group(1))
            elif tag in ("h1", "h2"):
                self.year = None
            self.heading = None
        elif tag in ("td", "th") and self.cell is not None:
            self.row.append(" ".join("".join(self.cell).split()))
            self.cell = None
        elif tag == "tr" and self.row is not None:
            if self.year is not None and len(self.row) >= 2:
                self.rows[self.year].append(self.row[:2])
            self.row = None
            self.cell = None


def parse_schedule(html, current_year):
    parser = CalendarParser()
    parser.feed(html)
    events = []
    coverage = []
    for year in (current_year, current_year + 1):
        if year not in parser.rows:
            if year == current_year:
                raise ValueError("Current-year calendar missing")
            continue
        grouped = defaultdict(set)
        for raw_date, reason in parser.rows[year]:
            if raw_date.lower() == "date":
                continue
            match = re.fullmatch(r"(\w+),\s+(\w+)\s+(\d{1,2})", raw_date)
            if not match or match[2] not in MONTHS or not reason:
                raise ValueError(f"Unrecognized calendar row for {year}")
            day = date(year, MONTHS[match[2]], int(match[3]))
            if WEEKDAYS[day.weekday()] != match[1]:
                raise ValueError(f"Weekday mismatch: {day}")
            grouped[day.isoformat()].add(reason.rstrip("*").strip())
        if len(grouped) < 20 or len(grouped) > 100:
            raise ValueError(f"Unexpected number of suspension dates for {year}: {len(grouped)}")
        coverage.append(year)
        events.extend({"date": day, "type": "scheduled", "reasons": sorted(reasons),
                       "source_url": DOT} for day, reasons in sorted(grouped.items()))
    return coverage, events


def fetch(url):
    req = Request(url, headers={"User-Agent": "NYC-ASP-Tracker/0.1"})
    with urlopen(req, timeout=30) as response:
        return response.read(4_000_001).decode("utf-8-sig")


def probe_311():
    try:
        payload = json.loads(fetch(NYC311))
        rows = [r for r in payload["results"] if r.get("CalendarName") == "Alternate Side Parking"]
        if len(rows) != 1:
            raise ValueError("Expected one ASP record")
        row = rows[0]
        return {"health": "reachable", "source_url": NYC311,
                "source_timestamp_raw": payload.get("date"),
                "raw_status": row.get("CalendarDetailStatus"),
                "raw_message": row.get("CalendarDetailMessage"),
                "interpreted": False}
    except Exception as exc:
        return {"health": "error", "source_url": NYC311, "error_type": type(exc).__name__,
                "interpreted": False}


def write(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def main():
    now = datetime.now(timezone.utc)
    today = now.astimezone(NY).date()
    stamp = now.isoformat()
    years, events = parse_schedule(fetch(DOT), today.year)
    upcoming = [e for e in events if e["date"] >= today.isoformat()]
    write(ROOT / "data/scheduled.json", {"schema_version": 1, "timezone": "America/New_York",
          "updated_at": stamp, "source_url": DOT, "years": years, "events": events})
    write(ROOT / "data/status.json", {"schema_version": 1, "checked_at": stamp,
          "local_date": today.isoformat(), "schedule_health": "ok", "schedule_years": years,
          "next_scheduled_suspension": upcoming[0] if upcoming else None,
          "emergency_coverage": "unverified", "daily_asp_status": "unknown",
          "nyc311_probe": probe_311()})
    lines = ["# NYC ASP Tracker", "", f"Updated: {stamp}", "",
             "**Scheduled suspensions only. Emergency coverage is not verified.**", "",
             "| Date (New York) | Scheduled reason |", "| --- | --- |"]
    lines.extend(f"| {e['date']} | {', '.join(e['reasons']).replace('|', '/')} |" for e in upcoming[:20])
    lines += ["", f"[Official NYC DOT schedule]({DOT})", ""]
    (ROOT / "DASHBOARD.md").write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    main()
