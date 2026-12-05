# NYC ASP Tracker

Automated tracker for scheduled and emergency NYC Alternate Side Parking (ASP) suspensions, using official municipal data sources and reusable JSON feeds.

## Scope

- Official NYC DOT holiday suspensions; current and next year when published.
- Emergency ASP coverage only after a live source has been validated. No weather predictions or unrelated alerts.
- All calendar dates use America/New_York.

## Public outputs

- `data/scheduled.json`: official holiday suspension dates and reasons, grouped by date.
- `data/status.json`: source health, schedule freshness, next scheduled date, and explicit emergency coverage state.
- `DASHBOARD.md`: human-readable schedule summary.

Consumers must check source health and timestamps. A scheduled suspension is not a complete daily parking status; absence of a holiday does not mean parking is in effect. Emergency coverage remains unverified in phase one. A failed refresh preserves the last successful schedule.

## Official sources

- https://www.nyc.gov/html/dot/html/motorist/alternate-side-parking.shtml
- https://portal.311.nyc.gov/home-cal/
- https://a858-nycnotify.nyc.gov/notifynyc/

## Development

Run `python -m unittest discover -s tests` and `python scripts/collect.py`. Python 3.11+; standard library only. The scheduled workflow runs daily and may be triggered manually. Public data only; never commit credentials.
