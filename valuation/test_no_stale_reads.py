"""No old or guessed value in place of a failed read (Kilian 2026-12-21: "no" on the kept margin, "?" on the kept spread, "fix" on
the attribution record). No network. python3 test_no_stale_reads.py"""
import datetime as dt, io, json, os, subprocess, sys, tempfile, contextlib, urllib.error
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [HERE, os.path.join(HERE, 'scoring')]
n = 0
def ok(c, m):
    global n
    assert c, m
    n += 1

# ---- small-company spread
import cw_spread as cw, market_fcf_feed as MF
MF.S.CACHE = tempfile.mkdtemp()  # the stubbed answers below must not land in the real SEC cache (2026-12-22: they did, and the scoring read them)
T0 = tempfile.mkdtemp(); cw.OUT = os.path.join(T0, 'cw.json'); cw.ARCH = os.path.join(T0, 'arch'); os.makedirs(cw.ARCH)
band = [f'B{i}' for i in range(6)]
json.dump(dict(reference={'B0': .1, 'B1': .1}), open(os.path.join(cw.ARCH, '2026-12-03.json'), 'w'))
json.dump(dict(as_of='2026-12-10', reference={s: 0.01 * i for i, s in enumerate(band)}), open(cw.OUT, 'w'))
cw.risk_free = lambda: 0.04; cw.project_symbols = lambda D: set(); cw.time.sleep = lambda x: None
MF.us_rows = lambda min_cap=1e9: ([dict(symbol=s, marketCap='2000000000', lastsale='20', country='United States', name='x') for s in band], 'stub', 'stockanalysis')
calls = {}
def one(s, r):
    calls[s] = calls.get(s, 0) + 1
    if calls[s] < {'B0': 2, 'B3': 3}.get(s, 0): raise OSError('timeout')  # B0 answers on the second ask, B3 on the third
    if s in ('B1', 'B2'): return dict(reason='no Cboe chain')        # 403 for names Cboe has served before
    return dict(cw=0.5 if s != 'B5' else 0.1, spot=20)
cw.one = one
def go(D):
    sys.argv = ['cw_spread.py', D, '--force']
    with contextlib.redirect_stdout(io.StringIO()): cw.main()
    return json.load(open(cw.OUT))
o = go('2026-12-17')
ok(sorted(o['reference']) == ['B0', 'B3', 'B4', 'B5'], 'refused names are out of the group; one that answers on a later pass is in')
ok(o['fetch_failed'] == ['B1', 'B2'], 'refused names are listed')
ok(not any(k in o for k in ('carried', 'reference_dates')) and 'carried_from' not in json.dumps(o), 'no old spread anywhere')
o = go('2026-12-24')
ok(o['fetch_failed'] == ['B1', 'B2'] and {'B1', 'B2'} <= set(o['with_chain']), 'refused again a week later: still a refusal, not "no listed options"')
before = open(cw.OUT).read()
cw.one = lambda s, r: dict(cw=0.5, spot=20) if s in ('B0', 'B1') else dict(reason='no Cboe chain')
try: go('2026-12-31'); ok(False, 'SPY refused must stop')
except SystemExit as e: ok('SPY' in str(e) and open(cw.OUT).read() == before, 'SPY refused: the whole old file stays as it was')
cw._get = lambda url, timeout=30, tries=3: None
try: cw.div_yield('X', 10.0); ok(False, 'an unread dividend answer must raise')
except RuntimeError: ok(True, '')
cw._get = lambda url, timeout=30, tries=3: dict(chart=dict(result=[dict()]))
ok(cw.div_yield('X', 10.0) == (0.0, 0), 'an answer with no dividends is a real 0')

# ---- filed margin
FACTS = dict(facts={'us-gaap': {}})
def reader(fail):
    def f(sym, cik, D, facts=None):
        r = fail(sym, cik, facts)
        if r: raise urllib.error.HTTPError('https://x', int(r[-3:]), r, {}, None)
        return dict(margin=0.2, margin_end='2026-09-30', read=D, cik=cik)
    return f
