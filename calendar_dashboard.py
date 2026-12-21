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
feed carries no actual results; an `actual` is kept if a later source fills it.
"""
import json

import pandas as pd

import dashboard_export as dash
from config import NEWS_WATCH_CURRENCIES
from data_feeds import fetch_news_events_raw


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


def run_calendar_dashboard() -> None:
    print("\n═══ ECONOMIC CALENDAR (website only, no Telegram) ═══")
    events = _events()
    if not events:
        # feed down or empty: keep whatever the website shows now
        print("  no calendar events from the feed this run — dashboard left as is")
        return
    new = sorted((_shape(e) for e in events), key=lambda e: e["time"] or "")
    try:
        old = json.loads(dash.DASH_FILE.read_text()).get("news", {}).get("events", [])
    except Exception:
        old = []
    # keep an actual we already had if this run's source has none for that event
    had = {(e.get("title"), e.get("time")): e.get("actual") for e in old}
    for e in new:
        if e["actual"] in (None, "", "N/A") and had.get((e["title"], e["time"])) not in (None, "", "N/A"):
            e["actual"] = had[(e["title"], e["time"])]
    if new == old:
        print(f"  calendar unchanged ({len(new)} events) — nothing written")
        return
    d = dash._load()
    d["news"] = {"events": new, "updated_at": str(pd.Timestamp.now(tz="UTC"))}
    dash._save(d)
    nxt = next((e for e in new if e["time"] and pd.Timestamp(e["time"]) > pd.Timestamp.now(tz="UTC")), None)
    print(f"  calendar written: {len(new)} events ({sum(e['impact'] == 'high' for e in new)} high impact)"
          + (f", next: {nxt['title']} at {nxt['time']}" if nxt else ", all released"))
