#!/usr/bin/env python3
"""Answers a question about a stored value in one call, every word written by this file (Kilian 2026-12-22: "this should be
instant btw you are calling one value stored on Price Targets why have you started taking forever to do simple requests").

    python3 stored_answer.py KINDS [NAMES]      e.g.  target NVDA T  |  target,stop NVDA  |  position NVDA  |  holdings  |  stats
    kinds with names:  target 12-month price profit stop position stats      without:  holdings stats sharpe return risk

"target" is the page's research target (12m), also when he says "blended" (Kilian 2026-12-22: "THE RESEARCH TARGET IS THE
BLENDED VALUE"); "12-month" is the page's 12-month target, only when he asks for it by that name. Each prints its page label.

Post the printed text unchanged: audit_gate.py prints it again at the moment of posting and lets it through with no audit when
every word matches (current()). Any added or changed word sends the post to the audit as before.

PAGE STATE (page_state()) is what Price Targets shows: the published build's own embedded data (report.html, else base.json on
live-data) whose key equals data/published_page.json, plus the live-out patch when its base is that key, applied as the page
does. runs/D/SYM/result.json is not read: an unpublished rebuild rewrites it.
NO GITHUB (the project chat): once a session has opened since the build's close, the live job's re-marks cannot be read there.
The research target (12m) never moves in session, so it is still given, against the last trade of the market feed the live job
reads (or the build's dated close when no quote is usable). The 12-month target, take-profit and stop do move, so they are
given in the past tense, at the build's close. Shares come from trades.json while it still matches book_sync.py's stamp, with
the time up to which fills are in it. Design reviewed 2026-12-22.
Shares and cost come from book.load(), which folds the page's fills first or refuses. Stats come from holdings_stats.py.
Anything missing or not matching stops with the reason and prints no answer.
Design reviewed 2026-12-22 (RULES 66). Tests: python3 plugins/thread-guard/hooks/test_stored_answer.py
"""
import csv, datetime as dt, hashlib, json, os, re, subprocess, sys, tempfile, threading, time
from zoneinfo import ZoneInfo
sys.path.append(os.path.dirname(os.path.abspath(__file__)))   # also when a project script loads this file by its path
import settings_repo
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try: import glob_args  # noqa: F401  (drops other copies' paths a two-copy glob passes)
except ImportError: pass

VAL = os.environ.get('STORED_ANSWER_VAL', '/mnt/project-files/valuation')
LOG_DIR = os.environ.get('THREAD_GUARD_LOG_DIR', '/tmp/thread-guard-log')
ANSWERS = os.path.join(LOG_DIR, 'answers')  # inside the session record, which no session may write (audit_gate.log_tamper)
REPO = settings_repo.repo()
NY = ZoneInfo('America/New_York')
FETCH_S = 3     # source: design; for all GitHub reads of one page state together (about 0.2-0.5 s each measured)
RECHECK_S = 8   # source: design; the hook has 30 s in hooks.json (10 s in sessions started before 0.3.38), past which a post would go through unchecked
COMPANY = {'APP': 'AppLovin', 'BKNG': 'Booking', 'AVGO': 'Broadcom', 'NVDA': 'Nvidia', 'AMAT': 'Applied Materials', 'INTC': 'Intel',
           'META': 'Meta', 'NFLX': 'Netflix', 'GOOGL': 'Alphabet', 'AMZN': 'Amazon', 'ABT': 'Abbott', 'T': 'AT&T', 'CRDO': 'Credo',
           'COHR': 'Coherent', 'SNOW': 'Snowflake', 'DY': 'Dycom', 'VST': 'Vistra', 'TT': 'Trane', 'BE': 'Bloom Energy'}
VALUE = {'target': ('fair_value_median', 'research target (12m)'), '12-month': ('target', '12-month target'),
         'profit': ('take_profit', 'take-profit'), 'stop': ('stop_loss', 'stop-loss')}
STATS = ('stats', 'sharpe', 'return', 'risk')
KINDS = tuple(VALUE) + ('price', 'position', 'holdings') + STATS


class Stop(RuntimeError): pass


def norm(t): return re.sub(r'\s+', ' ', t or '').strip()
def key(t): return hashlib.sha256(norm(t).encode()).hexdigest()[:12]
def now_et(): return dt.datetime.now(NY)


def _json(p):
    try:
        with open(p, encoding='utf-8') as f: return json.load(f)
    except (OSError, ValueError): return None


