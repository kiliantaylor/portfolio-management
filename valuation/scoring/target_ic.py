"""Rank IC of our research targets (12m) against GICS-industry-relative 12-month returns, across all driver-model names
(Kilian 2026-11-16, "yes" to item 3 of the relative-peer-scoring apply plan; the live counterpart of
wrds/results/relative_peer_scoring). Research only: nothing here changes valuation.

Usage (from the valuation folder): python3 scoring/target_ic.py D   -> scoring/target_ic.json

Forecasts  every 12-month forecast whose research leg was a driver model (scoring/driver_forecasts.json, the same set the
           Price Targets scorecard scores; runs/<as_of>/<SYM>/result.json read through runs_store).
Signals    target  = published research target (12m) / spot - 1 (the blend Kilian sees);
           model   = the driver model's own target (research_leg.model_target) / spot - 1.
Outcome    log total return of the name from the forecast date's close to the horizon (Yahoo adjusted closes) minus the
           median log return of its GICS-industry peers over the same days. Peers: the top 1,000 US common stocks by market
           cap in CRSP at the newest month on file (2025-12), same 6-digit GICS industry, the name itself left out; fewer than
           5 peers -> its 4-digit industry group (as the WRDS study). Names CRSP lacks get the industry in IND_OVERRIDE.
           A peer that changed ticker is read under its new one. While a takeover offer sets a peer's price (peer_events.json:
           'from' the first bid or agreement 'until' it ended), its move is the median of the peers with no offer; before and
           after, its own (Kilian 2026-12-21: "there's still usable data from before their acquisition announcements").
Score      per forecast date with >= MIN_N names: Spearman rank IC (signal, relative return). 'Mature' = horizon reached.
           Before that, 'to date' ICs use returns from the forecast date to D: information only, not a 12m score.
Significance  12m outcomes overlap, so forecast dates within a year are not independent: about one independent cross-
           section a year. A cross-section of N names has SE(IC) ~ 1/sqrt(N-1); years to t = 2 at a true IC = (2 / (IC x
           sqrt(N-1)))^2 (more if names move together, as AI names do)."""
import concurrent.futures as cf, csv, datetime as dt, json, math, os, re, sys, time, urllib.error, urllib.request, zoneinfo
H = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
V = os.path.join(H, '..'); sys.path.insert(0, V); sys.path.append(H); import step_ok, yahoo_day
OUT = os.path.join(H, 'target_ic.json'); SIG = os.path.join(H, 'target_ic_signals.json')
EV = os.path.join(H, 'peer_events.json'); IND = os.path.join(H, 'industry_members.json'); PXD = os.path.join(H, 'industry_px')
WRDS = '/mnt/project-files/wrds/work'
MIN_N, MIN_PEERS, TOPN = 8, 5, 1000
IND_OVERRIDE = {'CRDO': '453010', 'TT': '201040', 'SPCX': '201010'}   # not CRSP common stock at 2025-12 (foreign-domiciled / listed later)
UA = {'User-Agent': 'Mozilla/5.0'}  # the long browser string gets HTTP 429 from the chart feed


def jl(p, d):
    try: return json.load(open(p))
    except Exception: return d  # caught: a saved download: fetched again


def members():
    """{'asof', 'tickers': {ticker: gind}, 'top': [ticker...]} from CRSP + Compustat GICS (built once, kept)."""
    M = step_ok.read(IND, None)
    if M: return M
    import pandas as pd
    c = pd.read_parquet(f'{WRDS}/crsp.parquet', columns=['PERMNO', 'date', 'Ticker', 'cap', 'common'])
    c = c[c.date == c.date.max()]; asof = str(c.date.max())[:10]
    s = pd.read_parquet(f'{WRDS}/sectors.parquet')[['PERMNO', 'GIND']]
    c = c[c.common & c.Ticker.notna()].merge(s, on='PERMNO', how='left')
    c = c[c.GIND.notna()].sort_values('cap', ascending=False)
    tick = {t: str(g) for t, g in zip(c.Ticker, c.GIND)}
    M = dict(asof=asof, source='CRSP monthly (common stock) + Compustat GICS, wrds/work', tickers=tick, top=list(c.Ticker[:TOPN]))
    json.dump(M, open(IND, 'w')); return M


