"""Every buy and sell the Price Targets page recommended, and the book that followed all of them (Kilian 2026-12-21: "you should
also include the stats including sharpe from ALL recommended buys and sells, since I don't always do them").

    python3 rec_log.py update      add the page versions pushed since the last run to scoring/rec_log.json
    python3 rec_log.py fills       print the followed book's fills
    python3 rec_log.py sizes       sizes no order could reach on any page version so far and not yet told to Kilian (end: null while it lasts)
    python3 rec_log.py sizes --posted SYM ...   those names were told

The record. A recommendation is the page's "Trades due" line (RULES 24). The page = a build (base.json, branch live-data) plus a
patch every ~30 minutes in market hours (patch.json, branch live-out). Both branches are force-pushed, but GitHub's activity log
lists every version pushed since 2026-10-27, each readable by its id. The list is read by running the page's own nextShareTable
(report_template.html, node; page_due()) as committed at that version's time, so a later change to the page's rules never
rewrites the past; due() is the same logic in Python and supplies the holding each trade ends at (port_differs counts versions
where the two lists differ; the page's is kept).
the 11-02 swap, then shown in a box beside the table, is kept. The nightly review.json files are
not used: re-runs overwrite them. Nothing before 2026-10-27 6:18 PM ET was kept.

The followed book, follow(). Up to START it is his real book. From then only recommendations trade: each is read as the holding it
says to end at (total_after), so a repeat trades once and the book returns to the project's own size at each recommendation; a sell
never buys and a buy never sells. In a session every live version trades at the price it shows; the version standing at 9:30 AM
trades at the official open; after the close waits for the next open. A mid-session build shows the prior close, so it does not
trade (its live patch follows). A price outside the session's low-high range was a stale quote and waits for the next good one.
Same cash as the real book; a buy is cut to the shares cash covers. A sell waits out
Reg T on the followed book's own lots (regt.py: no sale of a name bought that session or the one before). A trade held up by Reg T
or a stale quote waits. If his own fills did it that day or later it stays until done (the page's share count lags his fills). If not,
the page's latest order for the name counts, and silence withdraws it. It follows what the page showed HIM: the page sizes on his holdings and says nothing about a name he does not hold, so such a
name stays until the page names it again. variants= tests that and the other choices (design reviewed 2026-12-21, RULES 66).
followed() runs holdings_stats.build() on these fills, so every formula is the real book's. gap standard error = s.d. of the daily
dollar difference x sqrt(days). Used by holdings_stats.py. Tests: python3 test_rec_log.py"""
import concurrent.futures as cf, copy, csv, datetime as dt, json, math, os, re, subprocess, sys, urllib.request, zoneinfo
HERE = os.path.dirname(os.path.abspath(__file__)); LOG = os.path.join(HERE, 'scoring', 'rec_log.json')
sys.path.append(HERE); import settings_repo
REPO = settings_repo.repo(); NY = zoneinfo.ZoneInfo('America/New_York')
START = '2026-10-27'  # the first recorded version is after this session's close
OPEN, CLOSE = 570, 960  # 9:30 AM, 4:00 PM ET in minutes; NYSE 1:00 PM closes (nyse.com holiday calendar)
VARIANTS = ('next_price', 'share_count', 'open_only', 'drop', 'his_names', 'no_lock', 'page_count')
EARLY = {'2026-11-27': 780, '2026-12-24': 780, '2027-11-26': 780}
R_KEYS = ('symbol', 'spot', 'as_of', 'review', 'decider', 'target', 'req_return')
TOP = ('as_of', 'generated', 'live', 'portfolio', 'swap_test', 'live_swaps')


# ---- the page's due list
def slim(j):
    return {**{k: j.get(k) for k in TOP}, 'results': [{k: r[k] for k in R_KEYS if k in r} for r in j['results']]}


def base_key(j):
    return f"{j.get('as_of')}|{j.get('generated')}|{(j.get('live') or {}).get('time_utc')}"


def apply(data, patch):
    """live/patch.py apply() on the fields slim() keeps."""
    ok = lambda p: p[0] in TOP or p[0] == 'results' and (len(p) < 3 or p[2] in R_KEYS)  # source: live/patch.py path format, results / @name / field
    sym = lambda n, k: isinstance(n, list) and isinstance(k, str) and k[:1] == '@'
    def at(path):
        n = data
        for k in path[:-1]: n = next(e for e in n if e['symbol'] == k[1:]) if sym(n, k) else n[k]
        return n, path[-1]
    for p in filter(ok, patch['del']):
        n, k = at(p)
        if sym(n, k): n[:] = [e for e in n if e['symbol'] != k[1:]]
        else: n.pop(k, None)
    for p, v in patch['set']:
        if not ok(p): continue
        n, k = at(p)
        if k == '#order' and isinstance(n, list): by = {e['symbol']: e for e in n}; n[:] = [by[x] for x in v if x in by]
        elif sym(n, k):
            i = next((i for i, e in enumerate(n) if e['symbol'] == k[1:]), None)
            if i is None: n.append(v)
            else: n[i] = v
        else: n[k] = v
    return data