# ---------- what Price Targets shows ----------
def branch_file(branch, name, until):
    """A file of a branch of the settings repo as JSON, or None by the time `until`. gh first (one request), else a one-commit clone."""
    left = lambda: max(until - time.monotonic(), 0.001)  # source: a spent deadline fails at once
    try:
        r = subprocess.run(['gh', 'api', '-H', 'Accept: application/vnd.github.raw', f'repos/{REPO}/contents/{name}?ref={branch}'],
                           capture_output=True, text=True, timeout=left())
        if r.returncode == 0: return json.loads(r.stdout)
    except (OSError, subprocess.SubprocessError, ValueError): pass
    try:
        with tempfile.TemporaryDirectory() as w:
            subprocess.run(['git', 'clone', '-q', '--depth', '1', '-b', branch, f'https://github.com/{REPO}', w + '/o'], capture_output=True,
                           timeout=left(), cwd=w, env=dict(os.environ, GIT_TERMINAL_PROMPT='0'))
            return _json(f'{w}/o/{name}')
    except (OSError, subprocess.SubprocessError): return None


def build_key(d): return f"{d.get('as_of')}|{d.get('generated')}|{(d.get('live') or {}).get('time_utc')}"


def published(until):
    """The published build's embedded data, or Stop."""
    want = (_json(os.path.join(VAL, 'data', 'published_page.json')) or {}).get('key')
    if not want: raise Stop('no record of which build Price Targets was published with')
    try:
        with open(os.path.join(VAL, 'report.html'), encoding='utf-8') as f:
            m = re.search(r'<script id="data" type="application/json">(.*?)</script>', f.read(), re.S)
        d = json.loads(m.group(1).replace('<\\/', '</'))
        if build_key(d) == want: return d
    except (OSError, ValueError, AttributeError): pass
    kept = os.path.join(os.environ.get('STORED_ANSWER_KEPT') or tempfile.gettempdir(), 'thread-guard-page-' + hashlib.sha256(want.encode()).hexdigest()[:16] + '.json')   # a build's data never changes under its key
    d = _json(kept)
    if isinstance(d, dict) and build_key(d) == want: return d
    d = branch_file('live-data', 'base.json', until)
    if isinstance(d, dict) and build_key(d) == want:
        try:
            with open(f'{kept}.{os.getpid()}', 'w', encoding='utf-8') as f: json.dump(d, f)
            os.replace(f'{kept}.{os.getpid()}', kept)
        except OSError: pass
        return d
    d = (_json(os.path.join(VAL, 'data', 'published_page.json')) or {}).get('values')   # publish_check.stamp_published
    if isinstance(d, dict) and build_key(d) == want: return dict(d, values_only=True)
    raise Stop('the data of the published Price Targets build could not be read')


def _step(node, k):
    if isinstance(k, str) and k.startswith('@') and isinstance(node, list):
        return next(e for e in node if isinstance(e, dict) and e.get('symbol') == k[1:])
    return node[k]


def apply(data, patch):
    """live/patch.py apply() (the page's applyLive): deletions first, "@SYM" replaces or appends, "#order" reorders."""
    for path in patch.get('del') or []:
        node = data
        for k in path[:-1]: node = _step(node, k)
        k = path[-1]
        if isinstance(node, list) and isinstance(k, str) and k.startswith('@'):
            node[:] = [e for e in node if not (isinstance(e, dict) and e.get('symbol') == k[1:])]
        else: node.pop(k, None)
    for path, v in patch.get('set') or []:
        node = data
        for k in path[:-1]: node = _step(node, k)
        k = path[-1]
        if isinstance(node, list) and k == '#order':
            by = {e['symbol']: e for e in node}; node[:] = [by[x] for x in v if x in by]
        elif isinstance(node, list) and isinstance(k, str) and k.startswith('@'):
            i = next((i for i, e in enumerate(node) if isinstance(e, dict) and e.get('symbol') == k[1:]), None)
            if i is None: node.append(v)
            else: node[i] = v
        else: node[k] = v
    return data


def _sessions(end):
    if VAL not in sys.path: sys.path.insert(0, VAL)
    import holdings_stats
    return holdings_stats.sessions((end - dt.timedelta(days=10)).isoformat(), end.isoformat())  # source: no exchange closure lasts 10 days


def last_opened(now=None):
    """The newest session whose 9:30 AM ET open has passed."""
    t = (now or now_et()).astimezone(NY)
    return _sessions(t.date() if (t.hour, t.minute) >= (9, 30) else t.date() - dt.timedelta(days=1))[-1]  # source: NYSE opens 9:30 AM ET