def peers_of(sym, M):
    g = IND_OVERRIDE.get(sym) or M['tickers'].get(sym)
    if not g: return None, None, []
    top = [t for t in M['top'] if t != sym]
    p = [t for t in top if M['tickers'][t] == g]
    if len(p) >= MIN_PEERS: return g, 'industry', p
    p = [t for t in top if M['tickers'][t][:4] == g[:4]]
    return g[:4], 'industry group', p


class Px(dict):
    """{date: adjusted close} of finished sessions, with how tonight's request went: status 'ok' (answered), 'gone' (Yahoo answers
    that it has no such symbol) or 'failed' (no answer after the retries; the saved bars are all there is); last_trade = the day
    of Yahoo's own regularMarketTime."""
    status, last_trade = 'failed', None


NY = zoneinfo.ZoneInfo('America/New_York')


def finished(d, now=None):
    """Newest NYSE session on or before d whose 4:00 PM ET close has passed (source: NYSE hours; holiday list in holdings_stats)."""
    from holdings_stats import sessions
    now = now or dt.datetime.now(NY)
    e = min(d, now.date().isoformat() if now.hour >= 16 else (now.date() - dt.timedelta(days=1)).isoformat())  # source: NYSE regular close, 4:00 PM ET
    return sessions((dt.date.fromisoformat(e) - dt.timedelta(days=14)).isoformat(), e)[-1]


def bars(r, now=None):
    """({date: adjusted close}, last trade day) from one Yahoo chart answer; only sessions finished by the clock count."""
    m = r['meta']; day = lambda x: dt.datetime.fromtimestamp(x, NY).date().isoformat()
    now = now or dt.datetime.now(NY); last = finished(now.date().isoformat(), now); yahoo_day.fill(r, now)  # late in the evening Yahoo blanks the newest close
    ts = r.get('timestamp') or []; adj = ((r['indicators'].get('adjclose') or [{}])[0].get('adjclose') or []) if ts else []
    px = {day(x): a for x, a in zip(ts, adj) if a and day(x) <= last}
    trade = day(m['regularMarketTime']) if m.get('regularMarketTime') else None
    return px, trade


def yahoo(t, start):
    """Px of the adjusted daily closes from start on, saved in scoring/industry_px/<T>.json. A saved file is used again only when it
    holds the newest finished session's close (2026-12-21: a file fetched earlier the same day ended at Friday's close, every
    Friday-to-Monday return read 0 and the rank correlation crashed)."""
    os.makedirs(PXD, exist_ok=True); p = os.path.join(PXD, f'{t}.json'); c = jl(p, None) or {}
    today = dt.date.today().isoformat()
    def out(px, status, last):
        o = Px(px); o.status, o.last_trade = status, last; return o
    if c.get('status') == 'ok' and c.get('start', '9') <= start and finished(today) in c['px']: return out(c['px'], 'ok', c.get('last_trade'))
    p1 = int(dt.datetime.fromisoformat(start).replace(tzinfo=dt.timezone.utc).timestamp()) - 86400 * 7
    u = f"https://query1.finance.yahoo.com/v8/finance/chart/{t.replace('.', '-')}?period1={p1}&period2={int(time.time()) + 86400}&interval=1d"
    for k in range(3):
        try:
            px, last = bars(json.load(urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=30))['chart']['result'][0])
            if not px and c.get('px'): px = c['px']  # answered with no bars in the range: an ended security's saved series
            json.dump(dict(fetched=today, start=start, status='ok', last_trade=last, px=px), open(p, 'w')); return out(px, 'ok', last)
        except urllib.error.HTTPError as e:  # caught: tried three times; then status 'failed', named by not_read
            if e.code == 404: return out(c.get('px') or {}, 'gone', None)  # source: Yahoo's 404 "No data found, symbol may be delisted"
            time.sleep(1 + k)
        except Exception:  # caught: tried three times; then status 'failed', named by not_read
            time.sleep(1 + k)
    px = dict(c.get('px') or {})
    if px and 'status' not in c: px.pop(max(px))  # saved before 2026-12-21: its last bar may have been taken during the session
    return out(px, 'failed', None)


