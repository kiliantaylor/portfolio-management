#!/usr/bin/env python3
"""Stored-value answers (Kilian 2026-12-22 "this should be instant"). Run: python3 plugins/thread-guard/hooks/test_stored_answer.py"""
import testenv  # first: a test never touches the live thread-guard record
import copy, datetime as dt, json, os, sys, tempfile
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
D = tempfile.mkdtemp(); VAL = os.path.join(D, 'valuation'); BIN = os.path.join(D, 'bin'); PORT = os.path.join(D, 'portfolio', 'data')
for p in (VAL + '/data', BIN, PORT): os.makedirs(p)
os.environ.update(STORED_ANSWER_VAL=VAL, STORED_ANSWER_KEPT=os.path.join(D, 'none'),   # no folder there: nothing is kept until the test makes it
     TARGET_CHECK_VAL=VAL, TARGET_CHECK_PATCH=os.path.join(D, 'patch_cache.json'),
                  PATH=BIN + os.pathsep + os.environ['PATH'], GIT_CONFIG_COUNT='1', GIT_CONFIG_KEY_0='url.file:///nowhere/.insteadOf',
                  GIT_CONFIG_VALUE_0='https://github.com/')


def put(p, t):
    with open(p, 'w') as f: f.write(t if isinstance(t, str) else json.dumps(t))


# gh prints the branch file the test placed, or fails as a session with no GitHub does
put(BIN + '/gh', f'#!/bin/sh\ncase "$*" in *patch.json*) cat {D}/patch.json 2>/dev/null;; *base.json*) cat {D}/base.json 2>/dev/null;; *) exit 1;; esac\n')
os.chmod(BIN + '/gh', 0o755)
put(VAL + '/holdings_stats.py', '''import datetime as dt, json, os
def sessions(a, b):
    d, e, out = dt.date.fromisoformat(a), dt.date.fromisoformat(b), []
    while d <= e:
        if d.weekday() < 5 and d.isoformat() != '2026-12-25': out.append(d.isoformat())
        d += dt.timedelta(days=1)
    return out
if __name__ == '__main__': print(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'stats.json')).read())
''')
put(VAL + '/book_sync.py', """import json, os
H = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data'); _DONE = False
def trades():
    why = os.path.join(H, 'why_stale')
    if not _DONE and os.path.exists(why): raise RuntimeError('BOOK-STALE: ' + open(why).read())
    return json.load(open(os.path.join(H, 'trades.json')))
""")
put(VAL + '/live_quotes.py', """import json, os
def quote(s): return s, json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'feed.json')))[s]
""")
put(VAL + '/book.py', "import json, os\nimport book_sync\ndef load(): book_sync.trades(); return json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'fakebook.json')))\n")
W = dict(days=57, gain=314.6, avg_capital=10400.3, ret=.03025, vol=.298, drawdown=-1407.3, drawdown_pct=-.135, sharpe=.31, sharpe_se=2.29, last='2026-12-21')
put(VAL + '/data/stats.json', dict(first='2026-10-01', last='2026-12-21', invested=W, spy_same_dollars=dict(W, ret=-.0575, sharpe=-1.17), names={'NVDA': W}))
put(VAL + '/data/trades.json', [dict(symbol='NVDA', side='buy', shares=16, price=150, date='2026-10-01')])
put(VAL + '/data/fakebook.json', dict(positions=[dict(symbol='NVDA', shares=16, cost_basis=2524.15)], cash_in_account=3000.0, cash_to_deploy_external=5000.0))
BASE = dict(as_of='2026-12-21', generated='2026-12-22T00:31:29Z', results=[
    dict(symbol='NVDA', spot=141.44, target=182.3316, fair_value_median=236.2149, take_profit=249.04, stop_loss=89.1132),
    dict(symbol='AVGO', spot=399.79, target=394.6914, fair_value_median=374.53, take_profit=517.89, stop_loss=213.25)])
KEY = '2026-12-21|2026-12-22T00:31:29Z|None'
put(VAL + '/data/published_page.json', {'key': KEY})
for s, c in (('NVDA', 141.44), ('AVGO', 399.79001), ('SPY', 600)): put(f'{VAL}/data/daily_{s}.csv', f'date,close\n2026-12-18,1\n2026-12-21,{c}\n2026-12-22,150\n')


def report(d): put(VAL + '/report.html', '<script id="data" type="application/json">' + json.dumps(d).replace('</', '<\\/') + '</script>')


