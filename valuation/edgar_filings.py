"""Did a company file a given SEC form (and 8-K item) in a date window? A definite yes or no with its source, or a logged
failure of every route (RULES 42). No message may say a filing exists, does not exist, or could not be confirmed until this
script has answered for that company and form.

  python3 edgar_filings.py check SYM|CIK --form 8-K [--item 4.02] --since 2026-11-01 [--until 2026-12-07]
        runs every route below, prints YES / NO / FAILED with the filings found and each route's result, logs one row
  python3 edgar_filings.py status SYM|CIK --form 8-K [--item 4.02]     the newest logged answer (exit 1 when none)

Routes (the first four run every time, side by side; wayback, an older copy of the first, is NOT asked when one of them covers the whole window; each is logged with its URL, what it covered and any error):
  submissions   data.sec.gov/submissions/CIK##########.json (+ its older files when the window reaches back), form + items
  efts          efts.sec.gov/LATEST/search-index full-text index filtered by CIK, form and dates (root_forms, items)
  atom          www.sec.gov/cgi-bin/browse-edgar company feed (output=atom), paged, items-desc
  daily_index   www.sec.gov/Archives/edgar/daily-index form.YYYYMMDD.idx for every filing day in the window (listed by the
                quarter's index.json); items from each matching filing's -index-headers.html
  wayback       web.archive.org newest copy of the submissions JSON (covers the window only up to the snapshot date)

Answer:
  YES     any route lists a matching filing (form, its /A amendment, item when given, filed inside the window)
  NO      no route lists one, and at least one route answered and covers the whole window
  FAILED  no route covers the window; every route's error is printed and logged (the proven failure RULES 42 asks for)
A route that disagrees with the answer is printed as a conflict, never dropped.

Rows: data/edgar_log.jsonl. www.sec.gov refuses a generic User-Agent, so those routes send $SEC_UA (set in the environment
by Kilian for SEC requests) and report the refusal as a failed route when it is unset; data.sec.gov, efts and Wayback get a
generic one. Tests: python3 valuation/test_edgar_filings.py (offline, routes injected)."""
import datetime as dt, html, json, os, re, ssl, sys, threading, time, urllib.error, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path: sys.path.insert(0, HERE)
import shared_log; from shared_log import append_jsonl  # each row in its own shard file (shared mount, RULES 34)
LOG = os.environ.get('EDGAR_LOG') or os.path.join(HERE, 'data', 'edgar_log.jsonl')
GENERIC_UA = 'valuation-research script'
LAST = ('wayback',)   # source: data/edgar_log.jsonl to 2026-12-24: it answered 2 of 757 lookups, never covered a whole window or found a filing alone, and took 53 s of 53 in a timed one
AT_ONCE = 4   # daily index files read side by side; source: with the other SEC route beside them, half of SEC's limit of 10 requests a second at the 0.8 s one takes
SEC_GAP = 0.15   # seconds between requests to SEC; source: secfacts.py's pause for the same limit
ROUTES = ('submissions', 'efts', 'atom', 'daily_index', 'wayback')
# 8-K item descriptions as EDGAR's filing headers print them (ITEM INFORMATION), for the daily-index route
ITEM_DESC = {
    '1.01': 'Entry into a Material Definitive Agreement', '1.02': 'Termination of a Material Definitive Agreement',
    '1.03': 'Bankruptcy or Receivership', '1.04': 'Mine Safety', '1.05': 'Material Cybersecurity Incidents',
    '2.01': 'Completion of Acquisition or Disposition of Assets', '2.02': 'Results of Operations and Financial Condition',
    '2.03': 'Creation of a Direct Financial Obligation', '2.04': 'Triggering Events That Accelerate or Increase',
    '2.05': 'Costs Associated with Exit or Disposal Activities', '2.06': 'Material Impairments',
    '3.01': 'Notice of Delisting or Failure to Satisfy', '3.02': 'Unregistered Sales of Equity Securities',
    '3.03': 'Material Modifications to Rights of Security Holders',
    '4.01': "Changes in Registrant's Certifying Accountant",
    '4.02': 'Non-Reliance on Previously Issued Financial Statements',
    '5.01': 'Changes in Control of Registrant', '5.02': 'Departure of Directors or Certain Officers',
    '5.03': 'Amendments to Articles of Incorporation or Bylaws', '5.04': 'Temporary Suspension of Trading Under',
    '5.05': "Amendments to the Registrant's Code of Ethics", '5.06': 'Change in Shell Company Status',
    '5.07': 'Submission of Matters to a Vote of Security Holders', '5.08': 'Shareholder Director Nominations',
    '6.01': 'ABS Informational and Computational Material', '7.01': 'Regulation FD Disclosure', '8.01': 'Other Events',
    '9.01': 'Financial Statements and Exhibits'}