def close_on(px, d, cal):
    """The close that counts for date d, or None for a failed read (Kilian 2026-12-21: no old value in place of a failed read).
    cal = the exchange's sessions. The last session s on or before d: its bar; past the end of the series, the
    final close only when tonight's request was answered and the last trade is the last bar (trading ended: that is the outcome);
    a lagging answer, a failed request or a hole gives None."""
    s = max((x for x in cal if x <= d), default=None)
    if s is None or not px: return None
    if s in px: return px[s]
    end = max(px)
    if s < end: return None  # before the first bar, or a hole
    if px.status == 'gone' or (px.status == 'ok' and px.last_trade and px.last_trade <= end): return px[end]
    return None


def start_on(px, d, cal):
    """The close a return starts from: the bar of the last session on or before d itself, else None (a security that had stopped
    trading by then has no price that day; counting its final close at both ends read as a 0% move in the peer median)."""
    s = max((x for x in cal if x <= d), default=None)
    return px.get(s) if px else None


def calendar(D, start):
    """(the exchange's sessions from two weeks before start, newest finished session on or before D); raises when SPY has no close for
    it yet. Sessions come from the exchange calendar, so a blank close in a series is a hole, never a day that did not happen."""
    from holdings_stats import sessions
    spy = yahoo('SPY', start); last = finished(D)
    if last not in spy: raise RuntimeError(f'no SPY close for {last} yet: the prices to score with are not there')
    return sessions((dt.date.fromisoformat(start) - dt.timedelta(days=14)).isoformat(), last), last


def reached(end, D, last):
    """The date end has passed and its last session is finished (a weekend end counts once Friday has closed)."""
    from holdings_stats import sessions
    return end <= D and sessions((dt.date.fromisoformat(end) - dt.timedelta(days=14)).isoformat(), end)[-1] <= last


def price_notes(PX, last):
    """Names whose series stops before the last session: {'ended': {sym: last bar}, 'no_close': {sym: why}} for the record."""
    ended, bad = {}, {}
    for t, px in sorted(PX.items()):
        if not px or last in px: continue
        if close_on(px, last, [last]) is not None: ended[t] = max(px)
        else: bad[t] = 'request failed' if px.status == 'failed' else 'no bar for its last trade day'
    # Yahoo can go on drawing bars after a ticker's last trade (MSGS, last trade 2026-10-26)
    ended.update({t: px.last_trade for t, px in PX.items() if px and px.status == 'ok' and px.last_trade and px.last_trade < last and last in px})
    E = events()
    return dict(ended=ended, no_close=bad, ended_unexplained=sorted(t for t in ended if not (E.get(t) or {}).get('from')))


def _mid(xs): xs = sorted(xs); n = len(xs); return xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2


def events(): return step_ok.read(EV, {}).get('peers') or {}


def traded_as(t, E): return (E.get(t) or {}).get('to') or t


def peer_moves(PX, peers, a, b, cal, E):
    """Each peer's log move from a to b on prices its own business set. No offer in the window: its own move. An offer in it: its own
    move outside the offer period and, inside it, the median move of the peers with no offer in the window. No close of its own
    outside the offer period: left out. Any needed close unread: left out."""
    def lr(t, x, y):
        p, q = start_on(PX.get(t), x, cal), close_on(PX.get(t), y, cal)
        return math.log(q / p) if p and q else None
    offer = {t: E[t] for t in peers if (E.get(t) or {}).get('from') and E[t]['from'] <= b and not (E[t].get('until') and E[t]['until'] < a)}
    free = [t for t in peers if t not in offer]
    out = [x for x in (lr(t, a, b) for t in free) if x is not None]
    a0 = max((s for s in cal if s <= a), default=a); b0 = max((s for s in cal if s <= b), default=b)
    for t, e in offer.items():
        pre = max((s for s in cal if s < e['from']), default=None)
        post = min((s for s in cal if e.get('until') and s > e['until']), default=None)
        c = pre if pre and pre > a0 else a0; d = post if post and post < b0 else b0
        own = ([(a0, c)] if c > a0 else []) + ([(d, b0)] if d < b0 else [])
        if not own: continue
        rest = [x for x in (lr(f, c, d) for f in free) if x is not None]; mv = [lr(t, x, y) for x, y in own]
        if rest and None not in mv: out.append(sum(mv) + _mid(rest))
    return out


