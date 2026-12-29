"""Analysts' EPS estimates from Yahoo, one reading a night, for the P/E legs that multiple_remark.py re-marks (Kilian card
2026-12-29 'Switch to Yahoo'; study adhoc/consensus_source_1228/FINDINGS.md). Zacks's figures (nasdaq_est.py, data/estimates) stay
for what is scored on Zacks: the two are on different bases and are never mixed in one ratio.

Store: data/yahoo_estimates/SYM.json {symbol, currency, retrieved_utc, readings: {day (New York): {fiscal year end: EPS}}}. A failed
read leaves the file as it was, so the last reading keeps its own date and multiple_remark names the legs that stand on it.
The first readings (2026-09-29 to 12-28) are the study's pull: Yahoo's figures of that day and of 7, 30, 60 and 90 days before.

Year labels: after a company reports its year, Yahoo moves the values on by one year some days before the year ends beside them
(Broadcom and Ciena, 2026-12-28). labeled() puts each value on its own year. Where the year can't be settled nothing is saved: the stock
is named as not read, and its last reading stands with its own date.

  python3 yahoo_est.py SYM ...      read these now"""
import datetime as dt, json, os, sys, time, urllib.error
from zoneinfo import ZoneInfo
import yahoo_chain as Y
HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
OUT = os.path.join(HERE, 'data', 'yahoo_estimates')
URL = 'https://query2.finance.yahoo.com/v10/finance/quoteSummary/{}?modules=earningsTrend,earningsHistory&crumb={}'
LOCAL = {'T': 'JPY', 'AS': 'EUR', 'DE': 'EUR', 'MC': 'EUR'}  # the currency each foreign listing trades in, by exchange suffix
WAITS = (0, 30, 60, 120)  # source: Claude's choice; seconds before each pass over the names Yahoo turned away (429s of 2026-12-28 cleared within minutes)
PAUSE = 0.3  # source: adhoc/consensus_source_1228/yahoo_pull.py, seconds between names; all 71 answered
SHORT = 90  # source: SEC Form 10-K, General Instruction A: 90 days, the longest time to report a year; days the window may run past the last estimated year
FASTEST = 2.0  # source: Claude's choice after seeing third_year.py's figures; EPS more than doubling counts as doubling


def path(t): return os.path.join(OUT, f'{t}.json')


def load(t):
    try:
        with open(path(t)) as f: return json.load(f)
    except FileNotFoundError: return {}


def next_year(e): return f'{int(e[:4]) + 1}{e[4:]}' if e[5:] != '02-29' else f'{int(e[:4]) + 1}-02-28'


def dated(t, cur=None):
    """{fiscal year end: EPS} of a US listing from Stock Analysis: the last year reported, this year's and next year's estimate. Raises when the
    page's figures are not in cur (Taiwan Semiconductor and Sony: Yahoo in dollars per US share, the page in home currency per home share)."""
    import re, market_fcf_feed as MF, peer_fcf_feed as PF
    h = MF._page(f'https://stockanalysis.com/stocks/{t.lower().replace(".", "-")}/forecast/'); i = h.find('table:{annual:{')
    p = PF.parse_sa(h); ends = [y['end'] for y in p['years'] if y['kind'] == 'estimate']
    if cur and p['currency'] != cur: raise ValueError(f"the page is in {p['currency']}, Yahoo in {cur}")
    ds = PF._arr(h[i:h.find('quarterly:', i)], 'dates')
    m = re.search(r'stats:\{annual:\{epsNext:\{last:([^,]+),this:([^,]+),.*?epsThis:\{last:([^,]+),this:([^,]+),', h)
    if i < 0 or not m or not ends: raise ValueError('no annual EPS on the page')
    k = ds.index(ends[0]); x = zip(ds[max(k - 1, 0):k + 2], [m[3], m[4], m[2]][0 if k else 1:])
    return {e: float(v) for e, v in x if v != 'null'}


def on(end, years):
    """The figure of `years` whose year end is `end`, a 52/53-week year's own last day included."""
    from nasdaq_est import match_period
    k = match_period(end, list(years)); return years[k] if k else None