def now(): return dt.datetime.now(dt.timezone.utc)


def _ctx():
    for p in (os.environ.get('SSL_CERT_FILE'), os.environ.get('REQUESTS_CA_BUNDLE'), '/root/.ccr/ca-bundle.crt'):
        if p and os.path.exists(p): return ssl.create_default_context(cafile=p)
    return ssl.create_default_context()


def ua_for(url):
    return (os.environ.get('SEC_UA') or GENERIC_UA) if urllib.parse.urlparse(url).netloc == 'www.sec.gov' else GENERIC_UA


_TURN, _NEXT = threading.Lock(), [0.0]


def _sec_turn(url):
    """The routes ask side by side; SEC takes 10 requests a second from one caller, so they start at least SEC_GAP s apart."""
    if not urllib.parse.urlparse(url).netloc.endswith('sec.gov'): return
    with _TURN: wait = _NEXT[0] - time.monotonic(); _NEXT[0] = time.monotonic() + max(0, wait) + SEC_GAP
    if wait > 0: time.sleep(wait)


def http_get(url, timeout=40):
    """-> (status, body text). Tests replace this. Retries 429/5xx and network errors twice."""
    last = (0, '')
    for k in range(3):
        _sec_turn(url)
        try:
            req = urllib.request.Request(url, headers={'User-Agent': ua_for(url), 'Accept': '*/*'})
            with urllib.request.urlopen(req, timeout=timeout, context=_ctx()) as r:
                return r.status, r.read(60_000_000).decode('utf-8', 'replace')
        except urllib.error.HTTPError as e:
            last = (e.code, '')
            if e.code not in (429, 500, 502, 503, 504): return last
        except Exception as e:  # noqa: BLE001 - every network failure is a logged route failure
            last = (0, f'{type(e).__name__}: {e}'[:200])
        time.sleep(1.5 * (k + 1))
    return last


def _json(get, url):
    st, body = get(url)
    if st != 200: raise RuntimeError(f'HTTP {st or "no answer"}{" " + body if st == 0 and body else ""}')
    try: return json.loads(body)
    except ValueError: raise RuntimeError('answer was not JSON')


# ---------- company ----------
def resolve(who, get=http_get):
    """SYM or CIK -> (ticker or '', cik int, name)."""
    who = who.strip()
    if re.fullmatch(r'\d{1,10}', who):
        cik = int(who); d = _json(get, f'https://data.sec.gov/submissions/CIK{cik:010d}.json')
        return (d.get('tickers') or [''])[0], cik, d.get('name', '')
    sym = who.upper()
    try:
        m = json.load(open(os.path.join(HERE, 'data', 'cik_map.json')))
        if sym in m: return sym, int(m[sym]['cik']), m[sym].get('name', '')
    except (OSError, ValueError, KeyError): pass
    errs = []
    try:
        for r in _json(get, 'https://www.sec.gov/files/company_tickers.json').values():
            if r.get('ticker', '').upper() == sym: return sym, int(r['cik_str']), r.get('title', '')
    except RuntimeError as e: errs.append(f'company_tickers.json {e}')
    try:
        for h in _json(get, 'https://efts.sec.gov/LATEST/search-index?keysTyped=' + urllib.parse.quote(sym)).get('hits', {}).get('hits', []):
            s = h.get('_source', {})
            if sym in [t.upper() for t in (s.get('tickers') or '').replace(',', ' ').split()]:
                return sym, int(h['_id']), s.get('entity', '')
    except (RuntimeError, ValueError, KeyError) as e: errs.append(f'efts lookup {e}')
    raise SystemExit(f'REFUSED: no CIK found for {sym} ({"; ".join(errs) or "not in cik_map.json, company_tickers.json or efts"}). '
                     'Pass the CIK itself.')


