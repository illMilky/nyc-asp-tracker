# NYC ASP Tracker

Automated tracker for scheduled and unscheduled NYC Alternate Side Parking (ASP) suspensions, using official municipal sources and reusable public JSON.

## Scope

- NYC DOT annual holiday calendar (current and next year when published).
- NYC311 official calendar API for confirmed daily status and suspension exceptions, including snow suspensions.
- Today through 14 days ahead, inclusive. Normal Sundays are not suspension alerts.
- No weather predictions or unrelated service alerts. Dates are America/New_York.

## Public outputs

- `data/live.json`: canonical live snapshot: official daily statuses, suspensions, exception names, schedule discrepancies, coverage, and health.
- `data/status.json`: compact summary for dashboards; daily status, next confirmed suspension, next annual scheduled suspension, source health and timestamps.
- `data/scheduled.json`: annual official DOT schedule, grouped by date.
- `DASHBOARD.md`: readable report.

### Consumer rules

Only treat live status as current if `health == "ok"`, the requested date is inside coverage, and `last_success_at` is sufficiently recent (suggested maximum age: 45 minutes). If missing, stale or failed, display unknown; `last_known` is historical context only. GitHub cron timing and official publication latency are not guaranteed.

The live `suspensions` array contains only official `SUSPENDED` records. Types are `scheduled` (also listed by DOT), `unscheduled` (not in a fresh annual calendar), or `unclassified` (annual coverage unavailable). An unscheduled record is not automatically an emergency: read official details and exception name. A holiday and emergency can overlap. `conflicts` flags dates where the annual schedule and live API disagree. Do not infer cancellations merely from missing data or dates rolling out of coverage. Successful snapshots replace the covered window, reflecting official changes; Git history preserves versions, not a dedicated event log.

## Sources

- https://www.nyc.gov/html/dot/html/motorist/alternate-side-parking.shtml
- https://api.nyc.gov/public/api/GetCalendar (subscription key required)
- https://api-portal.nyc.gov/

Live diagnostic validated regular parking, Sundays, holidays and historical January 26–27, 2026 snow suspensions. Real-time publication delay remains unverified.

## Development

Python 3.11+; standard library only. Run `python -m unittest discover -s tests -v`, `python scripts/collect.py`, and `python -m scripts.live`. Supply `NYC_311_API_KEY` privately via environment or GitHub Actions repository secret. Never commit credentials.

GitHub Actions requests a refresh every 10 minutes via two staggered schedules, with DOT normally refreshed once per New York calendar day. Scheduled execution is best-effort, not a guarantee; consumers must check the published live timestamp rather than the requested interval. Manual runs refresh both. Failed live requests publish unknown status and retain a labeled last-known snapshot. Actual run timing depends on GitHub.
