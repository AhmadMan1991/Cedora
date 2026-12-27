"""
Outlook card renderer — a dark, dashboard-style PNG per symbol for Telegram.

Mirrors the web dashboard's outlook card: symbol + bias pill, a bias-strength
bar, 4H/D/W chips, big price, position-in-week slider, PDH/PDL/PWH/PWL grid,
green "Above" / red "Below" scenario boxes, and an ADR usage bar. English only
(Arabic rides in the Telegram caption). Pure matplotlib — no browser needed.
"""

import io
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Rectangle, Circle

# palette (navy dashboard dark)
BG      = "#0d1b2e"
CARD    = "#11223b"
CHIP    = "#17273f"
TRACK   = "#1d2d46"
TEXT    = "#eef2f8"
MUTED   = "#8b96a9"
GREEN   = "#2fb574"
RED     = "#ef5a63"
GREENBG = "#12352b"
REDBG   = "#3a1d24"
YELLOW  = "#ffd36b"
LINE    = "#20304a"

FIGW, FIGH = 6.6, 8.3
MUT = FIGW / FIGH


def _c(bias):
    b = (bias or "").upper()
    if "BULL" in b:
        return GREEN
    if "BEAR" in b:
        return RED
    return MUTED


def _rrect(ax, x, y, w, h, fc, ec=None, lw=0, rad=0.02):
    ax.add_patch(FancyBboxPatch((x, y), w, h,
                 boxstyle=f"round,pad=0,rounding_size={rad}",
                 mutation_aspect=MUT, fc=fc, ec=ec or fc, lw=lw, zorder=2))