def swap_price(D):
    """{name: price} of the swap's new name, which has no row of its own on the page until it is researched there."""
    L = D.get('live_swaps'); S = L if L and not L.get('failed') and L.get('checked') else D.get('swap_test') or {}; W = S.get('swap') or {}
    p = ((S.get('checked') or {}).get(W.get('buy')) or {}).get('price') or W.get('price')
    return {W['buy']: p} if W.get('buy') and p else {}


def due(D):
    """[[symbol, shares (+ buy, - sell), holding after]] as the page's "Trades due" line lists them."""
    L = D.get('live_swaps'); S = L if L and not L.get('failed') and L.get('checked') else D.get('swap_test') or {}
    R = {r['symbol']: r for r in D['results']}; rows = [r for r in D['results'] if r.get('review')]; held = {r['symbol'] for r in rows}
    def above_entry(s):
        r = R.get(s) or {}
        return bool(r.get('target') and r.get('req_return') is not None and r['spot'] > r['target'] / (1 + r['req_return']))
    W = S.get('swap') if (S.get('swap') or {}).get('buy') else None
    if W and above_entry(W['buy']): W = None
    out = []
    for r in rows:
        s, v = r['symbol'], r['review']; m = (r.get('decider') or v.get('decider') or {}).get('marginal')
        if W and W.get('sell') == s: out.append([s, -v['shares'], 0]); continue
        if not m: continue
        a, t = (m.get('add') or [{}])[0], (m.get('trim') or [{}])[0]
        staged = not m.get('adds_hold') and m.get('staged_after') and m['staged_after'] > D['as_of']
        if a.get('now') and not staged: out.append([s, a['shares'], a['total_after']])
        if t.get('now') and not m.get('zero_target_hold'): out.append([s, -t['shares'], t['total_after']])
    if W and W['buy'] not in held: out.append([W['buy'], W['buy_shares'], W['buy_shares']])  # already bought: the held row speaks for it
    P = D.get('portfolio') or {}; N = P.get('shares') or {}; cap = P.get('max_positions') or 0
    slots = cap - len(held - {(W or {}).get('sell')}) - (1 if W and not W.get('sell') else 0) if cap else 10 ** 9
    for s in sorted((s for s in N if N[s] > 0 and s not in held and s != (W or {}).get('buy')), key=lambda s: -N[s] * ((R.get(s) or {}).get('spot') or 0)):
        if above_entry(s) or slots <= 0: continue
        slots -= 1; out.append([s, N[s], N[s]])
    return out



JS = r"""const fs=require('fs'),vm=require('vm');const [tpl,V]=JSON.parse(fs.readFileSync(0,'utf8'));
const grab=n=>{const i=tpl.indexOf('function '+n+'(');if(i<0)throw Error('no '+n+' in the page');return tpl.slice(i,tpl.indexOf('\n}\n',i)+3)};
const run=new vm.Script((tpl.includes('swapSrc(')?grab('swapSrc'):'')+grab('nextShareTable')+';nextShareTable(D.results.filter(r=>r.review))');
const G={Math,Object,Number,String,Infinity,isNaN,isFinite,Date,JSON,Array,Set,Map,Boolean,RegExp,parseFloat,parseInt,undefined,esc:x=>String(x??''),f2:x=>typeof x==='number'?x.toFixed(2):'-'};
process.stdout.write(JSON.stringify(V.map(D=>{const o={...G,D},c=vm.createContext(new Proxy(o,{has:()=>true,get:(t,k)=>k in t?t[k]:typeof k==='symbol'?undefined:()=>''}));
const h=run.runInContext(c);if(!h)return [];const m=/Trades due[^<]*<\/b>(.*?)<\/p>/s.exec(h);if(!m)throw Error('no Trades due line');
return [...m[1].matchAll(/<b class="(?:pos|neg)">(buy|sell)(?: all)? (\d+) ([A-Z.]+)/g)].map(x=>[x[3],(x[1]==='buy'?1:-1)*x[2]])})))"""