def last_closed(now=None):
    t = (now or now_et()).astimezone(NY)
    return _sessions(t.date() if t.hour >= 16 else t.date() - dt.timedelta(days=1))[-1]  # source: NYSE closes 4:00 PM ET


def page_state(now=None, base=None, patch=None, closes=False):
    """({SYM: result}, as_of, {SYM: ET time of a patched price}, stale). base / patch: given by tests.
    stale: a session has opened since the build and its live patch cannot be read; raised as a Stop unless closes is set."""
    until = time.monotonic() + FETCH_S
    d = base if base is not None else published(until)
    k, as_of = build_key(d), d['as_of']
    p = patch if patch is not None else branch_file('live-out', 'patch.json', until)
    before = {r['symbol']: r.get('spot') for r in d['results']}; when, stale = {}, False
    if isinstance(p, dict) and p.get('base') == k and not d.get('values_only'):   # a patch fits only the whole build
        try: apply(d, p)
        except (KeyError, StopIteration, TypeError, AttributeError) as e: raise Stop(f'the live update did not fit the published build ({e!r})')
        at = p.get('quotes_as_of')
        for r in d['results']:
            if r.get('spot') != before.get(r['symbol']):
                if not at: raise Stop('the live update carries no quote time')
                when[r['symbol']] = dt.datetime.fromisoformat(at.replace('Z', '+00:00')).astimezone(NY)
    elif last_opened(now) > as_of:
        if not closes: raise Stop('the live update for the published build could not be read, and the market has opened since that build')
        stale = True
    return {r['symbol']: r for r in d['results']}, as_of, when, stale


def fetch_quotes(syms):
    """{SYM: live_quotes.quote()} for those that answer within FETCH_S; daemon threads, so a hung request never holds the exit."""
    if VAL not in sys.path: sys.path.insert(0, VAL)
    import live_quotes
    out = {}
    def one(s):
        try: out[s] = live_quotes.quote(s)[1]
        except Exception: pass
    ts = [threading.Thread(target=one, args=(s,), daemon=True) for s in syms]
    for t in ts: t.start()
    end = time.monotonic() + FETCH_S
    for t in ts: t.join(max(end - time.monotonic(), 0))
    return dict(out)


class Ctx:
    """What a printed answer used that is true at its stated time: the quotes and the fill time. The recheck reuses them."""
    def __init__(self, used=None):
        u = used or {}; self.fixed = used is not None
        self.quotes, self.book_at, self.offline = dict(u.get('quotes') or {}), u.get('book_at'), False
    def used(self): return dict(quotes=self.quotes, book_at=self.book_at)

    def load(self, state, syms):
        """Quotes for these names when the page's live prices cannot be read. None = no usable quote: the dated close is used.
        Usable: traded in the newest opened session, whose prior close on the feed is the build's stored close, so nothing
        re-based the price (a split) since the page's target was set."""
        if not state[3] or self.fixed: return
        need = [s for s in syms if s in state[0] and s not in self.quotes]; got = fetch_quotes(need); opened = last_opened()
        days = _sessions(dt.date.fromisoformat(opened)); prior = days[-2] if len(days) > 1 else None
        for s in need:
            q, c = got.get(s) or {}, closed_at(s, state[1]); ok = False
            try: ok = (q['date'] == opened and q['session'] == 'regular' and prior == state[1] and c is not None
                       and round(float(q['prev_close']), 2) == round(c, 2) and float(q['price']) > 0)
            except (KeyError, TypeError, ValueError): pass
            self.quotes[s] = [float(q['price']), int(q['time_utc'])] if ok else None

    def book(self):
        """Makes book_sync current, or, when only GitHub is out of reach, lets it read a trades.json that still matches its stamp."""
        if VAL not in sys.path: sys.path.insert(0, VAL)
        import book_check, book_sync
        try: book_sync.trades(); self.book_at = None; return
        except Exception as e:
            if not any(u in str(e) for u in book_check.UNREACHABLE): raise
        st = _json(os.path.join(VAL, 'data', 'book_sync.json')) or {}
        with open(os.path.join(VAL, 'data', 'trades.json'), 'rb') as f: sha = hashlib.sha256(f.read()).hexdigest()
        if not st.get('checked_at') or st.get('trades_sha256') != sha: raise Stop('the book cannot be checked against the page fills right now')
        book_sync._DONE = True; self.offline = True
        if not (self.fixed and self.book_at): self.book_at = st['checked_at']

    def fills_note(self):
        if not self.book_at: return []
        return [f"Fills entered or removed on Price Targets after {clock(dt.datetime.fromisoformat(self.book_at.replace('Z', '+00:00')).astimezone(NY))} are not in this."]