CF = MF.concept_facts
MF.concept_facts = lambda cik: FACTS
MF.read_margin = reader(lambda s, c, f: None if f else 'https://x -> HTTP 503')
ok(MF.margin_of('A', 1, '2026-12-21')['margin'] == 0.2, 'the second SEC route answers when the first fails')
MF.read_margin = reader(lambda s, c, f: 'https://x -> HTTP 404')
try: MF.margin_of('A', 1, '2026-12-21'); ok(False, '404 is an answer')
except MF.NoFacts: ok(True, '')
def run(fail, M0, D='2026-12-21'):
    MF.OUT = tempfile.mkdtemp(); MF.SERIES = os.path.join(MF.OUT, 'median.json')
    json.dump(M0, open(os.path.join(MF.OUT, 'margins.json'), 'w')); json.dump(dict(series={'2026-12-18': dict(median_yield=.05)}), open(MF.SERIES, 'w'))
    MF.universe = lambda: ([('BIG', 1000.0, 10), ('MKC', 100.0, 10), ('MKC.V', 100.0, 10), ('NEW', 50.0, 10)], 'stub', 'stockanalysis')
    MF.sec_ciks = lambda: {'BIG': 1, 'MKC': 2, 'MKC.V': 2, 'NEW': 3}
    MF.filers_since = lambda a, b: {3}
    MF.consensus = lambda s: dict(retrieved_utc='2026-12-21T00:00:00Z', currency='USD', years=[dict(end='2026-12-31', kind='estimate', revenue=100.0, eps=1.0), dict(end='2027-12-31', kind='estimate', revenue=100.0, eps=1.0)])
    MF.read_margin = reader(fail)
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()): MF.run(D)
    return json.load(open(os.path.join(MF.OUT, 'margins.json'))), json.load(open(os.path.join(MF.OUT, 'latest.json'))), json.load(open(MF.SERIES))['series']
good = lambda c: dict(margin=0.1, read='2026-12-01', cik=c, margin_end='2026-06-30', ev=dict(error='not needed here'))
M0 = dict(BIG=good(1), MKC=dict(margin=None, why='filed margin: [Errno 2]', read='2026-12-04', cik=2), NEW=good(3), **{'MKC.V': dict(margin=None, why='filed margin: [Errno 2]', read='2026-12-04', cik=2)})
M, L, S = run(lambda s, c, f: 'HTTP 503' if c == 3 else None, M0)
ok(M['NEW']['margin'] is None and not L['rows']['NEW']['valid'] and L['coverage']['margin_reads_failed'] == ['NEW'], 'a company that just filed and cannot be read is out and listed; its superseded margin is not used')
ok(M['MKC']['margin'] == M['MKC.V']['margin'] == 0.2, 'a read that failed on an earlier night is tried again, once for both tickers of the company')
ok(M['BIG']['margin'] == 0.1, 'an unchanged filing is not read again')
M, L, S = run(lambda s, c, f: None, M)
ok(M['NEW']['margin'] == 0.2 and L['rows']['NEW']['valid'], 'the next night it reads')
try: run(lambda s, c, f: 'HTTP 403', M0); ok(False, 'SEC refusing everything must stop')
except SystemExit as e: ok(e.code == 2 and '2026-12-21' not in json.load(open(MF.SERIES))['series'], 'SEC refusing this client: no median written')
MF.concept_facts = CF
import importlib; importlib.reload(MF); asked = []
class U:
    def read(self): return json.dumps(dict(facts={'us-gaap': {}})).encode()
MF.urllib.request.urlopen = lambda req, timeout=0: (asked.append(req.full_url), U())[1]
MF.S.companyfacts = lambda c: (_ for _ in ()).throw(AssertionError('cached copy used'))
MF.read_margin('A', 7, '2026-12-21'); ok(len(asked) == 1 and 'companyfacts/CIK0000000007' in asked[0], 'a margin read always asks SEC, never the saved download')

# ---- scoring prices
import target_ic as T
NY = T.NY
ok(T.finished('2026-12-21', dt.datetime(2026, 12, 21, 15, 59, tzinfo=NY)) == '2026-12-18', 'before the close the last finished session is Friday')
ok(T.finished('2026-12-21', dt.datetime(2026, 12, 21, 16, 0, tzinfo=NY)) == '2026-12-21', 'at the close it is today')
ts = lambda d, h, m=0: int(dt.datetime(2026, 12, d, h, m, tzinfo=NY).timestamp())
def ans(rmt, last, price=9.0): return dict(meta=dict(regularMarketTime=rmt, regularMarketPrice=price, currentTradingPeriod=dict(regular=dict(start=ts(21, 9, 30), end=ts(21, 16)))),
                                timestamp=[ts(18, 9, 30), ts(21, 9, 30)], indicators=dict(adjclose=[dict(adjclose=[7.0, last])]))