# ---------- matching ----------
def form_ok(form, want):
    f, w = (form or '').upper().strip(), want.upper().strip()
    return f == w or f == w + '/A'


def items_of(s):
    return sorted(set(re.findall(r'\b\d\.\d\d\b', s or '')))


def match(f, q):
    if not form_ok(f['form'], q['form']): return False
    if not (q['since'] <= f['date'] <= q['until']): return False
    if q.get('item') and q['item'] not in f.get('items', []): return False
    return True


def _f(acc, form, date, items, url): return dict(acc=acc, form=form, date=date, items=items, url=url)


def index_url(cik, acc): return f'https://www.sec.gov/Archives/edgar/data/{cik}/{acc.replace("-", "")}/{acc}-index.htm'


# ---------- routes: each returns dict(filings=[...], covered=(from, to) or None, url=..., note=...) or raises ----------
def r_submissions(cik, q, get):
    url = f'https://data.sec.gov/submissions/CIK{cik:010d}.json'
    d = _json(get, url)
    out, lo = [], None
    def take(r):
        nonlocal lo
        for i, form in enumerate(r.get('form', [])):
            date = r['filingDate'][i]; lo = min(lo or date, date)
            out.append(_f(r['accessionNumber'][i], form, date, items_of((r.get('items') or [''] * (i + 1))[i]),
                          index_url(cik, r['accessionNumber'][i])))
            if (r.get('reportDate') or [''] * (i + 1))[i]: out[-1]['report_date'] = r['reportDate'][i]  # the 8-K's own event date (source_dates "today")
    take(d['filings']['recent'])
    for fl in d['filings'].get('files', []):
        if lo and lo <= q['since']: break
        if fl.get('filingTo', '9999') < q['since']: continue
        take(_json(get, 'https://data.sec.gov/submissions/' + fl['name']))
    full = not d['filings'].get('files') or (lo or '9999') <= q['since']
    return dict(filings=out, covered=(q['since'] if full else lo, q['asof']), url=url)


def r_efts(cik, q, get):
    base = (f'https://efts.sec.gov/LATEST/search-index?forms={urllib.parse.quote(q["form"])}&ciks={cik:010d}'
            f'&dateRange=custom&startdt={q["since"]}&enddt={q["until"]}')
    out, frm, total = [], 0, None
    while True:
        d = _json(get, base + (f'&from={frm}' if frm else ''))
        hits = d.get('hits', {}); total = (hits.get('total') or {}).get('value', 0)
        if d.get('_shards', {}).get('failed'): raise RuntimeError(f'{d["_shards"]["failed"]} index shards failed')
        for h in hits.get('hits', []):
            s = h.get('_source', {}); acc = s.get('adsh') or h.get('_id', '').split(':')[0]
            out.append(_f(acc, s.get('form') or s.get('file_type', ''), s.get('file_date', ''), sorted(s.get('items') or []),
                          index_url(cik, acc)))
        frm += len(hits.get('hits', []))
        if not hits.get('hits') or frm >= total or frm >= 1000: break
    seen = {}
    for f in out: seen.setdefault(f['acc'], f)
    return dict(filings=list(seen.values()), covered=(q['since'], min(q['until'], q['asof'])), url=base,
                note=f'{total} hits for the form in the window')