ASKED = os.path.join(H, 'peer_asked.json')  # {peer: {key, since, through}}: asked, and nothing to read filed through that day
DEAL_FORMS = ('8-K', '425', 'SC TO-T', 'SC 14D9', 'PREM14A', 'DEFM14A', '25-NSE', 'DEFA14A')  # the forms deal_filings.one acts on


def filers_since(since):
    """{CIK} of everyone who filed one of DEAL_FORMS after `since`: the SEC's daily lists for the days they cover, its live feed for the days after. None when
    either can't be read in full: then every company is asked. Asking all 338 one by one took 34 s a run at the SEC's 10 requests a second (2026-12-25,
    Kilian: "nah optimize everything")."""
    import market_fcf_feed as F
    def get(u):
        time.sleep(0.15); return urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': F.SEC_UA}), timeout=30).read().decode('latin1')  # source: 0.15 s as in market_fcf_feed.sec_json
    base = 'https://www.sec.gov/Archives/edgar/daily-index'
    def listed(yq): return [f"{base}/{yq[0]}/QTR{yq[1]}/{x['name']}" for x in json.loads(get(f'{base}/{yq[0]}/QTR{yq[1]}/index.json'))['directory']['item']
                            if re.fullmatch(r'form\.\d{8}\.idx', x['name'])]
    def day(u):
        got = {int(l.split('edgar/data/')[1].split('/')[0]) for l in get(u).splitlines() if l[:17].strip() in DEAL_FORMS and 'edgar/data/' in l}
        if not got: raise ValueError(f'no filing read in {u}')
        return got
    def feed(form, first):  # the feed holds about two days, newest first; 8-Ks come every day, so they show how far back it goes
        got = set(); n = 0
        while True:
            x = get(f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcurrent&type={form.replace(' ', '%20')}&owner=include&count=100&start={n}&output=atom")
            if '<feed' not in x: raise ValueError(f'no feed for {form}')
            R = re.findall(r'<title>\S.*? - .*?\((\d{10})\) \([^)]*\)</title>.*?Filed:&lt;/b&gt; (\d{4}-\d\d-\d\d)', x, re.S); got |= {int(c) for c, _ in R}
            if len(R) != x.count('<entry>'): raise ValueError(f'an entry of the {form} feed was not read')
            if any(d < first for _, d in R): return got
            if len(R) < 100:  # source: count=100 above
                if form == '8-K': raise ValueError(f'the feed does not go back to {first}')
                return got
            n += 100  # source: count=100 above
    try:
        a = dt.date.fromisoformat(since); b = dt.date.today(); Q = [(y, q) for y in range(a.year, b.year + 1) for q in (1, 2, 3, 4)]  # source: calendar quarters
        Q = [x for x in Q if (a.year, (a.month + 2) // 3) <= x <= (b.year, (b.month + 2) // 3)]  # source: calendar quarters
        L = [u for yq in Q for u in listed(yq)]; last = max(re.search(r'form\.(\d{8})', u)[1] for u in L); new = [u for u in L if re.search(r'form\.(\d{8})', u)[1] > since.replace('-', '')]
        have = {re.search(r'form\.(\d{8})', u)[1] for u in new}; d = a + dt.timedelta(1)
        while f'{d:%Y%m%d}' <= last:
            if d.weekday() < 5 and f'{d:%Y%m%d}' not in have: raise ValueError(f'no list for {d}')  # source: Monday to Friday; an SEC holiday asks everyone once
            d += dt.timedelta(1)
        first = max(since, f'{last[:4]}-{last[4:6]}-{last[6:]}'); first = (dt.date.fromisoformat(first) + dt.timedelta(1)).isoformat()
        with cf.ThreadPoolExecutor(4) as ex:  # source: 4 readers, as in deal_filings
            old = [ex.submit(day, u) for u in new]; now = [ex.submit(feed, f, first) for f in DEAL_FORMS]
            return set().union(*(j.result() for j in old + now))
    except Exception as e: print(f'SEC daily lists not read ({str(e)[:120]}): every company is asked'); return None  # caught: the full way answers instead


def deal_filings(peers, E):
    """{'unread': [...], 'failed': [...], 'no_cik': [...]}: SEC filings after the file's read_through date that can announce or close a
    takeover of a peer with no open offer, and 8-Ks that end an agreement at a peer with one. A session reads each one and adds a row, or its accession number to 'read'."""
    import hashlib, inspect, market_fcf_feed as F
    J = step_ok.read(EV, {}); seen = set(J.get('read') or []); since = J.get('read_through') or ''
    try: ciks = F.sec_ciks()
    except Exception as e: return dict(unread=[], failed=[f'SEC ticker list: {e}'], no_cik=[])  # caught: in failed, named by not_read
    code = hashlib.sha256((inspect.getsource(deal_filings) + repr(DEAL_FORMS)).encode()).hexdigest()
    def key(t):
        e = E.get(t) or {}; c = e.get('cik') or ciks.get(traded_as(t, E).replace('-', '.')); return [int(c), e.get('from'), e.get('until'), code] if c else None
    A = jl(ASKED, {}); clean = {t: A[t] for t in peers if t in A and key(t) and A[t]['key'] == key(t) and A[t]['since'] <= since}
    some = filers_since(min(r['through'] for r in clean.values())) if clean else None
    skip = {t for t in clean if some is not None and key(t)[0] not in some}  # clean when last asked, and nothing filed since that could matter
    through = (dt.datetime.now(zoneinfo.ZoneInfo('America/New_York')).date() - dt.timedelta(1)).isoformat()
    def one(t):
        e = E.get(t) or {}; c = e.get('cik') or ciks.get(traded_as(t, E).replace('-', '.'))
        if not c: return ('no_cik', t)
        if t in skip: return []
        try: r = F.sec_json(f'https://data.sec.gov/submissions/CIK{int(c):010d}.json')['filings']['recent']
        except Exception as x: return ('failed', t, f'{t}: {x}')  # caught: in failed, named by not_read after one more try
        Z = [z for z in zip(r['form'], r['filingDate'], r['items'], r['accessionNumber'], r['primaryDocument']) if z[1] > since and z[3] not in seen]
        k = {z[1] for z in Z if z[0] == '8-K' and '1.01' in z[2]}; got = []
        for f, d, i, ac, doc in Z:
            u = f"https://www.sec.gov/Archives/edgar/data/{int(c)}/{ac.replace('-', '')}/{doc}"
            if e.get('from') and not e.get('until'):  # open offer: only its termination matters (8-K item 1.02)
                if f == '8-K' and '1.02' in i: got.append(dict(peer=t, form=f, filed=d, accession=ac, url=u))
                continue
            hit = f in ('425', 'SC TO-T', 'SC 14D9', 'PREM14A', 'DEFM14A', '25-NSE') or (f == 'DEFA14A' and d in k)
            if f == '8-K' and '1.01' in i:
                try: hit = b'agreement and plan of merger' in urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': F.SEC_UA}), timeout=60).read().lower()
                except Exception: hit = True  # unread text: listed, not passed over # caught: listed as a filing to read
            if hit: got.append(dict(peer=t, form=f, filed=d, accession=ac, url=u))
        return got
    res = dict(unread=[], failed=[], no_cik=[])
    with cf.ThreadPoolExecutor(4) as ex:
        got = list(ex.map(one, peers))
    for p, x in zip(peers, got):  # a read that failed while four were asked at once is asked once more on its own
        if isinstance(x, tuple) and x[0] == 'failed':
            t = x[1]; x = one(t)
            if not isinstance(x, tuple): step_ok.recovered(f"https://data.sec.gov/submissions/CIK{int((E.get(t) or {}).get('cik') or ciks[traded_as(t, E).replace('-', '.')]):010d}.json")
        if isinstance(x, tuple): res[x[0]].append(x[-1])
        else: res['unread'] += x
        A.pop(p, None)
        if x == []: A[p] = dict(key=key(p), since=clean[p]['since'] if p in skip else since, through=through)  # one with a filing to read, or a failed read, is asked again
    with open(ASKED + '.tmp', 'w') as f: json.dump(A, f, indent=0, sort_keys=True)
    os.replace(ASKED + '.tmp', ASKED)
    return res


def spearman(x, y):
    def rk(v):
        o = sorted(range(len(v)), key=lambda i: v[i]); r = [0.0] * len(v); i = 0
        while i < len(o):
            j = i
            while j + 1 < len(o) and v[o[j + 1]] == v[o[i]]: j += 1
            for k in range(i, j + 1): r[o[k]] = (i + j) / 2
            i = j + 1
        return r
    a, b = rk(x), rk(y); n = len(a); ma, mb = sum(a) / n, sum(b) / n
    cov = sum((p - ma) * (q - mb) for p, q in zip(a, b)); va = sum((p - ma) ** 2 for p in a); vb = sum((q - mb) ** 2 for q in b)
    return cov / math.sqrt(va * vb) if va and vb else None


def signals():
    """{date|SYM: {as_of, horizon, spot, target, model_target}} for every driver-model forecast (cached; past results do not change)."""
    import runs_store
    DF = step_ok.read(os.path.join(H, 'driver_forecasts.json'), {}); S = step_ok.read(SIG, {})
    todo = [k for k, v in DF.items() if v is True and k not in S]
    def one(k):
        d, s = k.split('|'); r = runs_store.load_json(d, s, 'result.json')
        if r is None: step_ok.note(f'{s} {d}', 'result.json not found or not readable'); return k, None  # not saved: read again next time
        rl = r.get('research_leg') or {}
        return k, dict(as_of=d, symbol=s, horizon=r.get('horizon'), spot=r.get('spot'), target=r.get('target'), model_target=rl.get('model_target'))
    with cf.ThreadPoolExecutor(8) as ex:
        for k, v in ex.map(one, todo):
            if v is not None: S[k] = v
    # 2026-12-24: a later round finish or --after-targets run rewrites a past day's result.json, so the target, model target and spot come
    # from std_model_log.csv, which freezes them at the next session, wherever it has the day's row on time
    for r in csv.DictReader(open(os.path.join(H, 'std_model_log.csv'))):
        v = S.get(f"{r['run_date']}|{r['symbol']}")
        if v and r['on_time'] == '1' and r['blended_target'] and r['std_target']:
            v.update(spot=float(r['spot']), target=float(r['blended_target']), model_target=float(r['std_target']))
    json.dump(S, open(SIG, 'w'), indent=0); return S


def years_needed(ic, n): return round((2 / (ic * math.sqrt(n - 1))) ** 2, 1) if n > 1 else None


def not_read(o):
    """What tonight's run could not read: price requests and SEC takeover reads with no answer."""
    return ([f'price request failed: {t}' for t, why in (o.get('no_close') or {}).items() if why == 'request failed'] + [f'no price series: {t}' for t in o.get('no_answer') or []]
            + [f'takeover filings not read: {x}' for x in (o.get('deal_filings') or {}).get('failed') or []])


def run(D):
    M = members(); S = [v for v in signals().values() if v.get('spot') and v.get('target') and v.get('horizon')]
    syms = sorted({v['symbol'] for v in S}); start = min(v['as_of'] for v in S) if S else D
    ind = {s: peers_of(s, M) for s in syms}
    allt = sorted(set(syms) | {t for g in ind.values() for t in g[2]})
    E = events()
    with cf.ThreadPoolExecutor(4) as ex: PX = dict(zip(allt, ex.map(lambda t: yahoo(traded_as(t, E), start), allt)))
    missing = [t for t in allt if not PX.get(t)]
    cal, last = calendar(D, start); notes = price_notes(PX, last)
    if syms and not any(close_on(PX[s], last, cal) for s in syms): raise RuntimeError(f'no scored name has a close for {last}: nothing to score')
    def lr(t, a, b):
        p, q = start_on(PX.get(t), a, cal), close_on(PX.get(t), b, cal)
        return math.log(q / p) if p and q else None
    dates = {}
    for v in S: dates.setdefault(v['as_of'], []).append(v)
    rnd = lambda x: round(x, 4) if x is not None else None  # no rank spread (every name tied): no correlation
    rows = []
    for d in sorted(dates):
        pts = []
        for v in dates[d]:
            g, lvl, peers = ind[v['symbol']]
            end = min(v['horizon'], last)
            if end <= d or not peers: continue
            r = lr(v['symbol'], d, end); pr = peer_moves(PX, peers, d, end, cal, E)
            if r is None or len(pr) < MIN_PEERS: continue
            med = _mid(pr)
            mt = v.get('model_target')
            pts.append(dict(symbol=v['symbol'], industry=g, level=lvl, peers=len(pr), up_target=v['target'] / v['spot'] - 1,
                            up_model=(mt / v['spot'] - 1) if mt else None, rel=r - med))
        if len(pts) < MIN_N: continue
        mp = [p for p in pts if p['up_model'] is not None]
        rows.append(dict(date=d, horizon_end=min(x['horizon'] for x in dates[d]), mature=all(reached(x['horizon'], D, last) for x in dates[d]), n=len(pts),
                         ic_target=rnd(spearman([p['up_target'] for p in pts], [p['rel'] for p in pts])),
                         ic_model=rnd(spearman([p['up_model'] for p in mp], [p['rel'] for p in mp])) if len(mp) >= MIN_N else None,
                         names=[dict(p, up_target=round(p['up_target'], 4), up_model=round(p['up_model'], 4) if p['up_model'] is not None else None,
                                     rel=round(p['rel'], 4)) for p in pts]))
    mat = [r for r in rows if r['mature']]; td = [r for r in rows if not r['mature']]
    mean = lambda xs: (lambda v: round(sum(v) / len(v), 4) if v else None)([x for x in xs if x is not None])
    n_typ = round(sum(r['n'] for r in rows) / len(rows)) if rows else len(syms)
    out = dict(as_of=D, generated=dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ'), method=__doc__,
               industry_source=f"{M['source']}, {M['asof']}", names=syms, industries={s: dict(code=g[0], level=g[1], peers=len(g[2])) for s, g in ind.items()},
               prices_missing=missing, no_answer=[t for t in missing if PX[t].status == 'failed'], prices_through=last, **notes, deal_filings=deal_filings(sorted({t for g in ind.values() for t in g[2]}), E), no_rank_spread=[r['date'] for r in rows if r['ic_target'] is None], dates=rows,
               mature=dict(dates=len(mat), mean_ic_target=mean([r['ic_target'] for r in mat]), mean_ic_model=mean([r['ic_model'] for r in mat if r['ic_model'] is not None]),
                           first_mature=min((v['horizon'] for v in S), default=None)),
               to_date=dict(dates=len(td), mean_ic_target=mean([r['ic_target'] for r in td]), mean_ic_model=mean([r['ic_model'] for r in td if r['ic_model'] is not None]),
                            latest=td[-1]['date'] if td else None, latest_ic_target=td[-1]['ic_target'] if td else None,
                            note='returns from each forecast date to today, not 12m: information only'),
               significance=dict(names_per_date=n_typ, se_one_cross_section=round(1 / math.sqrt(n_typ - 1), 3) if n_typ > 1 else None,
                                 years_to_t2={f'{ic:.2f}': years_needed(ic, n_typ) for ic in (0.05, 0.10, 0.20, 0.30)},
                                 meaning='about one independent 12m cross-section a year (overlapping horizons); years of data needed for t = 2 if the true IC is the key'),
               benchmark=dict(wrds_relative_peer_scoring='PIT valuation legs IC 0.00-0.05 (wrds/results/relative_peer_scoring/README.md)',
                              surprise_needed='IC 0.05 on a P/E leg needs ~20% of the FY2 EPS surprise (wrds/results/surprise_needed/README.md)'))
    json.dump(out, open(OUT, 'w'), indent=1)
    return out


if __name__ == '__main__':
    sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')); import cli_words; cli_words.only('[D]')
    step_ok.watch()
    D = sys.argv[1] if len(sys.argv) > 1 else dt.date.today().isoformat()
    o = run(D)
    print(f"target IC {D}: {len(o['names'])} names, {len(o['dates'])} forecast dates; prices missing {len(o['prices_missing'])}: {o['prices_missing'][:20]}")
    print('peers whose trading ended with no row in peer_events.json:', o['ended_unexplained']); print('deal filings to read:', o['deal_filings'])
    print('industries', {s: f"{v['code']} {v['level']} {v['peers']}" for s, v in o['industries'].items()})
    print('mature', o['mature']); print('to date', o['to_date']); print('significance', o['significance'])
    for r in o['dates'][-5:]: print(r['date'], r['n'], r['ic_target'], r['ic_model'])
    step_ok.finish('target_ic', o, not_read(o))