at = lambda h, m=0: dt.datetime(2026, 12, 21, h, m, tzinfo=NY)
ok(T.bars(ans(ts(21, 14), 8.0), at(14))[0] == {'2026-12-18': 7.0}, 'a price taken during the session is not a close')
ok(T.bars(ans(ts(21, 15, 59), 8.0), at(19))[0]['2026-12-21'] == 8.0, 'a finished bar is, whenever its last trade was')
ok(T.bars(ans(ts(21, 16), None), at(20))[0]['2026-12-21'] == 9.0, 'a blanked newest bar takes the official close given beside it')
ok(T.bars(ans(ts(21, 14), None), at(14))[0] == {'2026-12-18': 7.0}, 'but never a price from before the close')
def P(px, status='ok', last=None): x = T.Px(px); x.status, x.last_trade = status, last; return x
cal = ['2026-12-17', '2026-12-18', '2026-12-21']; two = {'2026-12-17': 1.0, '2026-12-18': 2.0}
ok(T.close_on(P(two, 'failed'), '2026-12-21', cal) is None and T.close_on(P(two, 'failed'), '2026-12-20', cal) == 2.0, 'request failed: the saved bars serve only their own dates')
ok(T.close_on(P(two, last='2026-12-18'), '2026-12-21', cal) == 2.0, 'trading ended: the final close is the outcome')
ok(T.close_on(P(two, last='2026-12-21'), '2026-12-21', cal) is None, 'an answer whose bars lag its own last trade: left out')
ok(T.close_on(P(two, 'gone'), '2026-12-21', cal) == 2.0, 'no such symbol any more: the saved final close')
ok(T.close_on(P({'2026-12-17': 1.0, '2026-12-21': 3.0}), '2026-12-18', cal) is None, 'a hole is not filled with the day before')
ok(T.close_on(P({'2026-12-21': 3.0}), '2026-12-18', cal) is None, 'nothing before the first bar')
ok(T.start_on(P(two, last='2026-12-18'), '2026-12-21', cal) is None and T.start_on(P(two), '2026-12-18', cal) == 2.0, 'a return never starts from a security that had stopped trading')
old_ts = ans(ts(18, 16), None); old_ts['timestamp'] = []
ok(T.bars(old_ts, at(20))[0] == {}, 'a last trade outside the answer is not a bar')
ok(T.reached('2026-12-19', '2026-12-21', '2026-12-18') and not T.reached('2026-12-21', '2026-12-21', '2026-12-18'), 'a Saturday end counts once Friday closed; an end on an unfinished day waits')
# same-day saved file that stops at Friday's close is fetched again
T.PXD = tempfile.mkdtemp(); today = dt.date.today().isoformat(); hits = []
T.finished = lambda d, now=None: '2026-12-21'
class R(io.BytesIO): pass
T.bars = lambda r, _b=T.bars: _b(r, at(20))
def uo(req, timeout=0): hits.append(1); return R(json.dumps(dict(chart=dict(result=[ans(ts(21, 16), 8.0)]))).encode())
T.urllib.request.urlopen = uo
json.dump(dict(fetched=today, start='2026-12-01', status='ok', last_trade='2026-12-18', px={'2026-12-18': 7.0}), open(os.path.join(T.PXD, 'A.json'), 'w'))
ok('2026-12-21' in T.yahoo('A', '2026-12-10') and len(hits) == 1, 'a file from earlier the same day without the newest close is fetched again')
ok('2026-12-21' in T.yahoo('A', '2026-12-10') and len(hits) == 1, 'and one that has it is reused')
# every name tied: no correlation, no crash
names = [f'S{i}' for i in range(9)]
T.members = lambda: dict(asof='x', source='x', tickers={}, top=[]); T.peers_of = lambda s, M: ('g', 'industry', [f'P{i}' for i in range(5)])
T.signals = lambda: {s: dict(as_of='2026-12-18', symbol=s, horizon='2027-12-18', spot=1.0, target=1.0 + i, model_target=2.0 + i) for i, s in enumerate(names)}
T.yahoo = lambda t, start: P({'2026-12-18': 5.0, '2026-12-21': 5.0}); T.OUT = os.path.join(T.PXD, 'o.json')
r = T.run('2026-12-21')
ok(r['dates'][0]['ic_target'] is None and r['no_rank_spread'] == ['2026-12-18'] and r['to_date']['mean_ic_target'] is None, 'real ties: no correlation, recorded as such')
T.yahoo = lambda t, start: P({'2026-12-18': 5.0}, 'failed') if t in names else P({'2026-12-18': 5.0, '2026-12-21': 5.0})
try: T.run('2026-12-21'); ok(False, 'no scored name priced must raise')
except RuntimeError: ok(True, '')
# a failed section fails the attribution step
src = open(os.path.join(HERE, 'scoring', 'attribution.py')).read(); tail = src[src.index("    bad = {k: v['error']"):]
for ss, code in ((dict(calls={}, target_ic=dict(error='boom')), 1), (dict(calls={}, target_ic={}), 0)):
    p = subprocess.run([sys.executable, '-c', f'import sys\nsys.path.append({os.path.join(HERE, "scoring")!r}); import step_ok\no = {dict(self_scoring=ss)!r}\nif 1:\n' + tail], capture_output=True, text=True)
    ok(p.returncode == code and (not code or 'boom' in p.stderr), f'attribution exit code {code}')
print(f'test_no_stale_reads: {n} checks passed')