# ---------- words ----------
def money(x): return f'${x:,.2f}'
def signed(x): return ('-' if round(x, 2) < 0 else '+') + f'${abs(x):,.2f}'
def pct(x, n=1): return f'{0.0 if round(100 * x, n) == 0 else 100 * x:+.{n}f}%'
def day(iso): d = dt.date.fromisoformat(iso); return f'{d:%b} {d.day}'
def whose(s): n = COMPANY.get(s, s); return n + ("'" if n.endswith('s') else "'s")
def who(s): return f'{COMPANY[s]} ({s})' if s in COMPANY else s


def clock(t): return f"{t.hour % 12 or 12}:{t:%M} {'AM' if t.hour < 12 else 'PM'} ET on {t:%b} {t.day}"


def closed_at(sym, d):
    """The name's stored close on day d, from the daily close files."""
    for f in (os.path.join(VAL, '..', 'portfolio', 'data', f'daily_{sym}.csv'), os.path.join(VAL, 'data', f'daily_{sym}.csv')):
        try:
            with open(f, newline='') as fh:
                for r in csv.DictReader(fh):
                    if r['date'] == d: return float(r['close'])
        except (OSError, ValueError, KeyError): continue
    return None


def num(r, field, s):
    v = r.get(field)
    if isinstance(v, bool) or not isinstance(v, (int, float)): raise Stop(f'Price Targets holds no {field} for {s}')
    return float(v)


def price(state, s, ctx):
    """(price, 'at the Dec 21 close', 'on Price Targets at 10:45 AM ET on Dec 22' or, with no live page, 'at 10:45 AM ET on Dec 22')."""
    names, as_of, when, stale = state
    if s not in names: raise Stop(f'{s} is not on Price Targets')
    p = num(names[s], 'spot', s)
    if s in when: return p, 'on Price Targets at ' + clock(when[s])
    if stale and ctx.quotes.get(s):
        q, t = ctx.quotes[s]; return q, 'at ' + clock(dt.datetime.fromtimestamp(t, NY))
    c = closed_at(s, as_of)
    if c is None or round(c, 2) != round(p, 2): raise Stop(f'the stored price for {s} is not its {as_of} close, so its date is unknown')
    return p, f'at the {day(as_of)} close'


def versus(v, p):
    x = round(100 * (v / p - 1), 1)
    return 'level with' if x == 0 else f"{abs(x):.1f}% {'above' if x > 0 else 'below'}"


def value_line(kind, s, state, ctx):
    stale = state[3]
    if kind == 'price':
        if stale and not ctx.quotes.get(s): raise Stop(f'no current price for {s}: neither the live page nor the market feed could be read')
        p, at = price(state, s, ctx); return f'The last price of {who(s)} is {money(p)} {at}.'
    if stale and kind != 'target':   # re-marked in session, and the re-mark cannot be read here
        p, at = price(state, s, Ctx()); field, label = VALUE[kind]; v = num(state[0][s], field, s)
        return (f"{whose(s)} {label} was {money(v)} {at}, {versus(v, p)} that close of {money(p)}. It can move during the day, "
                "and I can't read today's update from here; Price Targets shows it.")
    p, at = price(state, s, ctx); field, label = VALUE[kind]; v = num(state[0][s], field, s)
    if stale and not ctx.quotes.get(s): return f"{whose(s)} {label} is {money(v)}, {versus(v, p)} the price of {money(p)} {at}."
    return f"{whose(s)} {label} is {money(v)}, {versus(v, p)} the last price of {money(p)} {at}."


