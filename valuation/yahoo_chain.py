"""Second fallback option chain, from Yahoo Finance, used only when the Cboe delayed chain is stale AND the Nasdaq fallback
failed. Since 2026-12-17 api.nasdaq.com closes every connection from the cloud nightly and GitHub runners without an answer
(the tunnel and TLS handshake complete with Nasdaq's own certificate, then an empty reply), and Cboe's free files for ABT AMAT
APP BKNG COHR CRDO DY SNOW T TT VST stay frozen, so those names had no chain at all. Writes the same Cboe-format JSON as
nasdaq_chain.py (data.close, current_price, last_trade_time, options[{option, bid, ask}]) to chains/yahoo/D/SYM.json, so
market_dist.py SYM --chains chains/yahoo/D reads it unchanged. One crumb session per run (Yahoo's own cookie + crumb flow,
the one its web page uses), then one request per expiry.
Usage: python3 yahoo_chain.py D SYM [SYM ...]   (exit 1 if any name failed or its last trade is not from D)"""
import concurrent.futures as cf, json, sys, os, tempfile, time, random, urllib.request, urllib.error, http.cookiejar, datetime as dt
from zoneinfo import ZoneInfo
HERE = os.path.dirname(os.path.abspath(__file__))
H = {'User-Agent': 'Mozilla/5.0', 'Accept': 'application/json'}
NY = ZoneInfo('America/New_York')
BASE = 'https://query2.finance.yahoo.com/v7/finance/options/'


KEEP = 43200  # source: Claude's choice; 12 hours, one night's steps
KEPT = os.path.join(tempfile.gettempdir(), f'yahoo_session_{os.getuid()}')


def _checked(url):
    """The check of the kept crumb is no read a scoring step went without (scoring/step_ok.py)."""
    if 'step_ok' in sys.modules: sys.modules['step_ok'].recovered(url)


def _kept():
    """(opener, crumb) an earlier step was given, None when there is none, it is older than KEEP, or Yahoo no longer takes it."""
    try:
        if time.time() - os.path.getmtime(os.path.join(KEPT, 'crumb')) > KEEP: return None
        jar = http.cookiejar.MozillaCookieJar(os.path.join(KEPT, 'cookies')); jar.load(ignore_discard=True)
        with open(os.path.join(KEPT, 'crumb')) as f: crumb = f.read()
    except (OSError, http.cookiejar.LoadError): return None  # caught: none kept, or half a file: a new one is asked for
    op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    u = f'https://query2.finance.yahoo.com/v10/finance/quoteSummary/SPY?modules=price&crumb={crumb}'
    try: op.open(urllib.request.Request(u, headers=H), timeout=20).read()
    except urllib.error.HTTPError as e:
        if e.code in (401, 403): _checked(u); forget(); return None  # source: HTTP 401 Unauthorized, 403 Forbidden: the crumb is no longer taken
        _checked(u)
    except OSError: _checked(u)  # caught: no answer says nothing about the crumb: the caller's own read will say so
    return op, crumb


def forget():
    """The kept crumb was refused: the next session asks for a new one."""
    try: os.replace(os.path.join(KEPT, 'crumb'), os.path.join(KEPT, 'crumb.refused'))
    except OSError: pass  # caught: none was kept


def _keep(op, crumb):
    os.makedirs(KEPT, mode=0o700, exist_ok=True); jar = http.cookiejar.MozillaCookieJar(os.path.join(KEPT, 'cookies'))
    for h in op.handlers:
        for c in getattr(h, 'cookiejar', ()): jar.set_cookie(c)
    jar.save(ignore_discard=True); p = os.path.join(KEPT, f'crumb.{os.getpid()}')
    with open(p, 'w') as f: f.write(crumb)
    os.replace(p, os.path.join(KEPT, 'crumb'))