def templates(since, first):
    """[(epoch, revision)] of the page's script, oldest first: the one in force at `since` (first), then each commit after it."""
    git = ['git', '-C', os.path.join(HERE, '..'), '-c', 'safe.directory=*', 'log', '--format=%ct %h']
    p = subprocess.run(git + ([f'--since={since}'] if first else []) + ['--', 'valuation/report_template.html'], capture_output=True, text=True, timeout=300)
    if p.returncode: raise RuntimeError(f"cannot read the page's history: {p.stderr[-200:]}")  # source: length of the error text printed
    got = sorted((int(a), b) for a, b in (l.split() for l in p.stdout.splitlines()))
    return ([(0, first)] if first else []) + got


def template_at(revs, t):
    e = dt.datetime.fromisoformat(t.replace('Z', '+00:00')).timestamp()
    return max((r for r in revs if r[0] <= e), default=revs[0])[1]


def script(rev):
    p = subprocess.run(['git', '-C', os.path.join(HERE, '..'), '-c', 'safe.directory=*', 'show', f'{rev}:valuation/report_template.html'], capture_output=True, timeout=60)
    if p.returncode: raise RuntimeError(f'cannot read the page script at {rev}')
    return p.stdout.decode()


def page_due(Ds, tpl):
    """due() for each page version, but with the names and share counts the page's own script lists. Raises if it cannot run."""
    if not Ds: return []
    p = subprocess.run(['node', '-e', JS], input=json.dumps([tpl, Ds]), capture_output=True, text=True, timeout=120)
    if p.returncode: raise RuntimeError(f"the page's trade list did not run: {p.stderr.strip()[-300:]}")  # source: length of the error text printed
    out = []
    for D, J in zip(Ds, json.loads(p.stdout)):
        after = {(s, n): a for s, n, a in due(D)}; held = {r['symbol']: r['review'].get('shares') or 0 for r in D['results'] if r.get('review')}
        out.append([[s, n, after.get((s, n), max(held.get(s, 0) + n, 0))] for s, n in J if n > 0 and s not in held or s in held])
    return out


# ---- the record
def _gh(path, raw=False):
    for i in range(3):
        p = subprocess.run(['gh', 'api'] + (['-H', 'Accept: application/vnd.github.raw'] if raw else ['-i']) + [path], capture_output=True, timeout=60)
        if p.returncode == 0: return p.stdout if raw else p.stdout.decode().replace('\r', '')
    raise RuntimeError(f'cannot read {path}: {p.stderr.decode()[-200:]}')  # source: length of the error text printed


def pushes(branch, since):
    """[(time, id)] pushed to a branch after a time, oldest first."""
    out, url = [], f'repos/{REPO}/activity?ref=refs/heads/{branch}&per_page=100'
    while url:
        head, body = _gh(url).split('\n\n', 1); A = json.loads(body); out += [(a['timestamp'], a['after']) for a in A]
        m = re.search(r'<https://api.github.com/([^>]+)>; rel="next"', head); url = m.group(1) if m and A[-1]['timestamp'] > since else None
    return sorted(x for x in out if x[0] > since and set(x[1]) != {'0'})


def load():
    return json.load(open(LOG)) if os.path.exists(LOG) else dict(bases={}, seen={'live-data': '', 'live-out': ''}, rows=[], closes={})


def save(L):
    head = {k: v for k, v in L.items() if k != 'rows'}
    s = json.dumps(head)[:-1] + ', "rows": [\n' + ',\n'.join(json.dumps(r) for r in L['rows']) + '\n]}\n'
    json.loads(s); tmp = f'{LOG}.{os.getpid()}.tmp'; open(tmp, 'w').write(s); os.replace(tmp, LOG)