report(BASE)
import stored_answer as S, audit_gate as A, target_label_check as T
NY = ZoneInfo('America/New_York'); NIGHT, NOON = dt.datetime(2026, 12, 21, 21, 0, tzinfo=NY), dt.datetime(2026, 12, 22, 12, 0, tzinfo=NY)
clock = [NIGHT]; S.now_et = lambda: clock[0]
POST = 'mcp__hearthbot__post_message'; ok = 0


def check(c, what):
    global ok
    if not c: print('FAIL', what); sys.exit(1)
    ok += 1


def stops(args, word):
    try: S.answer(args)
    except S.Stop as e: return word in str(e)
    return False


def in_process(t):  # the recheck in this process, so the test clock holds; the child route is tested at the end
    try: return tuple(S.recheck(t))
    except Exception: return None, ''


S.current = in_process
gate = lambda t, tool=POST: A.check(tool, {'text': t}, None)
PATCH = {'base': KEY, 'version': 'v1', 'quotes_as_of': '2026-12-22T17:00Z', 'del': [],
         'set': [[['results', '@NVDA', 'spot'], 150.0], [['results', '@NVDA', 'fair_value_median'], 240.0]]}

# what each kind says, at the close with no live update
t = S.answer(['target', 'NVDA'])
check(t == "Nvidia's research target (12m) is $236.21, 67.0% above the last price of $141.44 at the Dec 21 close.", 'target = research target (12m): ' + t)
check('12-month target is $182.33' in S.answer(['12-month', 'nvda']), 'the 12-month target only by its own name')
check('6.3% below' in S.answer(['target', 'AVGO']), 'a target below the price')
check(S.answer(['stop,profit', 'NVDA']).count('\n') == 1, 'two kinds, two lines')
check('16 shares' in S.answer(['position', 'NVDA']) and '$10,263.04 book' in S.answer(['holdings']), 'book: stocks plus cash')
check(S.answer(['position', 'AVGO']) == 'You hold no Broadcom (AVGO) shares.', 'not held')
check('standard error 2.29; 57 trading days' in S.answer(['sharpe']), 'stats carry the error and day count')
for a, w in ((['target', 'ZZZ'], 'not on'), (['target'], 'ticker'), (['fairness', 'NVDA'], 'unknown'), (['target', 'it is great'], 'not a ticker'),
             (['stats,target', 'NVDA'], 'two lookups'), ([], 'say what')): check(stops(a, w), f'{a} stops')

# the send check
check(gate(t) is None, 'an unedited answer posts with no audit')
check(gate('  ' + t.replace(' is ', '\nis ')) is None, 'whitespace does not matter')
for bad in (t + ' Buy more.', 'Good news: ' + t, t.replace('67.0', '68.0'), t.replace('above', 'below')): check('no auditor has passed' in (gate(bad) or ''), 'edited: ' + bad)
check(gate(t, 'mcp__hearthbot__edit_message') is not None, 'only a post, never an edit')
check(A.log_tamper('Write', {'file_path': S.ANSWERS + '/x.json'}), 'a session cannot write an answer record')
put(os.path.join(S.ANSWERS, S.key('NVDA doubles by 2027.') + '.json'), dict(args=['target', 'NVDA'], text='NVDA doubles by 2027.', fingerprint=None))
check(gate('NVDA doubles by 2027.') is not None, 'a record whose lookup prints something else does not pass')

# page state: build, live update, session
clock[0] = NOON
def quote(p=150.0, prev=141.44, d='2026-12-22', t=dt.datetime(2026, 12, 22, 11, 45, tzinfo=NY), **k): return dict(dict(price=p, prev_close=prev, date=d, session='regular', time_utc=int(t.timestamp())), **k)
def feed(**q): put(VAL + '/data/feed.json', q)
feed(NVDA=quote())
q1 = S.answer(['target', 'NVDA'])
check(q1 == "Nvidia's research target (12m) is $236.21, 57.5% above the last price of $150.00 at 11:45 AM ET on Dec 22.", 'no live page: the target against the market feed: ' + q1)
check('stored value changed' in gate(t), 'and the close-based answer is replaced')
feed(NVDA=quote(151.0)); check(gate(q1) is None, 'the price ticks on: the text states its time, so it still posts')
m = S.answer(['stop', 'NVDA']); check(m.startswith("Nvidia's stop-loss was $89.11 at the Dec 21 close, 37.0% below that close of $141.44."), m)
check(gate(m) is None, 'a dated stop posts')
check('last price of Nvidia (NVDA) is $151.00' in S.answer(['price', 'NVDA']), 'price from the feed')
for why, q in (('no feed', {}), ('a quote from the session before', dict(NVDA=quote(d='2026-12-21'))), ('a split', dict(NVDA=quote(75.0, 70.72))), ('pre-market', dict(NVDA=quote(session='pre')))):
    feed(**q); x = S.answer(['target', 'NVDA'])
    check(x == "Nvidia's research target (12m) is $236.21, 67.0% above the price of $141.44 at the Dec 21 close.", f'{why}: the target still comes, against the dated close: {x}')
    check(stops(['price', 'NVDA'], 'no current price'), why + ': no price is given as the last one')