def book_lines(kind, syms, state, ctx):
    ctx.book()
    import book
    b = book.load(); P = {p['symbol']: p for p in b['positions']}
    ctx.load(state, sorted(P))
    px = {s: price(state, s, ctx) for s in P}; val = {s: px[s][0] * P[s]['shares'] for s in P}; stocks = sum(val.values())
    total = stocks + b['cash_in_account'] + b['cash_to_deploy_external']   # review.py total_wealth
    basis = f'{money(total)} book (stocks plus cash, after the tax set aside)'
    n = lambda k: f"{k:,} share{'' if k == 1 else 's'}"
    if kind == 'holdings':
        ats = {a for _, a in px.values()}; same = f' {ats.pop()}' if len(ats) == 1 else ''
        out = [f"You hold {len(P)} name{'' if len(P) == 1 else 's'} worth {money(stocks)}{same}, {100 * stocks / total:.1f}% of the {basis}:"]
        for s in sorted(P, key=lambda s: -val[s]):
            out.append(f"- {who(s)}: {n(P[s]['shares'])}, {money(val[s])}, {100 * val[s] / total:.1f}% of the book{'' if same else ', priced ' + px[s][1]}")
        return out + ctx.fills_note()
    out = []
    for s in syms:
        if s not in P:
            if s not in state[0]: raise Stop(f'{s} is neither held nor on Price Targets')
            out.append(f'You hold no {who(s)} shares.'); continue
        cost = P[s]['cost_basis']; g = val[s] - cost
        out.append(f"You hold {n(P[s]['shares'])} of {who(s)} worth {money(val[s])} at the {'' if state[3] and not ctx.quotes.get(s) else 'last '}price of {money(px[s][0])} {px[s][1]}, "
                   f"{100 * val[s] / total:.1f}% of the {basis}. The cost basis is {money(cost)}, so the position is at {signed(g)} ({pct(g / cost)}).")
    return out + ctx.fills_note()


OFFLINE_STATS = 'import runpy, sys; sys.path.insert(0, sys.argv[1]); import book_sync; book_sync._DONE = True; p = sys.argv[2]; sys.argv = [p, "--quick", "--json"]; runpy.run_path(p, run_name="__main__")'


def stats_lines(kind, syms, ctx, o=None):
    if o is None:
        p = os.path.join(VAL, 'holdings_stats.py')
        r = subprocess.run([sys.executable, '-c', OFFLINE_STATS, VAL, p] if ctx.offline else [sys.executable, p, '--quick', '--json'],
                           capture_output=True, text=True, timeout=60)
        try: o = json.loads(r.stdout)
        except ValueError: raise Stop('holdings_stats.py gave no figures: ' + (r.stderr or r.stdout).strip()[-300:])
    if syms:
        out = []
        for s in syms:
            w = (o['names'] or {}).get(s)
            if not w: raise Stop(f'{s} was never held')
            sh = '' if w['sharpe'] is None else f", realized Sharpe {w['sharpe']:+.2f} (standard error {w['sharpe_se']:.2f})"
            out.append(f"{who(s)} has made {signed(w['gain'])} on {money(w['avg_capital'])} average money in it, a {pct(w['ret'], 2)} return{sh}, over "
                       f"{w['days']} trading day{'' if w['days'] == 1 else 's'} held through the {day(w['last'])} close.")
        return out
    i, y = o['invested'], o['spy_same_dollars']
    span = f"{i['days']} trading days, {day(o['first'])} through the {day(o['last'])} close"
    L = {'sharpe': f"Your realized Sharpe on the money in stocks is {i['sharpe']:+.2f} (standard error {i['sharpe_se']:.2f}; {span}), against {y['sharpe']:+.2f} for the same dollars in SPY.",
         'return': f"Your realized return on the money in stocks is {pct(i['ret'], 2)} ({signed(i['gain'])} on {money(i['avg_capital'])} average in stocks; {span}), against {pct(y['ret'], 2)} for the same dollars in SPY.",
         'risk': f"Your realized volatility on the money in stocks is {100 * i['vol']:.1f}% a year against {100 * y['vol']:.1f}% for the same dollars in SPY, and the largest drawdown is {signed(i['drawdown'])} ({pct(i['drawdown_pct'])} of average money in stocks; {span})."}
    return list(L.values()) if kind == 'stats' else [L[kind]]


# ---------- the answer, its record and the recheck ----------
def parse(args):
    if not args: raise Stop('say what to look up: ' + ', '.join(KINDS))
    kinds, syms = args[0].lower().split(','), [s.upper().lstrip('$') for s in args[1:]]
    bad = [k for k in kinds if k not in KINDS]
    if bad: raise Stop(f"unknown lookup {', '.join(bad)}; one of: " + ', '.join(KINDS))
    for k in kinds:
        if k in tuple(VALUE) + ('price', 'position') and not syms: raise Stop(f'{k} needs a ticker')
        if k in ('holdings', 'sharpe', 'return', 'risk') and syms: raise Stop(f'{k} takes no ticker')
    for s in syms:
        if not re.fullmatch(r'[A-Z]{1,5}', s): raise Stop(f'{s} is not a ticker')
    if any(k in STATS for k in kinds) and any(k not in STATS for k in kinds):
        raise Stop('ask for the stats and the page values in two lookups')   # they are rechecked in different ways
    return kinds, syms


