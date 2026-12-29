"""The nightly feeds' stock list: every US-listed stock with its close, market value and whether it is US common stock, from
Stock Analysis (stockanalysis.com) and SEC. It replaced Nasdaq's stock list (api.nasdaq.com), which stopped answering on
2026-12-17 (design, proof and reviews: adhoc/us_list_1222/; own pages: its count_fix/).

List      /stocks/ (every US-listed stock, market value) and the Nasdaq / NYSE / NYSE American lists (price, market value, every
          share class). Each page carries its list's own total: a list is whole when its distinct symbols equal that total; if not
          it is read once more, then refused.
Own page  /stocks/SYMBOL/, for every stock of /stocks/ at or above the floor without a price on those three lists (the stocks on
          other US exchanges, whichever they are that night) and every stock whose market value is blank. A page that does not
          answer with that symbol's quote refuses the whole list; a stock still without a price or value is left out and named.
          (Until 2026-12-22 these prices came from /list/largest-us-companies/, which changes while its 78 pages are read.)
US        incorporated in the United States, as the studies behind the feeds measured (wrds/code/prep.py: CRSP USIncFlg = 'Y'):
          the state or country of incorporation in SEC's company record, and where that is blank, the one on the cover page of the
          company's latest filing. Cached in data/us_list/incorporation.json; an entry read in an earlier calendar quarter is read
          again (companies file every quarter), and one that stated nothing is asked every night. A failed re-read keeps the last answer and is named; a company never read before
          whose read fails refuses the whole list, so a failed read never drops a company. One that states it nowhere is left out
          and named.
Name      the security name in the exchanges' own symbol directory (www.nasdaqtrader.com/dynamic/SymDir, a public file that answers),
          which says "Preferred", "American Depositary Shares", "Common Units": the wording the readers' filters drop. Its last line
          ("File Creation Time") shows it whole. A company Stock Analysis writes as "X LP" or "X, L.P." also gets "Limited Partner"
          (the directory calls Enterprise Products Partners L.P. "Common Stock").
Rows      in the Nasdaq file's shape (symbol with BRK/B, name, marketCap, lastsale, country) plus src, so the readers keep their
          own filters (market_fcf_feed.universe, cw_spread).

  python3 us_list.py            read it now, print the counts
Library: rows(min_cap) -> (rows, how). min_cap: incorporation is asked only for stocks at or above it (the caller's own floor)."""
import concurrent.futures as cf, datetime as dt, json, os, re, sys, threading, time, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
sys.path.insert(0, HERE)
SITE = 'https://stockanalysis.com/'
ALL = 'stocks/'
EXCHANGES = ('list/nasdaq-stocks/', 'list/nyse-stocks/', 'list/nyseamerican-stocks/')
INC = os.path.join(HERE, 'data', 'us_list', 'incorporation.json')
DIRECTORY = ('https://www.nasdaqtrader.com/dynamic/SymDir/nasdaqlisted.txt', 'https://www.nasdaqtrader.com/dynamic/SymDir/otherlisted.txt')
LP = re.compile(r'\b(?:LP|L\.P\.)$')
# source: SEC EDGAR state and country codes (www.sec.gov/submit-filings/filer-support-resources/edgar-state-country-codes): the states, DC, the US territories, X1 = United States
US_CODES = set('AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD '
               'TN TX UT VT VA WA WV WI WY AS GU MP PR VI UM X1'.split())
COVER = re.compile(r'Entity Incorporation, State or Country Code.{0,400}?<td class="text">\s*([A-Z0-9]{2})\b', re.S)


def _js(s):
    """A page's row array (JavaScript literal) as JSON: '.5' -> '0.5', void 0 and empty slots -> null; text is left alone."""
    out = []
    for i, part in enumerate(re.split(r'("(?:[^"\\]|\\.)*")', s)):
        if i % 2 == 0:
            part = re.sub(r'(?<![\d])\.(\d)', r'0.\1', part).replace('void 0', 'null')
            part = re.sub(r'(?<=[\[,])(?=,)', 'null', part)
        out.append(part)
    return json.loads(''.join(out))


def parse(html):
    """(rows as dicts, the list's own total) of one list page; raises ValueError when the page does not hold them."""
    c = re.search(r'[dD]ata:\{columns:(\[[^\]]*\]),rows:', html); n = re.search(r'resultsCount:(\d+)', html)
    if not c or not n: raise ValueError('list page without its rows or its total')
    i = c.end(); d = 0; q = False; j = i
    while j < len(html):
        ch = html[j]
        if q:
            if ch == '\\': j += 1
            elif ch == '"': q = False
        elif ch == '"': q = True
        elif ch == '[': d += 1
        elif ch == ']':
            d -= 1
            if not d: break
        j += 1
    cols = json.loads(c.group(1))
    return [dict(zip(cols, r)) for r in _js(html[i:j + 1])], int(n.group(1))