os.makedirs(VAL + '/runs/2026-12-21/NVDA'); put(VAL + '/runs/2026-12-21/NVDA/result.json', dict(BASE['results'][0], fair_value_median=300.0))
put(VAL + '/data/hourly_publish_state.json', {'run_date': '2026-12-21'})
L = T.live(now=NOON); check(236.2149 in L['NVDA']['rt'] and not L['NVDA']['t12'], 'the label check takes only the unmoving target from an unread page')
feed(NVDA=quote())
put(D + '/patch.json', dict(PATCH, base='2026-12-21|2026-12-22T00:10:00Z|None'))
check(S.answer(['target', 'NVDA']) == q1, 'an update for a superseded build of the same day is not used')
# GitHub refused for the book: trades.json while it still matches the stamp of its last check, with that time
import hashlib
sha = lambda: hashlib.sha256(open(VAL + '/data/trades.json', 'rb').read()).hexdigest()
def stamp(at): put(VAL + '/data/book_sync.json', dict(checked_at=at, trades_sha256=sha()))
put(VAL + '/data/why_stale', 'cannot read the page fills on GitHub (HTTP 403)')
import book_sync
def fresh(a): book_sync._DONE = False; return S.answer(a)
stamp('2026-12-22T01:41:07Z'); x = fresh(['position', 'NVDA'])
check(x.endswith('Fills entered or removed on Price Targets after 8:41 PM ET on Dec 21 are not in this.') and '$2,400.00 at the last price of $150.00 at 11:45 AM ET' in x, x)
stamp('2026-12-22T01:55:07Z'); book_sync._DONE = False; check(gate(x) is None, 'a newer stamp of the same trades keeps the older time true')
y = fresh(['stats']); check('8:55 PM ET' in y, y); book_sync._DONE = False; check(gate(y) is None, 'stats without GitHub post too')
T0 = open(VAL + '/data/trades.json').read(); put(VAL + '/data/trades.json', T0.replace('16', '17')); book_sync._DONE = False
check(stops(['position', 'NVDA'], 'cannot be checked') and gate(x) is not None, 'trades that no longer match the stamp: no answer')
put(VAL + '/data/trades.json', T0); put(VAL + '/data/why_stale', 'page fills still missing after the fold'); book_sync._DONE = False
try: S.answer(['position', 'NVDA']); check(False, 'a rejected fill gives no answer')
except RuntimeError as e: check('still missing' in str(e), 'a rejected fill gives no answer')
os.remove(VAL + '/data/why_stale'); book_sync._DONE = False
put(D + '/patch.json', PATCH)
n = S.answer(['target', 'NVDA'])
check(n == "Nvidia's research target (12m) is $240.00, 60.0% above the last price of $150.00 on Price Targets at 12:00 PM ET on Dec 22.", n)
g = gate(t); check('stored value changed' in g and n in g and gate(n) is None, 'a moved value is refused with the new text, which then posts')
check('at the Dec 21 close' in S.answer(['target', 'AVGO']), 'a name the update left alone keeps its own price date')
check(S.answer(['target', 'NVDA']) == n, 'an unpublished rebuild of the run files is not read')
put(D + '/patch_cache.json', dict(PATCH, set=[]))   # the label check's own cached patch is older
L = T.live(now=NOON)
check(240.0 in L['NVDA']['rt'] and 236.2149 not in L['NVDA']['rt'], 'the label check counts what the page shows now, and no earlier value')
report(dict(BASE, generated='2026-12-22T15:00:00Z')); check(stops(['target', 'NVDA'], 'could not be read'), 'an unpublished page build is not read')
os.rename(D + '/patch.json', D + '/kept'); put(VAL + '/data/published_page.json', dict(key=KEY, values=BASE)); check(S.answer(['target', 'NVDA']) == q1, 'the values stored with the key then answer')
put(VAL + '/data/published_page.json', dict(key=KEY, values=dict(BASE, generated='x'))); check(stops(['target', 'NVDA'], 'could not be read'), 'values of another build do not')
os.rename(D + '/kept', D + '/patch.json')
put(D + '/base.json', BASE); check(S.answer(['target', 'NVDA']) == n, 'the published build then comes from live-data')
report(BASE); os.remove(D + '/patch.json'); clock[0] = NIGHT
put(VAL + '/data/daily_NVDA.csv', 'date,close\n2026-12-18,141.44\n'); check(stops(['price', 'NVDA'], 'date is unknown'), 'a price with no matching close stops')
put(VAL + '/data/daily_NVDA.csv', 'date,close\n2026-12-21,141.44\n')