def render_card(o: dict) -> bytes:
    d = o.get("decimals", 2)
    def fx(v):
        if v is None:
            return "—"
        v = float(v)
        return f"{v:,.{0 if abs(v) >= 100 else min(d, 4)}f}"
    def tgts(t):
        return ",  ".join(fx(x) for x in t) if t else "open"

    b, s, lv, sc, vol = o["bias"], o["structure"], o["levels"], o["scenarios"], o["volatility"]
    norm = float(b.get("norm") or 0.0)
    bull = "BULL" in (b["label"] or "").upper()
    bias_col = _c(b["label"])

    fig = plt.figure(figsize=(FIGW, FIGH), dpi=118)
    fig.patch.set_facecolor(BG)
    ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(0, 1); ax.set_ylim(0, 1); ax.axis("off")

    L, Rr = 0.055, 0.945

    # ── header: symbol + name, bias pill + norm ──────────────────────────
    ax.text(L, 0.955, o.get("symbol", ""), color=TEXT, fontsize=25, fontweight="bold", va="top")
    ax.text(L, 0.905, o.get("name", ""), color=MUTED, fontsize=13.5, va="top")
    arrow = "▲" if bull else "▼"
    label_short = "Bullish" if bull else "Bearish" if "BEAR" in (b["label"] or "").upper() else "Neutral"
    _rrect(ax, 0.70, 0.905, 0.245, 0.058, BG, ec=bias_col, lw=1.6, rad=0.03)
    ax.text(0.822, 0.934, f"{arrow} {label_short}", color=bias_col, fontsize=15,
            fontweight="bold", ha="center", va="center")
    ax.text(Rr, 0.885, f"{norm:+.2f}", color=MUTED, fontsize=14, ha="right", va="top")

    # ── bias strength bar (from centre) ──────────────────────────────────
    by, bh = 0.855, 0.016
    _rrect(ax, L, by, Rr - L, bh, TRACK, rad=0.012)
    cx = (L + Rr) / 2
    frac = max(-1.0, min(1.0, norm))
    half = (Rr - L) / 2
    if frac >= 0:
        _rrect(ax, cx, by, frac * half, bh, GREEN, rad=0.012)
    else:
        _rrect(ax, cx + frac * half, by, -frac * half, bh, RED, rad=0.012)
    ax.add_patch(Rectangle((cx - 0.002, by - 0.004), 0.004, bh + 0.008, fc=MUTED, zorder=4))

    # ── 4H / D / W chips ─────────────────────────────────────────────────
    chips = [("4H", s.get("h4")), ("D", s.get("daily")), ("W", s.get("weekly"))]
    cw, gap = (Rr - L - 2 * 0.02) / 3, 0.02
    for i, (tf, v) in enumerate(chips):
        x = L + i * (cw + gap)
        col = _c(v)
        _rrect(ax, x, 0.775, cw, 0.052, CHIP, rad=0.022)
        vt = (v or "—").title()
        ax.text(x + cw / 2, 0.801, f"{tf} {vt}", color=col, fontsize=13.5,
                fontweight="bold", ha="center", va="center")

    # ── price ────────────────────────────────────────────────────────────
    ax.text(L, 0.712, "Price", color=MUTED, fontsize=14, va="center")
    ax.text(Rr, 0.705, fx(o.get("price")), color=TEXT, fontsize=30, fontweight="bold",
            ha="right", va="center")

    # ── position-in-week slider ──────────────────────────────────────────
    pw = lv.get("pos_in_week_pct")
    sy = 0.648
    _rrect(ax, L, sy, Rr - L, 0.012, TRACK, rad=0.01)
    if pw is not None:
        px = L + max(0.0, min(1.0, float(pw) / 100.0)) * (Rr - L)
        ax.add_patch(Circle((px, sy + 0.006), 0.014, fc=YELLOW, ec=BG, lw=1.5, zorder=5))
        ax.set_aspect("auto")
    ax.text(L, 0.612, f"Position in this week's range: {float(pw):.0f}%" if pw is not None
            else "Position in this week's range: —", color=MUTED, fontsize=12.5, va="center")

    # ── levels grid ──────────────────────────────────────────────────────
    def pair(y, l1, v1, l2, v2):
        ax.text(L, y, l1, color=MUTED, fontsize=13, va="center")
        ax.text(0.47, y, fx(v1), color=TEXT, fontsize=14.5, fontweight="bold", ha="right", va="center")
        ax.text(0.53, y, l2, color=MUTED, fontsize=13, va="center")
        ax.text(Rr, y, fx(v2), color=TEXT, fontsize=14.5, fontweight="bold", ha="right", va="center")
    ax.add_patch(Rectangle((L, 0.572), Rr - L, 0.0015, fc=LINE, zorder=1))
    pair(0.545, "PDH", lv.get("pdh"), "PDL", lv.get("pdl"))
    ax.add_patch(Rectangle((L, 0.515), Rr - L, 0.0015, fc=LINE, zorder=1))
    pair(0.488, "PWH", lv.get("pwh"), "PWL", lv.get("pwl"))
    ax.add_patch(Rectangle((L, 0.458), Rr - L, 0.0015, fc=LINE, zorder=1))

    # ── scenario boxes ───────────────────────────────────────────────────
    bt = sc.get("bull", {}).get("trigger")
    br = sc.get("bear", {}).get("trigger")
    if bt is not None:
        _rrect(ax, L, 0.378, Rr - L, 0.056, GREENBG, rad=0.02)
        ax.text(L + 0.02, 0.406, f"▲ Above {fx(bt)}  →  {tgts(sc['bull'].get('targets'))}",
                color=GREEN, fontsize=13, va="center")
    if br is not None:
        _rrect(ax, L, 0.308, Rr - L, 0.056, REDBG, rad=0.02)
        ax.text(L + 0.02, 0.336, f"▼ Below {fx(br)}  →  {tgts(sc['bear'].get('targets'))}",
                color=RED, fontsize=13, va="center")

    # ── ADR usage bar ────────────────────────────────────────────────────
    used = vol.get("used_pct")
    ay = 0.248
    _rrect(ax, L, ay, Rr - L, 0.012, TRACK, rad=0.01)
    if used is not None:
        _rrect(ax, L, ay, max(0.0, min(1.0, float(used) / 100.0)) * (Rr - L), 0.012, GREEN, rad=0.01)
    note = vol.get("note") or ""
    ax.text(L, 0.205, f"Average daily range used: {used:.0f}%." if used is not None else "ADR: —",
            color=MUTED, fontsize=12.5, va="center")
    if note:
        ax.text(L, 0.168, note, color=MUTED, fontsize=12.5, va="top", wrap=True)

    # ── footer brand ─────────────────────────────────────────────────────
    ax.text(L, 0.045, "CEDORA RADAR", color="#4f5d74", fontsize=11, fontweight="bold", va="center")
    ax.text(Rr, 0.045, "deterministic · 4H / Daily / Weekly", color="#3e4a5e", fontsize=10,
            ha="right", va="center")

    buf = io.BytesIO()
    fig.savefig(buf, format="png", facecolor=BG)
    plt.close(fig)
    buf.seek(0)
    return buf.read()