def render(args, ctx):
    kinds, syms = parse(args); out, state = [], None
    if kinds[0] not in STATS:
        state = page_state(closes=True)
        if any(k in ('target', 'price') for k in kinds): ctx.load(state, syms)
    for k in kinds:
        if k in STATS: out += stats_lines(k, syms, ctx)
        elif k in ('position', 'holdings'): out += book_lines(k, syms, state, ctx)
        else: out += [value_line(k, s, state, ctx) for s in syms]
    if kinds[0] in STATS: out += ctx.fills_note()
    return '\n'.join(out)


def fingerprint(ctx):
    """What the stats are computed from: the trades (after every page fill is folded), closes, dividends, T-bill, last finished session."""
    ctx.book()
    import book_sync
    T = book_sync.trades(); h = hashlib.sha256(json.dumps([T, last_closed()], sort_keys=True).encode())
    port = os.path.join(VAL, '..', 'portfolio', 'data')
    files = [os.path.join(port, 'dividends.json'), os.path.join(VAL, 'data', 'book.json'), os.path.join(port, 'tbill_3m_weekly.csv')]
    for s in sorted({t['symbol'] for t in T} | {'SPY'}):   # every file scoring/scorecard.py closes() can take a close from
        files += [os.path.join(port, f'daily_{s}.csv'), os.path.join(VAL, 'data', f'daily_{s}.csv'), os.path.join(VAL, 'analyst_weights', 'history', f'px_{s}.csv')]
    for f in files:
        try:
            with open(f, 'rb') as fh: h.update(hashlib.sha256(fh.read()).digest())
        except OSError: h.update(b'-')
    return h.hexdigest()


def answer(args):
    stats, ctx = parse(args)[0][0] in STATS, Ctx()
    fp = fingerprint(ctx) if stats else None
    text = render(args, ctx)
    if stats and fingerprint(ctx) != fp: raise Stop('the book or the closes changed while the stats ran; run it again')
    os.makedirs(ANSWERS, exist_ok=True)
    tmp = os.path.join(ANSWERS, key(text) + f'.{os.getpid()}.tmp')
    with open(tmp, 'w', encoding='utf-8') as f: json.dump({'args': args, 'text': text, 'fingerprint': fp, 'used': ctx.used()}, f)
    os.replace(tmp, os.path.join(ANSWERS, key(text) + '.json'))
    return text


def recheck(text):
    """['pass', ''] when the text is what its lookup prints now; ['changed', new text]; [None, ''] otherwise. A quote and the
    fill time are reused as recorded: the text states each with its own time, so they stay true; the rest is read again."""
    rec = _json(os.path.join(ANSWERS, key(text) + '.json'))
    if not rec or norm(rec.get('text')) != norm(text): return [None, '']
    ctx = Ctx(rec.get('used') or {})
    if parse(rec['args'])[0][0] in STATS:
        return ['pass', ''] if fingerprint(ctx) == rec.get('fingerprint') else [None, '']
    return ['pass', ''] if norm(render(rec['args'], ctx)) == norm(text) else ['changed', answer(rec['args'])]


def current(text):
    """recheck() for the send check: in a child process with a time limit; any failure is no answer (the audit route)."""
    if not os.path.exists(os.path.join(ANSWERS, key(text) + '.json')): return None, ''
    try:
        r = subprocess.run([sys.executable, os.path.abspath(__file__), '--recheck'], input=text, capture_output=True, text=True, timeout=RECHECK_S)
        v = json.loads(r.stdout.strip().splitlines()[-1])
        return v[0], v[1]
    except (OSError, subprocess.SubprocessError, ValueError, IndexError): return None, ''


def main(argv):
    try:
        print(json.dumps(recheck(sys.stdin.read())) if argv == ['--recheck'] else answer(argv)); return 0
    except Exception as e:   # a stale book, a missing file, a changed layout: never a partial answer
        print(f'NO ANSWER: {e}', file=sys.stderr); return 1


if __name__ == '__main__': sys.exit(main(sys.argv[1:]))