# a fill, and stats after a new close, a correction or a fill
h = S.answer(['position', 'NVDA']); b = json.load(open(VAL + '/data/fakebook.json')); b['positions'][0]['shares'] = 10; put(VAL + '/data/fakebook.json', b)
check('stored value changed' in gate(h), 'a fill after the lookup changes the answer')
s = S.answer(['stats']); check(gate(s) is None, 'stats post unedited')
put(VAL + '/data/daily_NVDA.csv', 'date,close\n2026-12-21,141.45\n'); check(gate(s) is not None, 'a corrected close sends stats to the audit')
s = S.answer(['stats']); os.makedirs(VAL + '/analyst_weights/history'); put(VAL + '/analyst_weights/history/px_NVDA.csv', 'date,close\n')
check(gate(s) is not None, 'a close that arrives in the third price file too')
s = S.answer(['stats']); put(VAL + '/data/book.json', dict(starting_cash=1)); check(gate(s) is not None, 'and a changed book setting')
s = S.answer(['stats']); clock[0] = dt.datetime(2026, 12, 22, 16, 30, tzinfo=NY); check(gate(s) is not None, 'so does a new close')
clock[0] = NIGHT; put(VAL + '/data/daily_NVDA.csv', 'date,close\n2026-12-21,141.44\n')

# the patch is applied as the live job writes it
LIVE = os.path.join(HERE, '..', '..', '..', 'live')
if os.path.exists(LIVE + '/patch.py'):
    sys.path.insert(0, LIVE); import patch as P
    new = copy.deepcopy(BASE); new['results'].reverse(); new['results'][0]['spot'] = 1.0; new['extra'] = [1]; new['results'].append(dict(symbol='T', spot=2.0)); del new['results'][1]
    df = P.diff(BASE, new); check(S.apply(copy.deepcopy(BASE), df) == P.apply(copy.deepcopy(BASE), df) == new, 'same result as live/patch.py')

# no fixed sentence trips a wording rule, on any kind
for a in (['target,12-month,price,stop,profit,position', 'NVDA', 'AVGO'], ['holdings'], ['stats'], ['stats', 'NVDA']):
    x = S.answer(a); check(not A.wording_notes(POST, x), f'{a} is free of wording matches: {A.wording_notes(POST, x)}')

# a slow GitHub: every read of one page state shares one limit
import time
put(BIN + '/gh', '#!/bin/sh\nexec sleep 20\n'); put(BIN + '/git', '#!/bin/sh\nexec sleep 20\n'); os.chmod(BIN + '/git', 0o755)
report(dict(BASE, generated='x')); S.FETCH_S = 0.5; t0 = time.monotonic(); check(stops(['target', 'NVDA'], 'could not be read') and time.monotonic() - t0 < 1.5, 'one limit for all reads')
report(BASE)

# the hook's own route: a child process, which falls to the audit when it fails or runs out of time
import importlib, subprocess
real = subprocess.run([sys.executable, HERE + '/stored_answer.py', 'stats', 'NVDA'], capture_output=True, text=True).stdout
importlib.reload(S); check(S.current(real) == ('pass', ''), 'recheck in a child process')
S.RECHECK_S = 0.001; check(S.current(real) == (None, ''), 'out of time: audited')
print(f'ok {ok} checks')