def update(read=None):
    """Add new versions. A row = [time, 'live' | 'build', due list, {symbol: price}, {symbol: shares the page had him holding}]; prices of every name due so far."""
    read = read or (lambda sha, f: _gh(f'repos/{REPO}/contents/{f}?ref={sha}', raw=True))
    L = load(); B, P = pushes('live-data', L['seen']['live-data']), pushes('live-out', L['seen']['live-out'])
    if not B and not P: return L
    with cf.ThreadPoolExecutor(8) as ex:
        nb = list(ex.map(lambda x: slim(json.loads(read(x[1], 'base.json'))), B)); np = list(ex.map(lambda x: json.loads(read(x[1], 'patch.json')), P))
    cache = {sha: j for (_, sha), j in zip(B, nb)}
    for (t, sha), j in zip(B, nb): L['bases'].setdefault(base_key(j), []).append([t, sha])
    new = [(t, 'build', j) for (t, _), j in zip(B, nb)]
    for (t, sha), p in zip(P, np):
        V = L['bases'].get(p['base'])
        if not V: raise RuntimeError(f"page version {p['version']}: its build {p['base']} is not on record")
        err = None
        for _, b in [v for v in V if v[0] <= t][::-1] + V:  # newest build pushed before the patch; a build can be pushed twice
            if b not in cache: cache[b] = slim(json.loads(read(b, 'base.json')))
            try: new.append((p['version'], 'live', apply(copy.deepcopy(cache[b]), p))); err = None; break
            except (KeyError, StopIteration, TypeError) as e: err = e
        if err: raise RuntimeError(f"page version {p['version']} does not apply to its build: {err!r}")
    names = set().union(*(r[3] for r in L['rows'])) if L['rows'] else set()
    new.sort(key=lambda x: x[0]); revs = templates(L['rows'][-1][0] if L['rows'] else '', L.get('script')); at = [template_at(revs, t) for t, _, _ in new]; J = [None] * len(new)
    for v in sorted(set(at)):
        k = [i for i, x in enumerate(at) if x == v]
        for i, o in zip(k, page_due([new[i][2] for i in k], script(v))): J[i] = o
    L['script'] = at[-1]
    L['port_differs'] = L.get('port_differs', 0) + sum(sorted(x[:2] for x in a) != sorted(x[:2] for x in due(D)) for a, (_, _, D) in zip(J, new))
    for (t, kind, D), o in zip(new, J):
        names |= {x[0] for x in o}; px = {**swap_price(D), **{r['symbol']: r['spot'] for r in D['results'] if r['symbol'] in names and r.get('spot')}}
        h = {r['symbol']: r['review']['shares'] for r in D['results'] if r.get('review')}
        if not L['rows'] or L['rows'][-1][1:] != [kind, o, px, h]: L['rows'].append([t, kind, o, px, h])
    L['rows'].sort(key=lambda r: r[0])
    L['size_flags'] = size_flags(L.get('size_flags') or [], [(t, D, o) for (t, _, D), o in zip(new, J)], L.get('size_told') or {})
    for b, x in (('live-data', B), ('live-out', P)):
        if x: L['seen'][b] = x[-1][0]
    save(L); return L


def _ny(t):
    return dt.datetime.fromisoformat(t.replace('Z', '+00:00')).astimezone(NY)


def size_flags(F, new, told_on={}):
    """F brought up to date with page versions just added, whoever added them: a list of spells, each a size no order could reach
    (rules_check.page_sizes): symbol, first and last version seen so, why at the last, told (to Kilian) and end = None while it lasts, else
    [version, 'orders can reach it' | 'no longer sized']. new = [(time, page data, the trades that version lists, page_due())]: a version that
    sells the name in full (a swap, the close's or the price update's, whichever the page shows) judges nothing. A spell leaves once it is told and over.
    told_on = {symbol: New York date it was last told}: a name back out of reach later that day waits (hold) until the day
    is over (Nvidia, 2026-12-23: three spells in 31 minutes) and is told then if it still lasts. A cause that is not known is always told, also when a told spell turns into it."""
    import rules_check
    F = copy.deepcopy(F)
    for t, D, o in new:
        now = rules_check.page_sizes(D, {s for s, n, after in o if n < 0 and not after}); open_ = {x['symbol']: x for x in F if not x['end']}
        for s, x in open_.items():
            if s not in now: x['end'] = [t, 'no longer sized']
            elif now[s] == 'reached': x['end'] = [t, 'orders can reach it']
        for s, v in now.items():
            if not isinstance(v, dict): continue
            if s not in open_: F.append(dict(symbol=s, first=t, told=False, hold=told_on.get(s) if _ny(t).strftime('%Y-%m-%d') == told_on.get(s) else None, end=None)); open_[s] = F[-1]
            x = open_[s]
            if 'cause not known' in v['why'] and 'cause not known' not in x.get('why', ''): x.update(told=False, hold=None)
            x.update(last=t, why=v['why'])
    return [x for x in F if not ((x['told'] or x['hold']) and x['end'])]


def told(names):
    """Those names' sizes were reported to Kilian; a name with nothing on the list is passed over."""
    L = load(); F = L.get('size_flags') or []
    for x in F: x['told'] |= x['symbol'] in names
    L['size_told'] = {**L.get('size_told', {}), **{s: dt.datetime.now(NY).strftime('%Y-%m-%d') for s in names}}
    L['size_flags'] = [x for x in F if not (x['told'] and x['end'])]; save(L)


