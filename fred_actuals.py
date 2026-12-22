"""
Actual results for the website's economic calendar, from FRED (St. Louis Fed).

The calendar's own source (the ForexFactory weekly feed) has forecast and
previous but never the actual. After an event's release time, this looks up
the matching FRED series and, once FRED shows the series was updated after the
release, formats the newest value the way the calendar shows it.

Needs FRED_API_KEY (repo secret). Events with no FRED equivalent (ISM, the
Conference Board, Michigan sentiment...) simply keep "Released".
"""
import os

import pandas as pd
import requests

API = "https://api.stlouisfed.org/fred"

# calendar title (lower case) -> (series, how to read it, unit)
#   mom: % change on the previous observation   yoy: % change on 12 obs earlier
#   lvl: the value itself                         diff: change on the previous obs
SERIES = {
    "cpi m/m":                        ("CPIAUCSL", "mom", "%"),
    "core cpi m/m":                   ("CPILFESL", "mom", "%"),
    "cpi y/y":                        ("CPIAUCNS", "yoy", "%"),
    "core cpi y/y":                   ("CPILFENS", "yoy", "%"),
    "pce price index m/m":            ("PCEPI", "mom", "%"),
    "core pce price index m/m":       ("PCEPILFE", "mom", "%"),
    "pce price index y/y":            ("PCEPI", "yoy", "%"),
    "core pce price index y/y":       ("PCEPILFE", "yoy", "%"),
    "personal spending m/m":          ("PCE", "mom", "%"),
    "personal income m/m":            ("PI", "mom", "%"),
    "non-farm employment change":     ("PAYEMS", "diff", "K"),
    "unemployment rate":              ("UNRATE", "lvl", "%"),
    "average hourly earnings m/m":    ("CES0500000003", "mom", "%"),
    "unemployment claims":            ("ICSA", "lvl", "K"),
    "advance gdp q/q":                ("A191RL1Q225SBEA", "lvl", "%"),
    "prelim gdp q/q":                 ("A191RL1Q225SBEA", "lvl", "%"),
    "final gdp q/q":                  ("A191RL1Q225SBEA", "lvl", "%"),
    "advance gdp price index q/q":    ("A191RI1Q225SBEA", "lvl", "%"),
    "prelim gdp price index q/q":     ("A191RI1Q225SBEA", "lvl", "%"),
    "final gdp price index q/q":      ("A191RI1Q225SBEA", "lvl", "%"),
    "retail sales m/m":               ("RSAFS", "mom", "%"),
    "ppi m/m":                        ("PPIFIS", "mom", "%"),
    "durable goods orders m/m":       ("DGORDER", "mom", "%"),
    "jolts job openings":             ("JTSJOL", "lvl", "M"),
    "federal funds rate":             ("DFEDTARU", "lvl", "%"),
}


def _key():
    return os.environ.get("FRED_API_KEY", "")


def _get(path, **params):
    r = requests.get(f"{API}/{path}", params={**params, "api_key": _key(), "file_type": "json"}, timeout=20)
    r.raise_for_status()
    return r.json()


def _fmt(v, unit, kind, series):
    if unit == "K":   # PAYEMS change is already in thousands; ICSA is in people
        return f"{round(v if kind == 'diff' else v / 1000):,}K"
    if unit == "M":   # JTSJOL is in thousands
        return f"{v / 1000:.2f}M"
    return f"{v:.2f}%" if series == "DFEDTARU" else f"{v:.1f}%"


def actual_for(title: str, released_at) -> str | None:
    """The released value for a calendar event, or None if FRED doesn't have it yet."""
    spec = SERIES.get(str(title).strip().lower())
    if not spec or not _key():
        return None
    series, kind, unit = spec
    try:
        meta = _get("series", series_id=series)["seriess"][0]
        updated = pd.Timestamp(meta["last_updated"]).tz_convert("UTC")
        if updated < pd.Timestamp(released_at) - pd.Timedelta(minutes=5):
            return None   # FRED still holds the previous release
        obs = _get("series/observations", series_id=series, sort_order="desc", limit=14)["observations"]
        vals = [float(o["value"]) for o in obs if o["value"] not in (".", "")]
        if not vals:
            return None
        if kind == "lvl":
            v = vals[0]
        elif kind == "diff":
            v = vals[0] - vals[1]
        elif kind == "mom":
            v = (vals[0] / vals[1] - 1) * 100
        else:  # yoy
            v = (vals[0] / vals[12] - 1) * 100
        return _fmt(v, unit, kind, series)
    except Exception as e:
        print(f"    [FRED] {title}: {e}")
        return None


def check_series() -> None:
    """Print every mapped series' title and last update, to verify the map."""
    for title, (series, kind, unit) in SERIES.items():
        try:
            m = _get("series", series_id=series)["seriess"][0]
            latest = actual_for(title, "2000-01-01T00:00:00+00:00")
            print(f"  ok  {title:32} {series:16} latest {latest!s:>8} | {m['title'][:55]} | updated {m['last_updated']}")
        except Exception as e:
            print(f"  ERR {title:32} {series:16} {e}")
