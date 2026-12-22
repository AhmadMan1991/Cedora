"""
Economic calendar for the website — dashboard only, never Telegram.

Writes this week's high- and medium-impact calendar (currencies in NEWS_WATCH_CURRENCIES)
into docs/dashboard.json -> news.events, the list the website's Market Update
calendar reads. Runs from .github/workflows/calendar.yml.

It leaves the news agent's Telegram alerts and their state (data/) alone, and
only rewrites the dashboard when the calendar actually changed (a new week, a
new event, a revised forecast, an actual result), so frequent runs don't make
a commit each time.

Source: the ForexFactory weekly feed (title, time, forecast, previous). That
feed carries no actual results, so after each release the actual is filled
from FRED (fred_actuals.py) once FRED publishes it.

CALENDAR_MODE (env): "" = hourly full refresh; "actuals" = no ForexFactory
call, only fill actuals for released events (the 10-minute release-hours run);
"check" = print every FRED series the calendar maps, then stop.
"""
import json
import os

import pandas as pd

import dashboard_export as dash
from config import NEWS_WATCH_CURRENCIES
from data_feeds import fetch_news_events_raw
from fred_actuals import actual_for, check_series


def _events() -> list:
    out = []
    for ev in fetch_news_events_raw():
        if ev.get("currency") in NEWS_WATCH_CURRENCIES and ev.get("impact") in ("high", "medium"):
            out.append(ev)
    return out


def _shape(ev: dict) -> dict:
    # the fields dashboard_export.record_news writes, plus the impact the website tags
    t = ev.get("time")
    return {
        "impact":   ev.get("impact", ""),
        "title":    ev.get("title", ""),
        "currency": ev.get("currency", ""),
        "time":     str(t) if t is not None else None,
        "forecast": ev.get("forecast"),
        "previous": ev.get("previous"),
        "actual":   ev.get("actual"),
    }


def _blank(v) -> bool:
    return v in (None, "", "N/A")


def _fill_actuals(events: list) -> int:
    """Fill the actual of every released event that has none yet. Returns how many were filled."""
    now = pd.Timestamp.now(tz="UTC")
    n = 0
    for e in events:
        if e.get("time") and _blank(e.get("actual")) and pd.Timestamp(e["time"]) <= now:
            a = actual_for(e["title"], e["time"])
            if a:
                e["actual"] = a
                n += 1
                print(f"  actual filled: {e['title']} = {a}")
    return n


def _write(events: list) -> None:
    d = dash._load()
    d["news"] = {"events": events, "updated_at": str(pd.Timestamp.now(tz="UTC"))}
    dash._save(d)


def run_calendar_dashboard() -> None:
    mode = os.environ.get("CALENDAR_MODE", "")
    print(f"\n═══ ECONOMIC CALENDAR (website only, no Telegram){' · ' + mode if mode else ''} ═══")
    if mode == "check":
        check_series()
        return
    try:
        old = json.loads(dash.DASH_FILE.read_text()).get("news", {}).get("events", [])
    except Exception:
        old = []

    if mode == "actuals":
        events = [dict(e) for e in old]
        if _fill_actuals(events):
            _write(events)
        else:
            print("  no new actuals yet")
        return

    fresh = _events()
    if not fresh:
        # feed down or rate-limited: keep the week we have, still try the actuals
        print("  no calendar events from the feed this run — keeping the current week")
        events = [dict(e) for e in old]
    else:
        events = sorted((_shape(e) for e in fresh), key=lambda e: e["time"] or "")
        # keep an actual we already had if this run's source has none for that event
        had = {(e.get("title"), e.get("time")): e.get("actual") for e in old}
        for e in events:
            if _blank(e["actual"]) and not _blank(had.get((e["title"], e["time"]))):
                e["actual"] = had[(e["title"], e["time"])]
    _fill_actuals(events)
    if events == old:
        print(f"  calendar unchanged ({len(events)} events) — nothing written")
        return
    _write(events)
    nxt = next((e for e in events if e["time"] and pd.Timestamp(e["time"]) > pd.Timestamp.now(tz="UTC")), None)
    print(f"  calendar written: {len(events)} events ({sum(e.get('impact') == 'high' for e in events)} high impact)"
          + (f", next: {nxt['title']} at {nxt['time']}" if nxt else ", all released"))