def read_list(path, get):
    """Every row of one list, shown whole by its own total; read once more when it is not, then refused."""
    import market_fcf_feed as MF
    for k in (0, 1):
        try:
            first, n = parse(get(SITE + path)); got = {r['s']: r for r in first}
            if first and n > len(first):
                with cf.ThreadPoolExecutor(4) as ex:
                    for rs, _ in ex.map(lambda p: parse(get(f'{SITE}{path}?page={p}')), range(2, -(-n // len(first)) + 1)): got.update({r['s']: r for r in rs})
        except ValueError as e: raise MF.Incomplete(f'{SITE}{path}: {e}')
        if got and len(got) == n: return got
    raise MF.Incomplete(f'{SITE}{path}: {len(got)} different stocks, its own total is {n}')


def _own(text):
    """A function field(name, pattern) over the fields of the JavaScript object that text begins with, not those of objects inside it."""
    top = []; d = 0
    for part in re.split(r'("(?:[^"\\]|\\.)*"|[{}])', text):
        if part == '{': d += 1
        elif part == '}':
            d -= 1
            if not d: break
        elif d == 1: top.append(part)
    q = ',' + ''.join(top) + ','
    return lambda k, v: (re.search(rf',{k}:{v},', q) or [None, None])[1]


def quote(html, sym):
    """dict(price, marketCap, date) of a stock's own page, None where blank: info:{ticker, quote:{p, td, uid}, marketCap}. p is the
    regular-session price (extended hours are in other fields); raises ValueError when the page does not hold sym's quote."""
    i = html.find('info:{type:"stocks"'); j = html.find('quote:{', i)
    if i < 0 or j < 0: raise ValueError('page without a quote')
    info, q = _own(html[i + len('info:'):]), _own(html[j + len('quote:'):]); text, num = '"([^"]*)"', r'(\d*\.?\d+(?:e\d+)?)'
    who = info('ticker', text), q('uid', text)
    if who != (sym, sym): raise ValueError(f'the quote on the page is for {who[1]} ({who[0]}), not {sym}')
    p, c = q('p', num), info('marketCap', num)
    return dict(price=p and float(p), marketCap=c and float(c), date=q('td', text))


def own_pages(syms, get):
    """{symbol: quote} from each stock's own page; one that cannot be read refuses the whole list, so a failed read drops no stock."""
    import market_fcf_feed as MF
    def one(s):
        try: return s, quote(get(f'{SITE}{ALL}{s.lower()}/'), s)
        except ValueError as e: raise MF.Incomplete(f'{SITE}{ALL}{s.lower()}/: {e}')
    with cf.ThreadPoolExecutor(4) as ex: return dict(ex.map(one, syms))


def directory(get):
    """{symbol: security name} from the exchanges' symbol directory; refused when a file does not end with its own closing line."""
    import market_fcf_feed as MF
    out = {}
    for u in DIRECTORY:
        L = get(u).splitlines()
        if not L or not L[-1].startswith('File Creation Time'): raise MF.Incomplete(f'{u}: no closing line, the file is cut short')
        h = L[0].split('|'); k = h.index('Symbol') if 'Symbol' in h else h.index('ACT Symbol'); n = h.index('Security Name')
        out.update({x[k]: x[n].strip() for x in (l.split('|') for l in L[1:-1])})
    return out


def _sec(url):
    import market_fcf_feed as MF
    with _LOCK:
        wait = _NEXT[0] - time.time(); _NEXT[0] = max(_NEXT[0], time.time()) + 0.13  # source: SEC fair access, at most 10 requests a second
    if wait > 0: time.sleep(wait)
    return urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': MF.SEC_UA}), timeout=60).read().decode('utf-8', 'replace')
_LOCK, _NEXT = threading.Lock(), [0.0]


def incorporation(cik, get=_sec):
    """dict(code, by): the EDGAR code of the state or country of incorporation; from the company record, else from the cover page
    of its latest filing that has one. code None when neither states it."""
    d = json.loads(get(f'https://data.sec.gov/submissions/CIK{cik:010d}.json'))
    if d.get('stateOfIncorporation'): return dict(code=d['stateOfIncorporation'], by='SEC company record')
    f = d['filings']['recent']
    for form, acc, x in zip(f['form'], f['accessionNumber'], f['isInlineXBRL']):
        if not x: continue
        try: m = COVER.search(get(f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc.replace('-', '')}/R1.htm"))
        except urllib.error.HTTPError as e:
            if e.code == 404: continue  # source: RFC 9110 (404 Not Found): this filing has no cover page file
            raise
        if m: return dict(code=m.group(1), by=f'cover page of {form} {acc}')
        if form in ('10-K', '20-F', '40-F'): break  # the annual report's cover must state it; older filings will not either
    return dict(code=None, by='not stated')


def quarter(day): return f'{day[:4]}Q{(int(day[5:7]) + 2) // 3}'


def incorporated(ciks, today, path=None, get=_sec):
    """({cik: code} from the cache, read from SEC where missing or read in an earlier calendar quarter; {cik: error} of re-reads that
    failed and keep the last answer). A company with no answer yet whose read fails raises Incomplete."""
    import market_fcf_feed as MF
    path = path or INC; C = MF._json(path, {}); bad = {}
    todo = [c for c in dict.fromkeys(ciks) if str(c) not in C or not C[str(c)]['code'] or quarter(C[str(c)]['read']) != quarter(today)]
    def one(c):
        try: return c, dict(incorporation(c, get), read=today)
        except urllib.error.HTTPError as e: return c, dict(code=None, by='no SEC company record', read=today) if e.code == 404 else e  # source: RFC 9110 (404 Not Found)
        except Exception as e: return c, e
    left = todo
    with cf.ThreadPoolExecutor(8) as ex:
        while left:  # failed reads are asked again while the last pass got at least one back
            bad = {}
            for c, v in ex.map(one, left):
                if isinstance(v, Exception): bad[c] = f'{type(v).__name__}: {str(v)[:80]}'
                else: C[str(c)] = v
            if len(bad) == len(left): break
            left = list(bad)
    if todo: MF._dump(C, path)
    new = {c: e for c, e in bad.items() if str(c) not in C}
    if new: raise MF.Incomplete(f'SEC did not say where {len(new)} companies are incorporated (first: CIK {next(iter(new))}, {next(iter(new.values()))})')
    return {c: C[str(c)]['code'] for c in ciks}, bad


def set_country(rows_, min_cap, today=None, inc=None):
    """Sets country on the rows at or above min_cap from where each company is incorporated (None below it, or when not stated);
    returns (symbols whose incorporation is not stated, symbols whose re-read failed and keep the last answer)."""
    import market_fcf_feed as MF
    today = today or dt.date.today().isoformat(); ciks = MF.sec_ciks()
    ask = {x['symbol']: ciks.get(x['symbol'].strip().replace('/', '.')) for x in rows_ if MF.num(x['marketCap']) >= min_cap}
    code, bad = (inc or incorporated)([c for c in ask.values() if c], today)
    for x in rows_:
        c = code.get(ask.get(x['symbol']))
        x['country'] = None if not c else 'United States' if c in US_CODES else c
    return sorted(s for s, c in ask.items() if not code.get(c)), sorted(s for s, c in ask.items() if c in bad)


def rows(min_cap, get=None, today=None, inc=None):
    import market_fcf_feed as MF
    get = get or (lambda u: MF.http_get(u, headers={'User-Agent': 'Mozilla/5.0 (research script)'}).text)
    today = today or dt.date.today().isoformat()
    full, ex = read_list(ALL, get), {}; sec_name = directory(get)
    for p in EXCHANGES: ex.update(read_list(p, get))
    out = []; own = own_pages([s for s, r in full.items() if not r.get('marketCap') or r['marketCap'] >= min_cap and not (ex.get(s) or {}).get('price')], get)
    for s, r in full.items():
        q = own.get(s) or {}; px = (ex.get(s) or {}).get('price') or q.get('price')
        out.append(dict(symbol=s.replace('.', '/'), name=sec_name.get(s, r['n']) + (' Limited Partner' if LP.search(r['n']) else ''), marketCap=r.get('marketCap') or q.get('marketCap'),
                        lastsale=px, country=None, src='stockanalysis'))
    unread, old = set_country(out, min_cap, today, inc)
    nopx = sorted(x['symbol'] for x in out if (x['marketCap'] or 0) >= min_cap and not x['lastsale']); nocap = sorted(x['symbol'] for x in out if not x['marketCap'])
    last = max((q['date'] or '' for q in own.values()), default=''); halted = sorted(f"{s} ({q['date']})" for s, q in own.items() if (q['date'] or '') < last)
    return out, (f"Stock Analysis: every list equals its own total ({len(full)} stocks); incorporation from SEC"
                 + (f"; not stated, left out: {' '.join(unread)}" if unread else '') + (f"; SEC re-read failed, last answer kept: {' '.join(old)}" if old else '') + (f"; no price: {' '.join(nopx)}" if nopx else '') + (f"; no market value: {' '.join(nocap)}" if nocap else '')
                 + (f"; own page last traded before {last}: {' '.join(halted)}" if halted else ''))


if __name__ == '__main__':
    t = time.time(); r, how = rows(1e9)
    print(how); print(f"{sum(x['country'] == 'United States' for x in r)} US-incorporated of {len(r)} listed; {time.time() - t:.0f} s")