def untold():
    """One entry a name for the spells not yet told to Kilian: first and last version seen so, spells (how many), and why and end of the newest.
    Times are New York time. Reads the versions pushed up to now first."""
    et = lambda t: _ny(t).strftime('%Y-%m-%d %H:%M ET'); N = {}
    for x in update().get('size_flags') or []:
        if not x['told'] and (x['hold'] or '') < dt.datetime.now(NY).strftime('%Y-%m-%d'): N.setdefault(x['symbol'], []).append(x)
    return [dict(symbol=s, first=et(X[0]['first']), last=et(X[-1]['last']), spells=len(X), why=X[-1]['why'],
                 end=X[-1]['end'] and [et(X[-1]['end'][0]), X[-1]['end'][1]]) for s, X in N.items()]


# ---- the followed book
def bars(sym, L=None):
    """{date: [open, high, low, close]} from the project's daily files; a file that stops short is filled from Yahoo and kept in the record."""
    b = {}
    for d in (os.path.join(HERE, 'data'), os.path.join(HERE, '..', 'portfolio', 'data')):
        f = os.path.join(d, f'daily_{sym}.csv')
        if os.path.exists(f):
            for r in csv.DictReader(open(f)):
                if all(r.get(k) for k in ('open', 'high', 'low', 'close')): b[r['date']] = [float(r[k]) for k in ('open', 'high', 'low', 'close')]
    b.update({d: v for d, v in ((L or {}).get('closes') or {}).get(sym, {}).items() if d not in b})
    return b