class Unsettled(ValueError):
    """The fiscal year a Yahoo figure belongs to can't be told: the stock counts as not read, its year is never guessed."""


def labeled(first, a, second, b, day, prev, reported, sa=None):
    """{fiscal year end: EPS} from Yahoo's two years (first: a, second: b) read on day, or Unsettled. Once the first year has ended and is
    reported, its value may already be the next year's (moved on). Settled by, in this order: the last quarter reported and Stock
    Analysis's page (sa) both short of that year: not moved. That page, where a reported year stands at its actual and the next two at
    tonight's estimates: both values must lie closer to the same reading of the years. No page: the last reading had moved on already.
    The second date can be a year further on than the first's next (Toll Brothers 2026-12-29: 2026, then 2028): then a value that moved
    on fills the year between, and one that did not leaves that year without a figure."""
    nxt = next_year(first); after = next_year(nxt); gap = not on(nxt, {second: True})
    if gap and not on(after, {second: True}): raise Unsettled(f"Yahoo's two years are {first} and {second}")
    moved = False
    if first < day:
        s0, s1, s2 = (on(e, sa or {}) for e in (first, nxt, after)); page = s0 is not None and s1 is not None
        done = reported and (reported >= first or on(first, {reported: True})); short = bool(reported) and not done
        if short and s2 is None:
            if not page and on(first, prev) is not None and on(nxt, prev) is not None and abs(a - on(nxt, prev)) < abs(a - on(first, prev)):
                raise Unsettled(f'{first} is not reported by Yahoo, but its figure is closer to the next year\'s last one')
        elif page:
            two = b is not None and b == b
            if two and s2 is None: raise Unsettled(f'{first} is reported, but Stock Analysis has no estimate for {after} to check Yahoo\'s second year')
            far = [abs(a - s0) - abs(a - s1)] + ([abs(b - s1) - abs(b - s2)] if two else [])  # above 0: closer to the year after the one Yahoo dates it
            if not (all(x > 0 for x in far) or all(x < 0 for x in far)): raise Unsettled(f"Yahoo's two figures disagree on whether they moved on from {first}")
            moved = far[0] > 0
        elif on(nxt, prev) is not None and on(first, prev) is None: moved = True
        else: raise Unsettled(f'{first} has ended, and no Stock Analysis page tells whether its figure moved on')
    if gap and not moved: raise Unsettled(f'Yahoo has no figure for {nxt}: its two years are {first} and {second}')
    if moved: first, second = nxt, second if gap else next_year(second)
    return {e: v for e, v in ((first, a), (second, b)) if v is not None}


def parse(r, day, prev, sa=lambda cur: None):
    """(currency, {fiscal year end: EPS}) of one quoteSummary result; Unsettled when a year can't be told. sa(currency) is asked only once a year has ended."""
    tr = {x['period']: x for x in r['earningsTrend']['trend']}; y0, y1 = tr['0y'], tr['+1y']
    raw = lambda d: (d or {}).get('raw')
    v = lambda x: next((y for y in (raw(x['earningsEstimate'].get('avg')), raw(x['epsTrend'].get('current'))) if y is not None), None)  # Adobe 2026-12-28: the trend still held last year's figure, the estimate did not
    if v(y0) is None: raise ValueError('no estimate for this year')
    cur = y0['earningsEstimate'].get('earningsCurrency') or y0['epsTrend'].get('epsTrendCurrency')
    if not cur: raise ValueError('no currency stated')
    past = [(h.get('quarter') or {}).get('fmt') for h in (r.get('earningsHistory') or {}).get('history') or [] if (h.get('epsActual') or {}).get('raw') is not None]
    last, first = max((q for q in past if q), default=None), y0['endDate']
    return cur, labeled(first, v(y0), y1['endDate'], v(y1), day, prev, last, sa(cur) if first < day else None)


