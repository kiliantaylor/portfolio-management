"""Second fallback option chain, from Yahoo Finance, used only when the Cboe delayed chain is stale AND the Nasdaq fallback
failed. Since 2026-12-17 api.nasdaq.com closes every connection from the cloud nightly and GitHub runners without an answer
(the tunnel and TLS handshake complete with Nasdaq's own certificate, then an empty reply), and Cboe's free files for ABT AMAT
APP BKNG COHR CRDO DY SNOW T TT VST stay frozen, so those names had no chain at all. Writes the same Cboe-format JSON as
nasdaq_chain.py (data.close, current_price, last_trade_time, options[{option, bid, ask}]) to chains/yahoo/D/SYM.json, so
market_dist.py SYM --chains chains/yahoo/D reads it unchanged. One crumb session per run (Yahoo's own cookie + crumb flow,
the one its web page uses), then one request per expiry.
Usage: python3 yahoo_chain.py D SYM [SYM ...]   (exit 1 if any name failed or its last trade is not from D)"""
import json, sys, os, time, random, urllib.request, urllib.error, http.cookiejar, datetime as dt
from zoneinfo import ZoneInfo
HERE = os.path.dirname(os.path.abspath(__file__))
H = {'User-Agent': 'Mozilla/5.0', 'Accept': 'application/json'}
NY = ZoneInfo('America/New_York')
BASE = 'https://query2.finance.yahoo.com/v7/finance/options/'


def session():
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
    for s in syms:
        try:
            j = fetch(D, s, sess); dd = j['data']
            if dd['last_trade_time'][:10] != D or not dd['options']: raise ValueError(f"last trade {dd['last_trade_time']}, {len(dd['options'])} quotes")
            json.dump(j, open(f'{out}/{s}.json', 'w')); print(s, dd['close'], dd['last_trade_time'], len(dd['options']))
        except Exception as e: bad = 1; print(f'{s} FAILED {e}'[:300])
    sys.exit(bad)
