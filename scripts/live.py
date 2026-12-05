"""Publish independently verified NYC311 ASP status and reconcile with DOT."""
import json
import os
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urlencode
from urllib.request import Request, build_opener, HTTPRedirectHandler

from collect import ROOT, NY, DOT, write

API = "https://api.nyc.gov/public/api/GetCalendar"
LOOKAHEAD = 14
STATUSES = {"IN EFFECT": "in_effect", "NOT IN EFFECT": "not_in_effect", "SUSPENDED": "suspended"}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def parse_days(payload, start, end):
    expected = {(start + timedelta(days=i)).isoformat()
                for i in range((end - start).days + 1)}
    rows = {}
    for day in payload["days"]:
        day_id = day["today_id"]
        if not isinstance(day_id, str) or len(day_id) != 8 or not day_id.isdigit():
            raise ValueError("Invalid date")
        iso = date(int(day_id[:4]), int(day_id[4:6]), int(day_id[6:])).isoformat()
        items = [x for x in day["items"] if x.get("type") == "Alternate Side Parking"]
        if iso not in expected or iso in rows or len(items) != 1:
            raise ValueError("Unexpected or duplicate ASP date")
        item = items[0]
        status = STATUSES[item["status"]]
        details = item.get("details")
        exception = item.get("exceptionName")
        if not isinstance(details, str) or not details.strip():
            raise ValueError("Missing official details")
        if exception is not None and not isinstance(exception, str):
            raise ValueError("Invalid exception")
        rows[iso] = {"date": iso, "status": status, "details": details,
                     "exception_name": exception, "source_url": API}
    if set(rows) != expected:
        raise ValueError("Incomplete date coverage")
    return [rows[d] for d in sorted(rows)]


def get_days(start, end):
    key = os.environ.get("NYC_311_API_KEY")
    if not key:
        raise ValueError("Missing API key")
    url = API + "?" + urlencode({"fromdate": start.isoformat(), "todate": end.isoformat()})
    req = Request(url, headers={"Ocp-Apim-Subscription-Key": key, "Accept": "application/json"})
    with build_opener(NoRedirect()).open(req, timeout=30) as response:
        raw = response.read(2_000_001)
    if len(raw) > 2_000_000 or key.encode() in raw:
        raise ValueError("Unsafe response")
    return parse_days(json.loads(raw), start, end)


def reconcile(rows, schedule, today):
    planned = {e["date"]: e for e in schedule.get("events", [])}
    years = set(schedule.get("years", []))
    confirmed, conflicts = [], []
    for row in rows:
        d = row["date"]
        if row["status"] == "suspended":
            kind = ("scheduled" if d in planned else
                    "unscheduled" if int(d[:4]) in years else "unclassified")
            # A separately announced emergency may coincide with a scheduled holiday.
            # Retain the official reason; do not infer the cause from calendar absence.
            confirmed.append({**row, "type": kind,
                              "scheduled_reasons": planned.get(d, {}).get("reasons", [])})
        elif d in planned:
            conflicts.append({"date": d, "api_status": row["status"],
                              "scheduled_reasons": planned[d]["reasons"]})
    return confirmed, conflicts


def load(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def main():
    now = datetime.now(timezone.utc)
    stamp = now.isoformat()
    today = now.astimezone(NY).date()
    end = today + timedelta(days=LOOKAHEAD)
    schedule = load(ROOT / "data/scheduled.json")
    previous = load(ROOT / "data/live.json")
    schedule_stamp = schedule.get("updated_at")
    schedule_health = "missing"
    if schedule_stamp:
        try:
            age = now - datetime.fromisoformat(schedule_stamp)
            schedule_health = "ok" if (timedelta(0) <= age < timedelta(hours=26)
                                       and today.year in schedule.get("years", [])) else "stale"
        except ValueError:
            schedule_health = "stale"
    base = {"schema_version": 1, "timezone": "America/New_York", "checked_at": stamp,
            "local_date": today.isoformat(), "source_url": API,
            "coverage_start": today.isoformat(), "coverage_end": end.isoformat(),
            "schedule_health": schedule_health, "schedule_updated_at": schedule_stamp}
    try:
        rows = get_days(today, end)
        events, conflicts = reconcile(rows, schedule if schedule_health == "ok" else {}, today)
        live = {**base, "health": "ok", "last_success_at": stamp,
                "days": rows, "suspensions": events, "conflicts": conflicts}
    except Exception as exc:
        live = {**base, "health": "error", "error_type": type(exc).__name__,
                "last_success_at": previous.get("last_success_at"),
                "days": [], "suspensions": [], "conflicts": [],
                "last_known": previous.get("last_known") if previous.get("health") != "ok"
                else {k: previous.get(k) for k in ("coverage_start", "coverage_end", "days", "suspensions")}}
    write(ROOT / "data/live.json", live)
    upcoming = [e for e in schedule.get("events", []) if e["date"] >= today.isoformat()]
    ok = live["health"] == "ok"
    write(ROOT / "data/status.json", {
        "schema_version": 1, "checked_at": stamp, "local_date": today.isoformat(),
        "schedule_health": schedule_health, "schedule_years": schedule.get("years", []),
        "schedule_updated_at": schedule_stamp,
        "next_scheduled_suspension": upcoming[0] if upcoming else None,
        "emergency_coverage": "api_available" if ok else "unavailable",
        "daily_asp_status": live["days"][0]["status"] if ok else "unknown",
        "live_health": live["health"], "live_last_success_at": live["last_success_at"],
        "next_confirmed_suspension": live["suspensions"][0] if ok and live["suspensions"] else None,
        "coverage_end": end.isoformat(), "source_url": API})
    lines = ["# NYC ASP Tracker", "", f"Checked: {stamp}", "",
             f"**NYC311 live source: {live['health']}** | DOT calendar: {schedule_health}", "",
             f"API coverage: {today} through {end} (inclusive).", "",
             "Regular Sundays are not suspension alerts. Newly announced changes may take time to appear.", ""]
    if ok:
        lines += ["## Confirmed suspensions (NYC311)", "", "| Date | Type | Official details |",
                  "| --- | --- | --- |"]
        for event in live["suspensions"]:
            details = event["details"].replace("|", "/").replace("\n", " ")
            lines.append(f"| {event['date']} | {event['type']} | {details} |")
        if not live["suspensions"]:
            lines.append("| — | — | No suspensions reported in this window |")
        if live["conflicts"]:
            lines += ["", "**Calendar discrepancies: review official sources.**"]
            lines.extend(f"- {c['date']}: DOT lists a suspension; NYC311 reports {c['api_status']}."
                         for c in live["conflicts"])
    else:
        lines += ["**Live status unknown. Do not infer that ASP is in effect.**"]
    lines += ["", "## Upcoming DOT scheduled dates (annual calendar)", "",
              "| Date | Reason |", "| --- | --- |"]
    for event in upcoming[:20]:
        reasons = ", ".join(event["reasons"]).replace("|", "/")
        lines.append(f"| {event['date']} | {reasons} |")
    lines += ["", f"[NYC DOT]({DOT}) · [NYC311](https://portal.311.nyc.gov/article/?kanumber=KA-01011)", ""]
    (ROOT / "DASHBOARD.md").write_text("\n".join(lines), encoding="utf-8")
    print("NYC311 source:", live["health"], "| DOT schedule:", schedule_health)


if __name__ == "__main__":
    main()