def session():
    """(opener, crumb). One crumb serves the night's steps (2026-12-29): each asked for its own, and Yahoo turned those requests away for minutes."""
    s = _kept()
    if s: return s
    op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    ua = {'User-Agent': H['User-Agent']}  # getcrumb answers 406 to Accept: application/json (it sends text/plain)
    try: op.open(urllib.request.Request('https://fc.yahoo.com', headers=ua), timeout=30)  # sets the cookie; answers 404
    except Exception: pass
    for k in range(3):  # source: 12-19 retry-stale, 2 of 11 parallel names got HTTP 429 (RFC 6585) on getcrumb; 3 tries, as fetch
        try: crumb = op.open(urllib.request.Request('https://query2.finance.yahoo.com/v1/test/getcrumb', headers=ua), timeout=30).read().decode().strip(); break
        except urllib.error.HTTPError as e:
            if e.code != 429 or k == 2: raise  # source: HTTP 429 Too Many Requests (RFC 6585)
            time.sleep(5 * (k + 1) + random.random() * 5)  # source: spread the parallel nightly workers' retries
    if not crumb or '<' in crumb: raise ValueError(f'no Yahoo crumb ({crumb[:60]!r})')
    try: _keep(op, crumb)
    except OSError as e: print(f'Yahoo crumb not kept for the next step: {e}', file=sys.stderr)  # caught: this step has it
    return op, crumb


def get(op, url):
    for k in range(3):
        try: return json.load(op.open(urllib.request.Request(url, headers=H), timeout=60))
        except urllib.error.HTTPError as e:
            if e.code != 429 or k == 2: raise  # source: HTTP 429 Too Many Requests (RFC 6585); 3 tries, as nasdaq_chain.fetch
            time.sleep(5 * (k + 1))


def ny(ts): return dt.datetime.fromtimestamp(ts, NY).replace(tzinfo=None)


def fetch(D, s, sess=None, years=3):
    op, crumb = sess or session()
    r = get(op, f'{BASE}{s}?crumb={crumb}')['optionChain']['result'][0]
    q = r['quote']; px = q.get('regularMarketPrice'); t = ny(q['regularMarketTime'])
    if not px: raise ValueError(f'no regularMarketPrice in the Yahoo quote')
    # regular-session close: Yahoo stamps it 16:00:0x ET; anything after 16:00 is the close
    if t.time() > dt.time(16): t = t.replace(hour=16, minute=0, second=0)
    end = dt.date(int(D[:4]) + years, 12, 31)
    exps = [e for e in r['expirationDates'] if dt.datetime.fromtimestamp(e, dt.timezone.utc).date() <= end]  # expiry stamps are 00:00 UTC of the expiry day
    opts = []
    for i, e in enumerate(exps):
        blk = r['options'][0] if i == 0 and r['options'] and r['options'][0].get('expirationDate') == e else \
            get(op, f'{BASE}{s}?date={e}&crumb={crumb}')['optionChain']['result'][0]['options'][0]
        for side in ('calls', 'puts'):
            for o in blk.get(side, []):
                b, a = o.get('bid'), o.get('ask')
                if b is None or a is None or a <= 0: continue
                # contractSymbol is OCC style (AMAT261224C00360000); adjusted roots (with a digit) are kept as is so
                # market_dist.py skips them as it does on Cboe
                opts.append(dict(option=o['contractSymbol'], bid=float(b), ask=float(a), last_trade_time=t.isoformat()))
    return dict(data=dict(symbol=s, close=px, current_price=px, last_trade_time=t.isoformat(), options=opts,
                          source=f'query2.finance.yahoo.com v7 options (regular market time {t:%Y-%m-%d %H:%M} ET)'))


if __name__ == '__main__':
    import cli_words; cli_words.only('D SYM ...')
    D, syms, bad = sys.argv[1], [x.upper() for x in sys.argv[2:]], 0
    out = os.path.join(HERE, 'chains', 'yahoo', D); os.makedirs(out, exist_ok=True)
    try: sess = session()
    except Exception as e: print(f'Yahoo session FAILED {e}'[:300]); sys.exit(1)
    def one(s):
        try:
            j = fetch(D, s, sess); dd = j['data']
            if dd['last_trade_time'][:10] != D or not dd['options']: raise ValueError(f"last trade {dd['last_trade_time']}, {len(dd['options'])} quotes")
            with open(f'{out}/{s}.json', 'w') as f: json.dump(j, f)
            return True, f"{s} {dd['close']} {dd['last_trade_time']} {len(dd['options'])}"
        except Exception as e: return False, f'{s} FAILED {e}'[:300]
    with cf.ThreadPoolExecutor(3) as ex:  # source: 2026-12-24, nine names three at a time on one crumb: 6.7 s, no 429, the same quotes as one by one
        for ok, line in ex.map(one, syms): bad |= not ok; print(line)
    sys.exit(bad)
