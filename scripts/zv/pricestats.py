"""'Is today's price worth it?' from our own price history (same rules as alkoholicky.cz pricestats.ts).

state["history"] keeps one point per build day with a fresh in-stock offer: [YYYY-MM-DD, lowest price in haléře].
Days without a point (no fresh offer) carry the previous price forward; days before the first point are unknown.
Per product: usual price (median of the last 90 known days), the lowest price and its latest day, how long we have
tracked it and on how many past days it was as cheap or cheaper than today. Verdict:
  kup     today <= 92 % of the usual price, or the lowest of 180 days and below 98 % of the usual price
  pockej  today >= 108 % of the usual price
  bezne   otherwise
  None    no verdict (short history, or today under half the usual price = probably another product paired)
Guard against false lows: a day under half the 180-day median is left out (wrong pairing for a day).
Only visible texts use this; nothing goes to structured data.
"""
from datetime import date, timedelta

from zv import units as U

WINDOW = 180
USUAL_DAYS = 90
MIN_KNOWN = 30


def _median(xs):
    s = sorted(xs)
    m = len(s) // 2
    return s[m] if len(s) % 2 else (s[m - 1] + s[m]) / 2


def price_stat(today, current, hist):
    """today: 'YYYY-MM-DD'; current: today's lowest price (haléře); hist: [[day, price], ...] ascending.
    Returns a dict or None when there is not enough history."""
    if not current or current <= 0:
        return None
    hist = sorted((d, p) for d, p in hist if d < today and p and p > 0)
    if not hist:
        return None
    t1 = date.fromisoformat(today)
    known = (t1 - date.fromisoformat(hist[0][0])).days
    series, i, v = [], 0, None
    for k in range(WINDOW, -1, -1):          # 180 past days + today
        d = (t1 - timedelta(days=k)).isoformat()
        while i < len(hist) and hist[i][0] <= d:
            v = hist[i][1]
            i += 1
        if d == today:
            series.append((d, current))
        elif v is not None:
            series.append((d, v))
    if known < MIN_KNOWN or len(series) < MIN_KNOWN:
        return None
    m180 = _median([p for _, p in series])
    clean = [(d, p) for d, p in series if p >= 0.5 * m180]
    from90 = (t1 - timedelta(days=USUAL_DAYS - 1)).isoformat()
    recent = [p for d, p in clean if d >= from90]
    if len(recent) < MIN_KNOWN:
        return None
    usual = round(_median(recent))
    low, low_day, high = None, "", 0
    for d, p in clean:
        if low is None or p <= low:          # the latest day at the lowest price
            low, low_day = p, d
        high = max(high, p)
    if current < 0.5 * usual:
        verdict = None
    elif (current <= 0.92 * usual or (current <= low and current < 0.98 * usual)) and high > low:
        verdict = "kup"
    elif current >= 1.08 * usual:
        verdict = "pockej"
    else:
        verdict = "bezne"
    past = [(d, p) for d, p in clean if d < today]
    cheaper = sum(1 for _, p in past if (p < current if verdict == "pockej" else p <= current))
    return {"verdict": verdict, "usual": usual, "current": current, "low": low, "low_day": low_day, "high": high,
            "known": known, "window": len(past), "cheaper": cheaper, "save": max(0, usual - current)}


def changes(hist, today, usual, current, limit=8):
    """Price ranges of the last 180 days, newest first: [(from, to, price)]. Days under half the usual price are left out."""
    start = (date.fromisoformat(today) - timedelta(days=WINDOW)).isoformat()
    pts = [(d, p) for d, p in sorted(hist) if d < today and p >= 0.5 * usual] + [(today, current)]
    runs = []
    for d, p in pts:                          # collapse equal consecutive prices into one step
        if runs and runs[-1][1] == p:
            continue
        runs.append((d, p))
    rows = []
    for j, (d, p) in enumerate(runs):
        end = (date.fromisoformat(runs[j + 1][0]) - timedelta(days=1)).isoformat() if j + 1 < len(runs) else today
        if end < start:
            continue
        rows.append((max(d, start), end, p))
    return rows[::-1][:limit]


def whole_kc(h):
    """Usual price and savings are medians, not shop prices: shown in whole crowns."""
    return U.czk(int(round(h / 100)) * 100)


def days_word(n):
    return "den" if n == 1 else "dny" if 2 <= n <= 4 else "dní"


def home_picks(rows, per_category=2, minimum=4, limit=12):
    """rows: [(stat, variant)] for products with a 'kup' verdict that may be shown as cards (in stock, with an image).
    Keeps savings of at least 10 % of the usual price, largest saving in Kč first, at most `per_category` per category.
    Returns (all qualifying, picked); picked is empty when fewer than `minimum` qualify."""
    good = sorted(((s, v) for s, v in rows if s["verdict"] == "kup" and s["save"] >= 0.1 * s["usual"]),
                  key=lambda x: (-x[0]["save"], x[1]["slug"]))
    per, picked = {}, []
    for s, v in good:
        c = (v.get("species"), v.get("category"))
        if per.get(c, 0) >= per_category:
            continue
        per[c] = per.get(c, 0) + 1
        picked.append((s, v))
        if len(picked) >= limit:
            break
    if len(good) < minimum:
        return good, []
    return good, picked