def r_atom(cik, q, get):
    base = (f'https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={cik:010d}&type={urllib.parse.quote(q["form"])}'
            f'&dateb=&owner=include&count=100&output=atom')
    out, start, lo = [], 0, None
    while True:
        st, body = get(base + (f'&start={start}' if start else ''))
        if st != 200: raise RuntimeError(f'HTTP {st or "no answer"}' + ('' if os.environ.get('SEC_UA') else ' (SEC_UA is not set)'))
        if '<feed' not in body: raise RuntimeError('answer was not an Atom feed')
        ents = re.findall(r'<entry>(.*?)</entry>', body, re.S)
        for e in ents:
            g = lambda tag: (re.search(rf'<{tag}>(.*?)</{tag}>', e, re.S) or [None, ''])[1].strip()
            date = g('filing-date'); lo = min(lo or date, date)
            out.append(_f(g('accession-number'), g('filing-type'), date, items_of(html.unescape(g('items-desc'))),
                          html.unescape(g('filing-href'))))
        if len(ents) < 100 or (lo and lo < q['since']) or start >= 900: break
        start += 100
    full = len(out) < 100 * (start // 100 + 1) or (lo or '9999') < q['since']
    return dict(filings=out, covered=(q['since'] if full else lo, q['asof']), url=base)


def headers_items(cik, acc, get):
    st, body = get(f'https://www.sec.gov/Archives/edgar/data/{cik}/{acc.replace("-", "")}/{acc}-index-headers.html')
    if st != 200: raise RuntimeError(f'filing header {acc}: HTTP {st or "no answer"}')
    descs = [html.unescape(x).strip() for x in re.findall(r'ITEM INFORMATION:\s*(.*)', body)]
    return sorted({k for k, v in ITEM_DESC.items() for d in descs if d.lower().startswith(v.lower()[:30])})


def r_daily_index(cik, q, get):
    s, u = dt.date.fromisoformat(q['since']), dt.date.fromisoformat(min(q['until'], q['asof']))
    if (u - s).days > 200: raise RuntimeError('window over 200 days: too many daily index files; the other routes cover it')
    files = {}
    for y, qt in sorted({(d.year, (d.month - 1) // 3 + 1) for d in (s + dt.timedelta(n) for n in range((u - s).days + 1))}):
        url = f'https://www.sec.gov/Archives/edgar/daily-index/{y}/QTR{qt}/index.json'
        st, body = get(url)
        if st != 200: raise RuntimeError(f'{url}: HTTP {st or "no answer"}' + ('' if os.environ.get('SEC_UA') else ' (SEC_UA is not set)'))
        for it in json.loads(body)['directory']['item']:
            m = re.fullmatch(r'form\.(\d{8})\.idx', it.get('name', ''))
            if m: files[f'{m[1][:4]}-{m[1][4:6]}-{m[1][6:]}'] = f'https://www.sec.gov/Archives/edgar/daily-index/{y}/QTR{qt}/{it["name"]}'
    days = sorted(d for d in files if q['since'] <= d <= q['until'])
    out = []
    with ThreadPoolExecutor(AT_ONCE) as ex: got = list(ex.map(lambda d: get(files[d]), days))
    for d, (st, body) in zip(days, got):
        if st != 200: raise RuntimeError(f'{files[d]}: HTTP {st or "no answer"}')
        for line in body.splitlines():
            m = re.match(r'^(\S.*?)\s{2,}.*?\s(\d{1,10})\s+(\d{8})\s+(edgar/data/\S+)\s*$', line)
            if not m or int(m[2]) != cik or not form_ok(m[1], q['form']): continue
            acc = m[4].rsplit('/', 1)[-1].replace('.txt', '')
            items = headers_items(cik, acc, get) if q.get('item') else []
            out.append(_f(acc, m[1].strip(), d, items, index_url(cik, acc)))
    last = max(files) if files else q['since']
    d = dt.date.fromisoformat(last)
    while (d + dt.timedelta(1)).weekday() >= 5 and (d + dt.timedelta(1)).isoformat() < q['asof']: d += dt.timedelta(1)
    last = d.isoformat()  # no daily index is published for a Saturday or Sunday
    return dict(filings=out, covered=(q['since'], min(q['until'], last)), url=f'{len(days)} daily form.idx files',
                note=f'{len(days)} filing days read; latest index {last}')


def r_wayback(cik, q, get):
    src = f'https://data.sec.gov/submissions/CIK{cik:010d}.json'
    a = _json(get, 'https://archive.org/wayback/available?url=' + urllib.parse.quote(src))
    snap = (a.get('archived_snapshots') or {}).get('closest') or {}
    if not snap.get('url'): raise RuntimeError('no Wayback snapshot of the submissions JSON')
    ts = snap.get('timestamp', '')
    raw = re.sub(r'(/web/\d+)/', r'\1id_/', re.sub(r'^http://', 'https://', snap['url']), count=1)
    d = _json(get, raw)
    r = d['filings']['recent']
    out = [_f(r['accessionNumber'][i], f, r['filingDate'][i], items_of((r.get('items') or [''] * (i + 1))[i]),
              index_url(cik, r['accessionNumber'][i])) for i, f in enumerate(r.get('form', []))]
    snap_day = f'{ts[:4]}-{ts[4:6]}-{ts[6:8]}' if len(ts) >= 8 else q['since']
    lo = min((f['date'] for f in out), default=snap_day)
    return dict(filings=out, covered=(q['since'] if lo <= q['since'] else lo, snap_day), url=raw, note=f'snapshot {ts}')


ROUTE_FN = dict(submissions=r_submissions, efts=r_efts, atom=r_atom, daily_index=r_daily_index, wayback=r_wayback)


# ---------- check ----------
def check(who, form, since, until=None, item=None, get=http_get, routes=None, log=True):
    form = form.upper().strip()
    if item and not re.fullmatch(r'\d\.\d\d', item): raise SystemExit(f'REFUSED: item {item!r} is not like 4.02')
    asof = now().date().isoformat()
    until = min(until or asof, asof)
    sym, cik, name = resolve(who, get)
    q = dict(form=form, item=item, since=since, until=until, asof=asof)
    res, found = [], {}
    fns = routes if isinstance(routes, dict) else ROUTE_FN
    names = list(routes) if routes else list(ROUTES)
    def ask(r):
        t = time.time()
        try: return fns[r](cik, q, get), None, round(time.time() - t, 1)
        except Exception as e: return None, e, round(time.time() - t, 1)
    first = [r for r in names if r not in LAST] or names
    with ThreadPoolExecutor(max(1, len(first))) as ex: told = dict(zip(first, ex.map(ask, first)))
    whole = lambda o: bool(o and o.get('covered') and o['covered'][0] <= since and o['covered'][1] >= until)
    settled = [r for r in first if whole(told[r][0])]
    for r in names:
        if r not in told and not settled: told[r] = ask(r)
    for r in names:
        if r not in told:
            res.append(dict(route=r, ok=None, note=f'not asked: {", ".join(settled)} covered the whole window')); continue
        o, wrong, took = told[r]
        row = dict(route=r, seconds=took)
        try:
            if wrong: raise wrong
            hits = [f for f in o['filings'] if match(f, q)]
            cov = o.get('covered')
            row.update(ok=True, url=o.get('url'), note=o.get('note', ''), covered=list(cov) if cov else None,
                       full=bool(cov and cov[0] <= since and cov[1] >= until), found=[f['acc'] for f in hits])
            for f in hits:
                g = found.setdefault(f['acc'], dict(f, routes=[]))
                g['routes'].append(r); g['items'] = sorted(set(g['items']) | set(f['items']))
        except Exception as e:  # noqa: BLE001 - a failed route is logged, never hidden
            row.update(ok=False, error=f'{type(e).__name__}: {e}'[:300])
        res.append(row)
    full = [x['route'] for x in res if x.get('ok') and x.get('full')]
    answer = 'YES' if found else ('NO' if full else 'FAILED')
    conflicts = [x['route'] for x in res if x.get('ok') and x.get('full') and found and not x['found']]
    out = dict(utc=now().strftime('%Y-%m-%dT%H:%M:%SZ'), sym=sym, cik=cik, name=name, form=form, item=item or '', since=since,
               until=until, answer=answer, filings=sorted(found.values(), key=lambda f: f['date']), routes=res,
               agreeing=[x['route'] for x in res if x.get('ok') and x.get('full') and bool(x['found']) == bool(found)],
               conflicts=conflicts, session=os.environ.get('CLAUDE_CODE_SESSION_ID') or os.environ.get('CLAUDE_CODE_REMOTE_SESSION_ID', ''))
    if log:
        append_jsonl(LOG, out)
    return out


def rows(path=None):
    try:
        for line in shared_log.lines(path or LOG):
            try: yield json.loads(line)
            except ValueError: continue
    except OSError: return


def latest(who=None, form=None, item=None, path=None):
    best = None
    for r in rows(path):
        if who and who.upper() not in (str(r.get('sym', '')).upper(), str(r.get('cik'))): continue
        if form and not form_ok(r.get('form', ''), form) and r.get('form', '').upper() != form.upper(): continue
        if item and r.get('item') != item: continue
        if not best or r['utc'] > best['utc']: best = r
    return best


def report(o):
    what = f'{o["sym"] or o["name"]} (CIK {o["cik"]}) {o["form"]}' + (f' Item {o["item"]}' if o['item'] else '') + \
           f' filed {o["since"]} to {o["until"]}'
    L = [f'{o["answer"]}: {what}']
    for f in o['filings']:
        L.append(f'  {f["date"]} {f["form"]} items {",".join(f["items"]) or "-"} {f["url"]} (found by {", ".join(f["routes"])})')
    if o['answer'] == 'NO':
        L.append(f'  no matching filing; full-window routes: {", ".join(o["agreeing"])}')
    for x in o['routes']:
        if x.get('ok'):
            L.append(f'  [{x["route"]}] answered, covers {x["covered"][0] if x["covered"] else "?"} to '
                     f'{x["covered"][1] if x["covered"] else "?"}{" (whole window)" if x["full"] else " (partial)"}; '
                     f'{len(x["found"])} match{"" if len(x["found"]) == 1 else "es"}{"; " + x["note"] if x.get("note") else ""}; {x["url"]}')
        elif x.get('ok') is None: L.append(f'  [{x["route"]}] {x["note"]}')
        else:
            L.append(f'  [{x["route"]}] FAILED: {x["error"]}')
    if o['conflicts']: L.append(f'  CONFLICT: {", ".join(o["conflicts"])} covered the window and did not list the filing')
    if o['answer'] == 'FAILED': L.append('  Every route failed (logged). Say exactly that, with the errors above; never "could not confirm".')
    return '\n'.join(L)


def main(a):
    if len(a) < 2 or a[0] not in ('check', 'status'): sys.exit(__doc__)
    def opt(k, d=None): return a[a.index(k) + 1] if k in a and a.index(k) + 1 < len(a) else d
    form = opt('--form')
    if not form: sys.exit('REFUSED: --form is required (8-K, 10-Q, NT 10-Q ...)')
    if a[0] == 'status':
        r = latest(a[1], form, opt('--item'))
        if not r: sys.exit(f'none logged for {a[1]} {form}; run: python3 {__file__} check {a[1]} --form "{form}" --since YYYY-MM-DD')
        return print(report(r))
    since = opt('--since')
    if not since: sys.exit('REFUSED: --since YYYY-MM-DD is required')
    o = check(a[1], form, since, opt('--until'), opt('--item'))
    print(report(o))
    sys.exit(0 if o['answer'] in ('YES', 'NO') else 2)


if __name__ == '__main__':
    main(sys.argv[1:])