def save(t, op, crumb):
    r = Y.get(op, URL.format(t, crumb))['quoteSummary']['result'][0]
    now = dt.datetime.now(dt.timezone.utc); day = now.astimezone(ZoneInfo('America/New_York')).date().isoformat()
    d = load(t); R = d.get('readings') or {}; before = [k for k in R if k < day]
    def sa(cur):
        if '.' in t: return None
        try: return dated(t, cur)
        except Exception: return None
    cur, eps = parse(r, day, R[max(before)] if before else {}, sa)
    if d.get('currency') not in (None, cur): raise ValueError(f"currency changed from {d['currency']} to {cur}")
    R[day] = eps; os.makedirs(OUT, exist_ok=True); tmp = f'{path(t)}.{os.getpid()}.tmp'
    with open(tmp, 'w') as f: json.dump(dict(symbol=t, currency=cur, retrieved_utc=now.strftime('%Y-%m-%dT%H:%M:%SZ'), readings=dict(sorted(R.items()))), f, indent=1)
    os.replace(tmp, path(t))


def fill(ts, sleep=time.sleep):
    """Read each ticker once, one after another. Those Yahoo turns away (429) are asked again after a wait. -> {ticker: why it failed}."""
    left, bad = list(ts), {}
    for w in WAITS:
        if not left: break
        sleep(w); again = []
        try: op, crumb = Y.session()
        except Exception as e: bad.update({t: f'no session: {e}'[:120] for t in left}); continue
        for n, t in enumerate(left):
            try: save(t, op, crumb); bad.pop(t, None)
            except urllib.error.HTTPError as e:
                bad[t] = str(e)[:120]
                if e.code == 429: again = left[n:]; break  # source: HTTP 429 Too Many Requests (RFC 6585); the rest would be refused too
            except Exception as e: bad[t] = f'{type(e).__name__}: {e}'[:120]
            sleep(PAUSE)
        left = again
        bad.update({t: bad.get(t, 'not reached: HTTP 429') for t in left})
    return bad


def last_day(t): return max(load(t).get('readings') or {}, default=None)


def ntm(t, start, asof, close, near=None):
    """(EPS over the 365 days from start, day of the reading), from the last reading, or the one nearest to the day `near`. Each fiscal
    year counts by its overlap with the window. Yahoo gives two years: where the window runs past the second (January, until the year is
    reported), EPS keeps growing over the days beyond as from the first year to the second; past SHORT days, none. A US-listed company that estimates in
    another currency is turned into dollars at the close of asof, the day being marked (close: multiple_remark.close)."""
    d = load(t); R = d.get('readings') or {}
    if not R: return None, None
    D = dt.date.fromisoformat
    day = min(R, key=lambda k: (abs((D(k) - D(near)).days), k)) if near else max(R)
    t0 = D(start); t1 = t0 + dt.timedelta(days=365); tot = cov = 0
    for e, v in R[day].items():
        e = D(e); s = e - dt.timedelta(days=365); ov = (min(e, t1) - max(s, t0)).days
        if ov > 0: tot += v * ov / (e - s).days; cov += ov
    last = max(R[day], default=None)
    past = (t1 - D(last)).days if last else 365
    if past > SHORT or cov + max(past, 0) < 360: return None, day  # source: 360 as multiple_remark.ntm (a leap day or a 52-week year)
    if past > 1:  # source: a window from Jan 1 is calendar-year EPS, one day over by this count; left as it is, as in the sizes on his card (GOOGL, AMZN, META)
        b = R[day][last]; a = R[day].get(min(R[day])) if len(R[day]) > 1 else None
        g = min(b / a, FASTEST) if a and a > 0 and b > 0 else 1.0  # source: no growth rate from a loss, so EPS stays flat
        tot += b * g * past / (t1 - t0).days
    cur = d['currency']
    if '.' in t:
        if LOCAL.get(t.rsplit('.', 1)[1]) != cur: return None, day  # price and EPS in different currencies
    elif cur != 'USD': tot *= close(f'{cur}USD=X', asof, False)
    return tot, day


if __name__ == '__main__':
    if len(sys.argv) < 2: print(__doc__); sys.exit(1)
    b = fill(sys.argv[1:]); print(json.dumps(dict(failed=b, read={t: load(t)['readings'][last_day(t)] for t in sys.argv[1:] if t not in b}), indent=1)); sys.exit(bool(b))
