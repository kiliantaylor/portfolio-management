"""The newest close from a Yahoo daily chart answer, for every script that reads one (Kilian 2026-12-23 "figure it out").
Late in the evening Yahoo blanks the close of the newest bar and gives it only as regularMarketPrice, stamped at the close (seen
2026-12-21 and 12-22: open, high, low and volume stay). Scripts that drop a blank close then used the day before, or had no price.
Design: adhoc/blank_close_1223/DESIGN.md. Tests: test_yahoo_day.py."""
import datetime as dt


def day(ts, meta): return dt.datetime.fromtimestamp(ts + meta.get('gmtoffset', 0), dt.timezone.utc).date().isoformat()  # the exchange's own date


def over(r, now=None):
    """(local date of the last regular trade, True once that day's session has ended)."""
    m = r['meta']; t = m.get('regularMarketTime')
    if not t: return None, False
    d = day(t, m); p = (m.get('currentTradingPeriod') or {}).get('regular') or {}; now = (now or dt.datetime.now(dt.timezone.utc)).timestamp()
    return d, bool(p.get('end')) and (now >= p['end'] if day(p['start'], m) <= d else True)


def fill(r, now=None):
    """The answer with the official close in its newest bar when Yahoo left it blank or left the row out; nothing else changes."""
    m = r['meta']; ts = r.get('timestamp') or []; d, done = over(r, now)
    if not ts or not done or not m.get('regularMarketPrice'): return r
    q = (r['indicators'].get('quote') or [{}])[0]; a = (r['indicators'].get('adjclose') or [{}])[0]; i = max(range(len(ts)), key=ts.__getitem__); last = day(ts[i], m)
    if d > last:  # the row is missing: add it with the close only
        ts.append(m['regularMarketTime']); i = len(ts) - 1
        for k in q: q[k].append(None)
        if a.get('adjclose') is not None: a['adjclose'].append(None)
    elif d < last: return r
    if 'close' in q and q['close'][i] is None: q['close'][i] = m['regularMarketPrice']
    if a.get('adjclose') is not None and a['adjclose'][i] is None: a['adjclose'][i] = m['regularMarketPrice']  # the newest close needs no adjustment
    return r


def closes(r, now=None):
    """({local date: close}, dates with a bar and no close, last trade day). The bar of a session still open is no close and counts as
    blank, except for a currency pair, which trades on after the nightly has run."""
    r = fill(r, now); m = r['meta']; ts = r.get('timestamp') or []; d, done = over(r, now); px, blank = {}, set()
    for t, c in zip(ts, r['indicators']['quote'][0].get('close') or []):
        x = day(t, m)
        if c is None or (x == d and not done and m.get('instrumentType') != 'CURRENCY'): blank.add(x)
        else: px[x] = float(c)
    return px, blank - set(px), d