def yahoo(sym, last):
    """{date: [open, high, low, close]} START..last, from Yahoo's daily chart feed; last must be a finished session."""
    t0, t1 = (int(dt.datetime.fromisoformat(d).replace(tzinfo=NY).timestamp()) for d in (START, last))
    u = f'https://query1.finance.yahoo.com/v8/finance/chart/{sym}?period1={t0}&period2={t1 + 86400}&interval=1d'  # source: seconds in a day, so the last session is included
    import yahoo_day; r = yahoo_day.fill(json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0'}), timeout=20).read())['chart']['result'][0])  # late in the evening Yahoo blanks the newest close
    q = r['indicators']['quote'][0]; Q = [q[k] for k in ('open', 'high', 'low', 'close')]
    return {dt.datetime.fromtimestamp(ts, NY).strftime('%Y-%m-%d'): [round(v[i], 5) for v in Q] for i, ts in enumerate(r['timestamp']) if all(v[i] is not None for v in Q)}


def fill_bars(L, names, last):
    """Bars per name, from Yahoo for a recommended name whose file ends before the last session (kept in the record)."""
    B = {}
    for s in names:
        B[s] = bars(s, L)
        if last not in B[s]:
            L.setdefault('closes', {})[s] = {d: v for d, v in yahoo(s, last).items() if d <= last}; save(L); B[s] = bars(s, L)
            if last not in B[s]: raise RuntimeError(f'no price for {s} on {last}')
    return B

def follow(rows, real, B, days, cash_on, variant=None):
    """(fills, notes). real: his fills; B: bars; days: sessions; cash_on(day) = money put in up to that day. The followed book's
    own fills only: START and earlier are his. variant: None, or one of
      next_price  fill at the next version's price          share_count  trade the shares named once per recommendation
      open_only   act once a day at the open                drop         sell a name he does not hold when it stops being due
      his_names   leave out names he never held             no_lock     sells never wait out Reg T
      page_count  he did a held-up order only once the page's own share count shows it"""
    import regt
    pre = [t for t in real if t['date'] <= START]; pos, lots, spent = {}, {}, 0.0; out, note = [], dict(cut=[], stale=set(), blocked=set()); wait = {}  # wait: name -> (held-up order, shares the page had him holding then)
    his = lambda s, d: sum((1 if t['side'] == 'buy' else -1) * t['shares'] for t in real if t['symbol'] == s and t['date'] <= d)
    ever = {t['symbol'] for t in real}
    def book(d, s, n, p):
        nonlocal spent
        spent += n * p; pos[s] = pos.get(s, 0) + n; l = lots.setdefault(s, [])
        if n > 0: l.append(dict(date=d, shares=n)); return
        n = -n
        while n: k = min(n, l[0]['shares']); l[0]['shares'] -= k; n -= k; l[0]['shares'] or l.pop(0)
    for t in sorted(pre, key=lambda t: t['date']):
        n = t['shares'] if t['side'] == 'buy' else -t['shares']; book(t['date'], t['symbol'], n, 0.0 if t.get('funding') == 'external' else t['price'])
    done = set()  # share_count: recommendations already traded and still showing
    def act(d, now, o, price, held):
        o = [x for x in o if variant != 'his_names' or x[0] in ever]
        # a held-up order: kept once he did it (his fills through today, since the page's share count lags them, and what it lists on
        # the old count is out of date); else the page's latest word counts, and silence withdraws it
        due = {x[0] for x in o}; count = lambda s: held.get(s, 0) if variant == 'page_count' else his(s, d)
        kept = {s: w for s, w in wait.items() if (count(s) - w[1]) * w[0][1] > 0 and (s not in due or held.get(s, 0) != count(s))}
        wait.clear(); o = [x for x in o if x[0] not in kept] + [w[0] for w in kept.values()]
        def hold(s, n, after): wait[s] = kept.get(s) or ([s, n, after], held.get(s, 0))
        done.intersection_update({(s, n > 0) for s, n, _ in o})
        if variant == 'drop':
            buy = {s for s, n, _ in o if n > 0}
            o = o + [[s, -k, 0] for s, k in pos.items() if k and s not in buy and not his(s, d) and s not in {x[0] for x in o}]
        for s, n, after in sorted(o, key=lambda x: x[1] > 0):
            have = pos.get(s, 0)
            if variant == 'share_count' and (s, n > 0) in done: continue
            want = (n if n > 0 else -min(-n, have)) if variant == 'share_count' else max(after - have, 0) if n > 0 else min(after - have, 0)
            if not want: continue
            p = price(s)
            if p is None: note['stale'].add((d, s)); hold(s, n, after); continue
            if variant != 'no_lock' and want < 0 and regt.sellable_from(lots.get(s), d): note['blocked'].add((d, s)); hold(s, n, after); continue
            if want > 0:
                k = min(want, int((cash_on(d) - spent + 1e-9) // p))
                if k < want: note['cut'].append((d, s, want, max(k, 0)))
                if k <= 0: continue
                want = k
            book(d, s, want, p); done.add((s, n > 0))
            out.append(dict(date=d, time=now, symbol=s, side='buy' if want > 0 else 'sell', shares=abs(want), price=p))
    at = [(dt.datetime.fromisoformat(r[0].replace('Z', '+00:00')).astimezone(NY), r) for r in rows]; at = [(t.strftime('%Y-%m-%d'), t.hour * 60 + t.minute, r) for t, r in at]  # source: minutes in an hour
    for d in days:
        if d <= START: continue
        day = lambda s: B[s].get(d)
        def good(s, p): b = day(s); return p if p and b and b[2] - 0.005 <= p <= b[1] + 0.005 else None  # source: half a cent, the rounding of the daily price files
        st = [r for x, m, r in at if (x, m) < (d, OPEN)]
        if st: act(d, OPEN, st[-1][2], lambda s: day(s)[0] if day(s) else None, st[-1][4])
        if variant == 'open_only': continue
        V = [(m, r) for x, m, r in at if x == d and OPEN <= m < EARLY.get(d, CLOSE) and r[1] == 'live']
        for i, (m, r) in enumerate(V):
            if variant != 'next_price': act(d, m, r[2], lambda s: good(s, r[3].get(s)), r[4]); continue
            nx = V[i + 1] if i + 1 < len(V) else None
            act(d, nx[0] if nx else CLOSE, r[2], lambda s: good(s, nx[1][3][s]) if nx and s in nx[1][3] else day(s)[3] if day(s) else None, r[4])  # no price in it: the close
    return out, note


def setup(last=None):
    """What every rule variant shares: the record (brought up to date first), his fills, bars, sessions, cash."""
    import holdings_stats as H, book, book_sync
    try: L = update(); L['behind'] = None
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as e: L = load(); L['behind'] = str(e)
    if not L['rows']: raise H.Stop('no recommendations on record')
    real = book_sync.trades(); B = json.load(open(os.path.join(HERE, 'data', 'book.json')))
    last = last or max(bars('SPY')); days = H.sessions(START, last)
    names = {x[0] for r in L['rows'] for x in r[2]} | {t['symbol'] for t in real if t['date'] <= START and t.get('funding') != 'external'}
    P = fill_bars(L, sorted(names), last)
    ext = max(B.get('external_cash_date') or '2026-10-07', days[0]) if B.get('external_cash') else None  # default: scorecard.DEFAULT_EXTERNAL_DATE
    flows = book.flow_days(B, lambda d: next((x for x in days if x >= d), None), lambda d: next((x for x in days if x > d), None))
    cash = lambda d: float(B['starting_cash']) + float(B.get('external_cash') or 0) * bool(ext and ext <= d) + sum(v for k, v in flows.items() if k and k <= d)
    return L, real, P, days, cash


def fills(S, variant=None):
    L, real, P, days, cash = S; F, note = follow(L['rows'], real, P, days, cash, variant)
    return [t for t in real if t['date'] <= START] + F, note


def paid(sym, since, until):
    """Ex-dates of dividends since < ex-date <= until, from Yahoo (for a name the project's dividend file does not carry)."""
    t0, t1 = (int(dt.datetime.fromisoformat(d).replace(tzinfo=NY).timestamp()) for d in (since, until))
    u = f'https://query1.finance.yahoo.com/v8/finance/chart/{sym}?period1={t0}&period2={t1 + 86400}&interval=1d&events=div'  # source: seconds in a day, so the last session is included
    r = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0'}), timeout=20).read())['chart']['result'][0]
    ex = [dt.datetime.fromtimestamp(v['date'], NY).strftime('%Y-%m-%d') for v in ((r.get('events') or {}).get('dividends') or {}).values()]
    return [d for d in ex if since < d <= until]


def followed(a, real, variants=VARIANTS):
    """The followed book through holdings_stats.build(), and both books from the record's first session on. flips: the variants
    under which the other book has the higher Sharpe or gain, or the followed book's sign changes."""
    import argparse, functools, holdings_stats as H, book, book_sync, scorecard as SC
    S = setup(real['last']); L, _, P = S[:3]; t0, c0, s0 = book_sync.trades, SC.closes, H.splits; F, note = fills(S); alt = {v: fills(S, v)[0] for v in variants}
    keep = lambda v: {k: v[k] for k in ('invested', 'whole_book', 'names', 'daily', 'held')}
    tax = lambda: (lambda b: dict(realized=round(sum(x['gain'] for x in b['realized']), 2), tax=b['tax_set_aside']))(book.load())
    since = argparse.Namespace(**{**vars(a), 'frm': max(a.frm or '', H.sessions(START, real['last'])[1])})
    carried = json.load(open(os.path.join(HERE, '..', 'portfolio', 'data', 'dividends.json')))
    for s in {t['symbol'] for X in [F, *alt.values()] for t in X if t.get('funding') != 'external'} - set(carried):
        ex = paid(s, min(t['date'] for X in [F, *alt.values()] for t in X if t['symbol'] == s), real['last'])
        if ex: raise H.Stop(f'{s} went ex-dividend on {ex} and the dividend file does not carry it: add it')
    def books(X):
        book_sync.trades = lambda: X
        return dict(keep(H.build(since)), **tax())
    try:
        H.splits = functools.lru_cache(None)(lambda s, d: s0(s, d))
        o = dict(since=since.frm, real=books(t0()))
        SC.closes = lambda s: c0(s) if real['last'] in c0(s) or s not in P else {**c0(s), **{d: v[3] for d, v in P[s].items()}}
        o['book'] = books(F); o['all'] = keep(H.build(a)); o['variants'] = {v: books(X) for v, X in alt.items()}
    finally: book_sync.trades, SC.closes, H.splits = t0, c0, s0
    def gap(x):
        g = [u['gain'] - w['gain'] for u, w in zip(x['daily'], o['real']['daily'])]; n = len(g); m = sum(g) / n
        x.update(gap=sum(g), gap_se=math.sqrt(sum((z - m) ** 2 for z in g) / (n - 1) * n) if n > 1 else None)
    for x in (o['book'], *o['variants'].values()): gap(x)
    R = o['real']['invested']; read = lambda x: [(I['sharpe'] > R['sharpe'], I['sharpe'] > 0, I['gain'] > R['gain'], I['gain'] > 0) for I in [x['invested']]][0]
    own = lambda X: [t for t in X if t['date'] > START]
    for v, X in alt.items(): o['variants'][v]['trades'] = len(own(X))
    o.update(flips=[v for v, x in o['variants'].items() if read(x) != read(o['book'])], fills=own(F), real_fills=len(own(t0())),
             silent={s: w['gain'] for s, w in o['book']['names'].items() if s in o['book']['held'] and s not in o['real']['held']},
             cut=note['cut'], stale=len(note['stale']), blocked=len(note['blocked']), through=L['rows'][-1][0], port_differs=L.get('port_differs', 0), behind=L['behind'])
    return o


def show(o, full=False):
    p = lambda v: 'n/a' if v is None else f'{v:+.2%}'; f = lambda v: 'n/a' if v is None else f'{v:+.2f}'
    A, B = o['book'], o['real']; I, J = A['invested'], B['invested']
    print(f"\nFOLLOWED BOOK: every buy and sell the page recommended, against the real book, {o['since']} on ({I['days']} trading days; identical before, no record kept)")
    print(f"  {'':<34}{'all recommended':>18}{'real book':>18}")  # source: column widths of the printout
    for t, x, y in (('Sharpe, invested cash', f(I['sharpe']), f(J['sharpe'])), ('  standard error', f"{I['sharpe_se']:.2f}", f"{J['sharpe_se']:.2f}"),
                    ('return on average money in stocks', p(I['ret']), p(J['ret'])), ('gain', f"${I['gain']:+,.2f}", f"${J['gain']:+,.2f}"),
                    ('average money in stocks', f"${I['avg_capital']:,.2f}", f"${J['avg_capital']:,.2f}"), ('volatility a year', f"{I['vol']:.2%}", f"{J['vol']:.2%}"),
                    ('largest drawdown', f"${I['drawdown']:,.2f}", f"${J['drawdown']:,.2f}"), ('beta to SPY', f(I['beta']), f(J['beta'])),
                    ('whole book return, cash included', p(A['whole_book']['ret']), p(B['whole_book']['ret'])), ('whole book Sharpe', f(A['whole_book']['sharpe']), f(B['whole_book']['sharpe'])),
                    ('trades', str(len(o['fills'])), str(o['real_fills'])), ('realized gain this year', f"${A['realized']:+,.2f}", f"${B['realized']:+,.2f}"), ('tax set aside on it', f"${A['tax']:,.2f}", f"${B['tax']:,.2f}")):
        print(f'  {t:<34}{x:>18}{y:>18}')  # source: column widths of the printout
    print(f"  gap in gain ${A['gap']:+,.2f}, standard error ${A['gap_se']:,.2f}")
    W = o['all']; print(f"  since the first fill: Sharpe {f(W['invested']['sharpe'])}, return {p(W['invested']['ret'])} (${W['invested']['gain']:+,.2f}), {W['invested']['days']} days")
    print('  by name, gain: ' + ', '.join(f"{s} ${w['gain']:+,.2f}" for s, w in sorted(A['names'].items(), key=lambda z: -z[1]['gain'])))
    print('  by name, real: ' + ', '.join(f"{s} ${w['gain']:+,.2f}" for s, w in sorted(B['names'].items(), key=lambda z: -z[1]['gain'])))
    print(f"  holds now: {', '.join(A['held'])}; in names he does not hold, so the page no longer reviews them: " + (', '.join(f'{s} ${v:+,.2f}' for s, v in o['silent'].items()) or 'none'))
    print(f"  buys cut for cash {len(o['cut'])}; name-days a trade waited on a stale price {o['stale']}, on Reg T {o['blocked']}; versions where the Python copy of the page's rules differs {o['port_differs']}; record through {o['through']}" + (f" (GitHub not read: {o['behind'][:120]})" if o['behind'] else ''))
    print('  ' + ('Other rules that change which book did better on Sharpe or gain, or the sign:' if o['flips'] else 'No other rule tested changes which book did better on Sharpe or gain, or the sign.'))
    for v, w in o['variants'].items():
        if full or v in o['flips']: x = w['invested']; print(f"  {v}: Sharpe {f(x['sharpe'])}, gain ${x['gain']:+,.2f}, return {p(x['ret'])}, {w['trades']} trades, gap ${w['gap']:+,.2f} (standard error ${w['gap_se']:,.2f})")


if __name__ == '__main__':
    if sys.argv[1:] == ['update']: L = update(); print(f"{len(L['rows'])} page versions on record, {L['rows'][0][0]} to {L['rows'][-1][0]}")
    elif sys.argv[1:] == ['sizes']: print(json.dumps(untold(), indent=1))
    elif sys.argv[1:3] == ['sizes', '--posted']:  # source: the usage lines above
        told(sys.argv[3:])
    elif sys.argv[1:] == ['fills']:
        sys.path[:0] = [HERE, os.path.join(HERE, 'scoring')]
        for t in fills(setup())[0]:
            if t['date'] > START: print(t['date'], f"{t['time'] // 60}:{t['time'] % 60:02d} ET", t['side'], t['shares'], t['symbol'], round(t['price'], 4))
    else: print(__doc__)
